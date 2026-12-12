"""FastAPI server: REST + WebSockets from shared/contracts.md, in one process.

Run from the repo root:
    ..\\.venv\\Scripts\\python.exe -m uvicorn server.main:app --port 8000

Until Dev A's sim is ready, the State is a deterministic mock (server/mock_state.py).
Phones (join, offers, accept/claim, anti-fraud) live in server/phones.py.
"""
import asyncio
import contextlib
import json
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from server.mock_state import TICK_S, MockEvening
from server.phones import Phones
from vision.tiers import TIER_LEVEL, TierEngine

SEND_TIMEOUT_S = 0.4  # a page slower than this is dropped, so it cannot hold back the 2 Hz tick
MAX_ATTENDEES = 5000  # the tunnel is public: cap what anyone can make us keep in memory
ATTENDEE_ID = r"^[A-Za-z0-9_-]{1,64}$"  # anonymous, generated on the phone (contract #5)
AgeBand = Literal["<16", "16-17", "18+"]
# The quick tunnel exposes all of :8000, so jurors' phones could reach /docs and its buttons.
# Cloudflare adds these headers to every request that comes through it; ops-only endpoints
# refuse such requests. (Not x-forwarded-for: a Next.js proxy on the laptop adds that one too.)
TUNNEL_HEADERS = ("cf-connecting-ip", "cf-ray")


def ops_only(request: Request):
    if any(h in request.headers for h in TUNNEL_HEADERS):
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
    """POST /api/control. reset = the mock evening starts again (offers, offer limits, tiers and
    alerts too); test_boost = a boost for the open phones now. play/pause/speed/scenario/balancer
    come with the sim."""
    model_config = ConfigDict(extra="forbid")

    action: Literal["reset", "test_boost"]


async def send_or_fail(ws, text):
    try:
        await asyncio.wait_for(ws.send_text(text), SEND_TIMEOUT_S)
        return True
    except Exception:  # closed, broken or too slow: the caller forgets it; the page reconnects
        return False


class Hub:
    """Everything the server keeps in memory. Only the event loop touches it, so no locks
    (vision.tiers is not thread-safe; async handlers all run on the one event loop)."""

    def __init__(self):
        self.evening = MockEvening()
        # vision/README.md: a zone's readings must come from one source, in ts order, so
        # one TierEngine per source; the zone's tier is the most severe of them.
        self.engines = {}        # source -> TierEngine
        self.tiers = {}          # zone_id -> tier, shown in State.zones[].tier
        self.alerts = []         # Alert (contract #6), shown in State.alerts
        self.dashboards = set()  # open /ws/dashboard sockets
        self.phones = Phones(self.evening.zones)
        self.state = self.build_state()

    def base_state(self):
        """The evening's State plus the boosts meant for phones, before the phones are counted in."""
        state = self.evening.state(tiers=self.tiers, alerts=self.alerts)
        state["boosts"] += self.phones.state_boosts(state["t"], self.tiers)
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
        """POST /api/control reset: the same deterministic evening from t = 0 (seed 42).
        Tiers and alerts go too: with t back at 0, the old engines would see time run backwards."""
        self.evening = MockEvening()
        self.engines.clear()
        self.tiers.clear()
        self.alerts.clear()
        self.phones.reset()
        self.state = self.build_state()

    def on_reading(self, reading):
        """POST /api/sensor, as in vision/README.md: TierEngine -> zone tier + Alert."""
        engine = self.engines.setdefault(reading["source"], TierEngine())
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
        self.evening.step()
        base = self.base_state()
        to_phones = {}  # attendee_id -> messages, sent in order on that phone's socket
        for attendee_id, message in self.phones.plan(base):
            to_phones.setdefault(attendee_id, []).append(message)
        self.state = self.phones.overlay(base)
        text = json.dumps(self.state)  # serialize once, send the same text to every dashboard
        await asyncio.gather(*(self._send_dashboard(ws, text) for ws in list(self.dashboards)),
                             *(self._send_phone(a, msgs) for a, msgs in to_phones.items()))

    async def _send_dashboard(self, ws, text):
        if not await send_or_fail(ws, text):
            self.dashboards.discard(ws)

    async def _send_phone(self, attendee_id, messages):
        ws = self.phones.sockets.get(attendee_id)
        for message in messages:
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


def create_app():
    """One app = one Hub. Tests build a fresh app each; uvicorn uses `app` below."""
    hub = Hub()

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

    @app.post("/api/sensor")
    async def sensor(reading: SensorReading, request: Request):
        ops_only(request)
        # The new tier and alert reach /ws/dashboard with the next tick (<= 0.5 s).
        return {"tier": hub.on_reading(reading.model_dump())}

    @app.post("/api/control")
    async def control(cmd: Control, request: Request):
        ops_only(request)
        if cmd.action == "reset":
            hub.reset()
            return {"ok": True, "t": hub.evening.t, "clock": hub.state["clock"]}
        t = hub.evening.t
        boost, reason = hub.phones.create_test_boost(t, hub.tiers)
        if boost is None:
            return {"ok": False, "reason": reason}
        # Offers go out with the next tick (<= 0.5 s). Phones that had an offer in the last
        # 30 simulated minutes (30 real seconds at speed 60) or 3 already wait (rule 3).
        return {"ok": True, "boost_id": boost["id"], "waiting_phones": hub.phones.waiting_phones(boost, t)}

    @app.post("/api/ack/{alert_id}")
    async def ack(alert_id: str, request: Request):
        ops_only(request)
        already = hub.ack(alert_id)
        if already is None:
            raise HTTPException(404, f"unknown alert_id {alert_id!r}")
        # Idempotent: a double click on /ops is not an error.
        return {"ok": True, "alert_id": alert_id, "already": already}

    zone_ids = {z["id"] for z in hub.evening.zones}

    def check_zone(zone_id):
        if zone_id is not None and zone_id not in zone_ids:
            raise HTTPException(422, f"unknown zone_id {zone_id!r}")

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
        return hub.phones.event(ev.model_dump(), hub.evening.t)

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

    return app


app = create_app()
