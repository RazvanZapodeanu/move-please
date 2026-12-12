"""FastAPI server: REST + WebSockets from shared/contracts.md, in one process.

Run from the repo root:
    ..\\.venv\\Scripts\\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000

The State comes from Dev A's simulation (server/sim_evening.py); the mock (server/mock_state.py)
is the fallback. Environment switches, read when the app is created:
    MP_STATE=sim|mock     sim by default; if sim/ fails to load, the mock is used and logged
    MP_BALANCER=on|off    the sim's balancer (on by default); off = the evening "without us"
    MP_LOOP=on|off        on by default: the sim evening starts again by itself once nothing moves
    MP_DEMO_AUTO=on|off   on by default: each phone gets test offers by itself (phones.auto_offers)
Phones (join, offers, accept/claim, anti-fraud) live in server/phones.py. /p (phones), /ops and
/sponsor (view only) are the static export in web/out, so one quick tunnel to :8000 covers them all.
"""
import asyncio
import contextlib
import json
import logging
import os
import time
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from server.evening import REPO, STEP_T, TICK_S, load_zones, worst_tier
from server.mock_state import MockEvening
from server.phones import Phones, blocked
from server.sim_evening import SimEvening, load_run
from vision.fraud import fit_isolation_forest
from vision.tiers import TIER_LEVEL, TierEngine

log = logging.getLogger("uvicorn.error")
WEB_OUT = REPO / "web" / "out"  # `next build` output (output: "export"), committed by Dev B

SEND_TIMEOUT_S = 0.4  # a page slower than this is dropped, so it cannot hold back the 2 Hz tick
MAX_ATTENDEES = 5000  # the tunnel is public: cap what anyone can make us keep in memory
ATTENDEE_ID = r"^[A-Za-z0-9_-]{1,64}$"  # anonymous, generated on the phone (contract #5)
AgeBand = Literal["<16", "16-17", "18+"]
# The quick tunnel exposes all of :8000, so jurors' phones could reach /docs and its buttons.
# Cloudflare adds these headers to every request that comes through it; ops-only endpoints
# refuse such requests. (Not x-forwarded-for: a Next.js proxy on the laptop adds that one too.)
TUNNEL_HEADERS = ("cf-connecting-ip", "cf-ray")


def through_tunnel(request: Request):
    return any(h in request.headers for h in TUNNEL_HEADERS)


def ops_only(request: Request):
    if through_tunnel(request):
        raise HTTPException(403, "ops only: not through the tunnel")


class SensorReading(BaseModel):
    """Contract #3. Anything else gets a 422; vision's SensorSink prints why and keeps sending."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    zone_id: str = Field(min_length=1)
    ts: float = Field(ge=0)  # simulated seconds, from State.t
    source: Literal["cv", "wristband", "pos", "app", "sim"]
    count: int = Field(ge=0)
    density: float = Field(ge=0, le=12)  # people/m2; vision.sensor_out.MAX_DENSITY: above it is a sensor bug
    speed_var: float = Field(ge=0)
    pressure: float = Field(ge=0)
    confidence: float = Field(ge=0, le=1)


class JoinRequest(BaseModel):
    """POST /api/join: the fields of a contract #5 "join" event, plus opt_in. opt_in is ours:
    rule 3 sends offers only after an explicit yes on the page, so a missing opt_in is a no."""
    model_config = ConfigDict(extra="forbid")

    attendee_id: str = Field(pattern=ATTENDEE_ID)
    age_band: AgeBand
    opt_in: bool = False
    zone_id: str | None = None        # from the QR, when it names a zone
    type: Literal["join"] = "join"    # so a contract #5 join event is accepted as it is
    ts: float | None = None           # ignored: the server uses its own simulated time


class AttendeeEvent(BaseModel):
    """POST /api/event: contract #5, plus the optional rotating code on a claim."""
    model_config = ConfigDict(extra="forbid")

    attendee_id: str = Field(pattern=ATTENDEE_ID)
    type: Literal["accept", "decline", "claim", "checkin", "leave"]
    boost_id: str | None = Field(None, max_length=64)
    zone_id: str | None = None
    ts: float | None = None           # ignored: the server uses its own simulated time
    age_band: AgeBand | None = None   # ignored: the band given at join counts (rule 4)
    code: str | None = Field(None, max_length=64)


class Control(BaseModel):
    """POST /api/control. reset = the evening starts again (offers, offer limits, tiers and
    alerts too); test_boost = a boost for the open phones now. play/pause/speed/scenario/balancer
    are not done yet (the balancer switch is MP_BALANCER, at start)."""
    model_config = ConfigDict(extra="forbid")

    action: Literal["reset", "test_boost"]


async def send_or_fail(ws, text):
    try:
        await asyncio.wait_for(ws.send_text(text), SEND_TIMEOUT_S)
        return True
    except Exception:  # closed, broken or too slow: the caller forgets it; the page reconnects
        return False


def evening_source(source, balancer):
    """("sim", run) or ("mock", None). A sim that fails to load falls back to the mock, loudly."""
    if source == "mock":
        return "mock", None
    if source != "sim":
        raise ValueError(f"MP_STATE must be sim or mock, not {source!r}")
    try:
        return "sim", load_run(balancer=balancer)
    except Exception:
        log.exception("sim: could not run sim/ - falling back to the mock State (server/mock_state.py)")
        return "mock", None


class Hub:
    """Everything the server keeps in memory. Only the event loop touches it, so no locks
    (vision.tiers is not thread-safe; async handlers all run on the one event loop)."""

    def __init__(self, source="sim", balancer=True, loop=True, demo_auto=False):
        self.zones = load_zones()  # shared/scenarios/saturday.json, for the sim and the mock alike
        self.source, self.sim_run = evening_source(source, balancer)
        self.balancer = balancer and self.source == "sim"
        self.baseline = self.load_baseline()
        self.loop = loop
        self.demo_auto = demo_auto
        self.evening_no = 1
        self.evening = self.new_evening()
        # vision/README.md: a zone's readings must come from one source, in ts order, so
        # one TierEngine per source; the zone's tier is the most severe of them.
        self.engines = {}        # source -> TierEngine
        self.tiers = {}          # zone_id -> tier from the sensors
        self.alerts = []         # Alert (contract #6), shown in State.alerts
        self.dashboards = set()  # open /ws/dashboard sockets
        self.phones = Phones(self.zones)
        self.phones.demo_first = demo_auto  # test and demo offers before the balancer's
        self.refit_task = None   # the anti-fraud model being refit in a thread, if any
        self.last_loop_len = None  # t of the last demo loop, for sensor readings stamped before it
        self.state = self.build_state()

    def refit_fraud(self):
        """Refit the anti-fraud Isolation Forest on its synthetic claims plus tonight's, in a thread
        (~1 s of CPU, the 2 Hz tick goes on meanwhile). The detector keeps using its last model
        until the new one is ready; a reset or a demo loop in between drops the result."""
        if self.refit_task is not None and not self.refit_task.done():
            return  # one at a time; still due, so the next claim starts it
        detector, rows = self.phones.take_refit()

        async def fit():
            model = await asyncio.to_thread(fit_isolation_forest, rows)
            if self.phones.fraud is detector:
                detector.use_model(model)
                log.info("anti-fraud: Isolation Forest refit on %d claims (%d real tonight)",
                         len(rows), detector.real_claims)

        self.refit_task = asyncio.create_task(fit())

    def load_baseline(self):
        """The same evening without the balancer, for metrics.peak_density_without (/ops: with vs
        without). None with the mock, or if it cannot be computed (/ops then shows a dash)."""
        if self.sim_run is None:
            return None
        if not self.balancer:
            return self.sim_run
        try:
            return load_run(balancer=False)
        except Exception:
            log.exception("sim: no run without the balancer; peak_density_without stays null")
            return None

    def new_evening(self):
        if self.sim_run is not None:
            from sim.run import Evening  # the sim loaded already (evening_source), so this works
            return SimEvening(self.zones, self.sim_run, self.evening_no, self.baseline,
                              live=Evening(balancer=self.balancer))
        return MockEvening(self.zones)

    def tiers_now(self):
        """zone_id -> tier for rule 1: the sensors' tier, or the State's when that is worse
        (the sim's own density tier is in the State's zones)."""
        shown = {z["id"]: z["tier"] for z in self.state["zones"]}
        return {zid: worst_tier(shown.get(zid, "normal"), self.tiers.get(zid, "normal"))
                for zid in shown.keys() | self.tiers.keys()}

    def base_state(self):
        """The evening's State plus the boosts meant for phones, before the phones are counted in."""
        state = self.evening.state(tiers=self.tiers, alerts=self.alerts)
        # The zones' tiers here already include the sensors' (and the sim's own); rule 1 uses them.
        state["boosts"] += self.phones.state_boosts(state["t"], {z["id"]: z["tier"] for z in state["zones"]})
        return state

    def build_state(self):
        return self.phones.overlay(self.base_state())

    def ack(self, alert_id):
        """POST /api/ack/{alert_id}: ops confirmed the alert. Returns None for an unknown id,
        else whether it was already confirmed. Only needs_ack changes: the tier and the circuit
        breaker (rule 1) follow the sensors, not the click."""
        alert = next((a for a in self.alerts if a["id"] == alert_id), None)
        if alert is None:
            return None
        already = not alert["needs_ack"]
        alert["needs_ack"] = False  # shared with the State: /ops sees it at the next tick
        return already

    def reset(self):
        """POST /api/control reset: the same deterministic evening from t = 0 (seed 42)."""
        self._restart_evening()
        self.phones.reset()
        self.state = self.build_state()

    def new_loop(self):
        """Demo loop (MP_LOOP): the evening starts again by itself once it stops moving, so the
        demo never freezes. Unlike reset, the phones keep their rule-3 history (phones.new_loop),
        and the sensors' tiers and alerts stay: the camera looks at a real place, which does not
        empty because the simulated evening starts again (rule 1). The engines' clocks move back
        by the loop's length, so the readings stamped from t = 0 come after the old ones."""
        length = self.evening.t
        self.evening_no += 1
        self.evening = self.new_evening()
        for engine in self.engines.values():
            engine.shift(-length)
        self.last_loop_len = length
        self.phones.new_loop(length)
        log.info("demo loop: evening %d starts again from t = 0 (was at t = %d); sensor tiers kept: %s",
                 self.evening_no, length, {z: t for z, t in self.tiers.items() if t != "normal"} or "none")

    def _restart_evening(self):
        """Reset (an operator starting the demo over): a new evening, and the sensors start
        from zero too. A camera that still sees a crowd above 4/m2 sets warning again on its next
        reading."""
        self.evening_no += 1
        self.evening = self.new_evening()
        self.engines.clear()
        self.tiers.clear()
        self.alerts.clear()
        self.last_loop_len = None

    def on_reading(self, reading):
        """POST /api/sensor, as in vision/README.md: TierEngine -> zone tier + Alert."""
        engine = self.engines.setdefault(reading["source"], TierEngine())
        if self.last_loop_len and reading["ts"] > self.evening.t + 4 * STEP_T:
            # Stamped before the demo loop (the sensor read State.t just before it): in the
            # engines' clock, moved back with the loop, that moment is ts - the loop's length.
            reading = dict(reading, ts=reading["ts"] - self.last_loop_len)
        tier, alert = engine.update(reading)
        zone_id = reading["zone_id"]
        self.tiers[zone_id] = max((e.tier(zone_id) for e in self.engines.values()),
                                  key=TIER_LEVEL.__getitem__)
        if alert:  # only when the tier goes up
            # Each engine numbers its alerts from al_0001; /api/ack/{alert_id} needs them unique.
            alert["id"] = f"al_{len(self.alerts) + 1:04d}"
            self.alerts.append(alert)
        return tier

    async def tick(self):
        if self.loop and self.evening.loop_t is not None and self.evening.t >= self.evening.loop_t:
            self.new_loop()  # this tick sends t = 0
        else:
            self.evening.step(dict(self.tiers))  # the sim's balancer sees the sensors' tiers
        # The sim's balancer: its boosts go to the phones when they start (rules 1-5 in phones.py).
        # Rule 1 again at the start: a boost to a zone in warning is not handed to anyone (it could
        # only come from a run replayed as is; the live sim already avoids such zones).
        tiers = self.tiers_now()
        for boost in self.evening.new_boosts():
            if blocked(tiers, boost["to_zone"]):
                log.info("rule 1: balancer boost %s to %s not handed out (%s)", boost["id"],
                         boost["to_zone"], tiers[boost["to_zone"]])
                continue
            self.phones.add_phone_boost(boost, balancer=True)
        base = self.base_state()
        to_phones = {}  # attendee_id -> messages, sent in order on that phone's socket
        for attendee_id, message in self.phones.plan(base):
            to_phones.setdefault(attendee_id, []).append(message)
        self.state = self.phones.overlay(base)
        if self.demo_auto:
            # After plan: a phone the balancer has just reached waits its 30 s (rule 3) before a
            # demo offer is even made, so the demo offer never sits unsent, losing its time. New
            # demo offers go out with the next tick. Real seconds: speed, loops and resets aside.
            self.phones.auto_offers(time.monotonic(), self.evening.t, self.tiers_now())
        text = json.dumps(self.state)  # serialize once, send the same text to every dashboard
        await asyncio.gather(*(self._send_dashboard(ws, text) for ws in list(self.dashboards)),
                             *(self._send_phone(a, msgs) for a, msgs in to_phones.items()))

    async def _send_dashboard(self, ws, text):
        if not await send_or_fail(ws, text):
            self.dashboards.discard(ws)

    async def _send_phone(self, attendee_id, messages):
        ws = self.phones.sockets.get(attendee_id)
        for message in messages:
            if message["type"] == "boost":
                # Rule 1 at the moment of sending: a reading may have come in since plan(), and the
                # sends before this one gave it time to (each send awaits).
                bid = message["boost"]["id"]
                if not self.phones.still_safe(attendee_id, bid, self.tiers_now()):
                    self.phones.withdraw(attendee_id, bid)
                    log.info("rule 1: offer %s to %s not sent, its target or the walk there is in "
                             "warning now", bid, attendee_id)
                    continue
            if ws is None or not await send_or_fail(ws, json.dumps(message)):
                if ws is not None and self.phones.sockets.get(attendee_id) is ws:
                    del self.phones.sockets[attendee_id]
                return

    async def run(self):
        loop = asyncio.get_running_loop()
        next_at = loop.time()
        while True:
            # Fixed schedule, so a tick that takes a few ms does not slow the rate below 2 Hz;
            # after a long stall (laptop asleep) we start again from now instead of bursting.
            next_at = max(next_at + TICK_S, loop.time())
            await asyncio.sleep(next_at - loop.time())
            await self.tick()


def mount_web_pages(app):
    """The static export (web/out): /p for phones, /ops and /sponsor (view only: they just read
    /ws/dashboard; control, sensor and ack refuse the tunnel), and /_next for their scripts and
    CSS. The pages find the server from their own address, so one tunnel to :8000 covers them all."""
    # Browsers ask for /favicon.ico by themselves and the export has none: 204 ("no icon")
    # instead of a 404 that shows up as an error in the phone's console.
    app.add_api_route("/favicon.ico", lambda: Response(status_code=204), include_in_schema=False)
    assets = WEB_OUT / "_next"
    if not assets.is_dir():
        log.warning("web/out is missing: no /p, /ops, /sponsor (build it with `npm run build` in web/)")
        return []
    served = []
    for name in ("p", "ops", "sponsor"):
        if (WEB_OUT / name / "index.html").is_file():
            app.mount(f"/{name}", StaticFiles(directory=WEB_OUT / name, html=True), name=f"page_{name}")
            served.append(name)
        else:
            log.warning("web/out/%s is missing: /%s is not served", name, name)
    app.mount("/_next", StaticFiles(directory=assets), name="next_assets")
    return served


def env_on(name):
    return os.environ.get(name, "on").lower() not in ("off", "0", "false", "no")


def create_app(source=None, balancer=None, loop=None, demo_auto=None):
    """One app = one Hub. Tests build a fresh app each; uvicorn uses `app` below.
    source: "sim" or "mock" (default: MP_STATE, else sim); balancer: default MP_BALANCER, else on;
    loop: default MP_LOOP, else on; demo_auto: default MP_DEMO_AUTO, else on."""
    source = source or os.environ.get("MP_STATE", "sim")
    balancer = env_on("MP_BALANCER") if balancer is None else balancer
    loop = env_on("MP_LOOP") if loop is None else loop
    demo_auto = env_on("MP_DEMO_AUTO") if demo_auto is None else demo_auto
    hub = Hub(source, balancer, loop, demo_auto)
    if hub.source == "sim":
        looping = f", loop at t = {hub.evening.loop_t}" if hub.loop else ", no loop"
        log.info("State from sim (balancer %s%s)", "on" if hub.balancer else "off", looping)
    else:
        log.info("State from mock")
    log.info("Demo offers (MP_DEMO_AUTO): %s", "on, ~15 s after a phone opens /p, then every ~60 s"
             if demo_auto else "off")

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        task = asyncio.create_task(hub.run())
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    app = FastAPI(title="MOVE, PLEASE! server", lifespan=lifespan)
    app.state.hub = hub
    # /ops and /sponsor run on :3000 (next dev) and fetch from :8000. WebSockets ignore CORS.
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                       allow_methods=["*"], allow_headers=["*"])

    @app.get("/api/state")
    async def get_state():
        return hub.state

    zone_ids = {z["id"] for z in hub.zones}

    def check_zone(zone_id):
        if zone_id is not None and zone_id not in zone_ids:
            raise HTTPException(422, f"unknown zone_id {zone_id!r}")

    @app.post("/api/sensor")
    async def sensor(reading: SensorReading, request: Request):
        ops_only(request)
        # A zone that is not in the scenario would get a tier nobody sees on the map:
        # 422, and vision's SensorSink prints why (e.g. a stale zone_id in vision/cameras.json).
        check_zone(reading.zone_id)
        # The new tier and alert reach /ws/dashboard with the next tick (<= 0.5 s).
        return {"tier": hub.on_reading(reading.model_dump())}

    @app.get("/api/control")
    async def control_buttons(request: Request):
        """For /ops: show the scenario buttons (reset, test offer)? Only on the laptop that runs
        the server. Through the tunnel the answer is no (local: false, not a 403, so the jurors'
        browser console stays clean), and POST /api/control itself is 403 there."""
        if through_tunnel(request):
            return {"local": False, "actions": []}
        return {"local": True, "actions": ["reset", "test_boost"]}

    @app.post("/api/control")
    async def control(cmd: Control, request: Request):
        ops_only(request)
        if cmd.action == "reset":
            hub.reset()
            return {"ok": True, "t": hub.evening.t, "clock": hub.state["clock"]}
        t = hub.evening.t
        boost, reason = hub.phones.create_test_boost(t, hub.tiers_now())
        if boost is None:
            return {"ok": False, "reason": reason}
        # Offers go out with the next tick (<= 0.5 s). Phones that had an offer in the last
        # 30 simulated minutes (30 real seconds at speed 60) or 3 already wait (rule 3).
        waiting = hub.phones.waiting_phones(boost, t, hub.tiers_now())
        return {"ok": True, "boost_id": boost["id"], "waiting_phones": waiting}

    @app.post("/api/ack/{alert_id}")
    async def ack(alert_id: str, request: Request):
        ops_only(request)
        already = hub.ack(alert_id)
        if already is None:
            raise HTTPException(404, f"unknown alert_id {alert_id!r}")
        # Idempotent: a double click on /ops is not an error.
        return {"ok": True, "alert_id": alert_id, "already": already}

    @app.post("/api/join")
    async def join(req: JoinRequest):
        check_zone(req.zone_id)
        if req.attendee_id not in hub.phones.attendees and len(hub.phones.attendees) >= MAX_ATTENDEES:
            raise HTTPException(503, "too many attendees")
        return hub.phones.join(req.model_dump(), hub.evening.t)

    @app.post("/api/event")
    async def event(ev: AttendeeEvent):
        check_zone(ev.zone_id)
        if ev.attendee_id not in hub.phones.attendees:
            raise HTTPException(404, "unknown attendee_id: POST /api/join first")
        # Offers, accepts and claims reach /ws/dashboard with the next tick (<= 0.5 s).
        result = hub.phones.event(ev.model_dump(), hub.evening.t)
        if hub.phones.refit_due:
            hub.refit_fraud()
        return result

    @app.websocket("/ws/attendee/{attendee_id}")
    async def ws_attendee(ws: WebSocket, attendee_id: str):
        if attendee_id not in hub.phones.attendees:
            await ws.close(code=4404)  # before accept, so the handshake is refused: join first
            return
        await ws.accept()
        try:
            await ws.send_text(json.dumps(hub.phones.hello(attendee_id, hub.evening.t)))
            # As for dashboards: registered after the first send, so only the tick writes on it.
            # A second page with the same id takes over; the first one gets nothing more.
            hub.phones.sockets[attendee_id] = ws
            while True:
                await ws.receive_text()  # the phone sends events by POST; this waits for the close
        except WebSocketDisconnect:
            pass
        finally:
            if hub.phones.sockets.get(attendee_id) is ws:
                del hub.phones.sockets[attendee_id]

    @app.websocket("/ws/dashboard")
    async def ws_dashboard(ws: WebSocket):
        await ws.accept()
        try:
            await ws.send_text(json.dumps(hub.state))  # first State right away, not at the next tick
            # Registered only after that first send: from here on only hub.tick() sends on this
            # socket, so two coroutines never write to it at the same time.
            hub.dashboards.add(ws)
            while True:
                await ws.receive_text()  # the dashboard sends nothing; this waits for the close
        except WebSocketDisconnect:
            pass
        finally:
            hub.dashboards.discard(ws)

    mount_web_pages(app)  # after the routes: /api and /ws are matched first
    return app


app = create_app()
