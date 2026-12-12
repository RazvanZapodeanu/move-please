"""The server on Dev A's simulation: State from sim/, the balancer's boosts on phones, the mock
as fallback, zone ids from saturday.json, /p from web/out.

The real evening is computed once (about 20 s) and then cached in server/.cache/, so only the
first run of these tests on a machine is slow; the unit tests use a tiny hand-made run.
"""
import asyncio
import json
import re
import time

import pytest
from fastapi.testclient import TestClient

import server.main
from server.evening import STEP_T, WALK_PATHS, clock, load_scenario, load_zones
from server.main import WEB_OUT, create_app
from server.sim_evening import LOOP_HOLD_S, SimEvening, activity_end, cache_key, load_run
from vision.fraud import FraudDetector

ZONES = load_zones()
IDS = [z["id"] for z in ZONES]
SENSOR = {"source": "cv", "count": 900, "density": 4.5, "speed_var": 0.001, "pressure": 0.0045,
          "confidence": 0.8}


def fake_run(boosts=(), tiers=None, steps=10):
    """A run as load_run returns it, 10 steps of 10 s, every zone at load 0.5."""
    tiers = tiers or {}
    zone = {"count": 1000, "density": 1.0, "load": 0.5, "wait_s": 0, "trend": 0.0, "pressure": 0.0}
    metrics = {"peak_density": 1.0, "minutes_over_4": 0, "avg_wait_bar_s": 0, "exit_rate_ppm": 0,
               "moved_total": 0, "reward_cost_lei": 0, "sponsor_visits": 0, "accept_rate": 0.12}
    return {"seed": 42, "dt_s": 10, "boosts": list(boosts),
            "steps": [{"t": i * 10, "metrics": dict(metrics),
                       "zones": [dict(zone, id=zid, tier=tiers.get(zid, "normal"), count=1000 + i)
                                 for zid in IDS]} for i in range(steps)]}


def sim_boost(bid, starts_t, to_zone="stage_east"):
    return {"id": bid, "type": "flash", "from_zones": ["stage_main"], "to_zone": to_zone,
            "reward": {"label": "Festival bonus", "value_lei": 5, "sponsor_id": "sp_fictional", "alcohol": False},
            "starts_t": starts_t, "expires_t": starts_t + 900, "targets": 50, "max_claims": 50,
            "claimed": 20, "status": "active", "reason": "Optional nearby visit"}


# ------------------------------------------------------------------ zones (saturday.json)

def test_server_zones_are_the_scenarios():
    assert IDS == [z["id"] for z in load_scenario()["zones"]]
    for z in ZONES:
        assert z["neighbors"], f"{z['id']} has no walking path (anti-fraud needs them)"
    named = {zid for a, b, _, _ in WALK_PATHS for zid in (a, b)}
    assert named <= set(IDS)  # no path to a zone the scenario does not have


def test_every_balancer_target_is_within_5_minutes_of_the_hot_zone():
    walk = FraudDetector(ZONES).walk_time
    for target in ("stage_east", "food_court_a", "chill_garden", "sponsor_lounge"):
        assert walk("stage_main", target) <= 300, target


def test_vision_camera_points_at_a_scenario_zone():
    import json
    from pathlib import Path
    cams = json.loads((Path(server.main.REPO) / "vision" / "cameras.json").read_text(encoding="utf-8"))
    assert {c["zone_id"] for c in cams.values()} <= set(IDS)


# ------------------------------------------------------------------ SimEvening (unit)

def test_sim_evening_plays_the_steps_at_the_server_tick():
    ev = SimEvening(ZONES, fake_run())
    assert ev.state()["zones"][0]["count"] == 1000
    ev.step()
    s = ev.state()
    assert s["t"] == STEP_T and s["clock"] == clock(STEP_T) == "18:00"
    assert s["zones"][0]["count"] == 1000 + STEP_T // 10  # the sim's step at t = 30 s
    assert s["boosts"] == []  # the balancer's boosts go through Phones, not straight in
    for _ in range(10):
        ev.step()
    assert ev.t == 90  # the evening stops at its last State instead of running past it


def test_tier_is_the_worse_of_the_sim_and_the_sensors():
    ev = SimEvening(ZONES, fake_run(tiers={"bar_east": "advisory"}))
    tiers = {z["id"]: z["tier"] for z in ev.state(tiers={"stage_east": "warning", "bar_east": "normal"})["zones"]}
    assert tiers["stage_east"] == "warning"   # the camera sees what the sim does not
    assert tiers["bar_east"] == "advisory"    # a calm sensor does not hide the sim's tier
    assert tiers["stage_main"] == "normal"


def test_each_balancer_boost_is_handed_over_once_when_it_starts():
    ev = SimEvening(ZONES, fake_run([sim_boost("b_3_1", 30), sim_boost("b_6_1", 60)]))
    assert ev.new_boosts() == []
    ev.step()                                            # t = 30
    first = ev.new_boosts()
    assert [b["id"] for b in first] == ["b_3_1"]
    assert first[0]["accepted"] == first[0]["claimed"] == 20  # sim: an accept walks right away
    assert ev.new_boosts() == []
    ev.step()                                            # t = 60
    assert [b["id"] for b in ev.new_boosts()] == ["b_6_1"]


def test_after_a_reset_the_same_boosts_get_new_ids():
    run = fake_run([sim_boost("b_3_1", 30)])
    again = SimEvening(ZONES, run, evening_no=2)
    again.step()
    assert [b["id"] for b in again.new_boosts()] == ["b_3_1_r2"]
    assert run["boosts"][0]["id"] == "b_3_1"  # the run itself is not changed


def test_a_run_with_other_zones_is_refused():
    run = fake_run()
    run["steps"][0]["zones"] = run["steps"][0]["zones"][1:]
    with pytest.raises(ValueError):
        SimEvening(ZONES, run)


# ------------------------------------------------------------------ the real sim

@pytest.fixture(scope="module")
def run():
    return load_run(balancer=True)


def test_real_run_follows_the_contract(run):
    assert run["seed"] == 42 and run["dt_s"] == 10
    assert [z["id"] for z in run["steps"][0]["zones"]] == IDS
    assert run["boosts"], "on saturday the balancer must act"
    for b in run["boosts"]:
        assert b["from_zones"] and b["to_zone"] in IDS and b["reward"]["alcohol"] is False   # rule 4
        assert b["targets"] >= b["claimed"] >= 0


def test_real_run_shows_the_forecast_but_the_balancer_starts_on_the_load_now(run):
    """sim/forecast.py: every zone carries load_15m, for /ops only; the first boost leaves
    stage_main once its load now is over 0.85, not when its forecast is."""
    assert all("load_15m" in z for step in run["steps"] for z in step["zones"])
    first = run["boosts"][0]
    step = run["steps"][first["starts_t"] // run["dt_s"]]
    main = next(z for z in step["zones"] if z["id"] == first["from_zones"][0])
    assert main["load"] > 0.85
    before = run["steps"][first["starts_t"] // run["dt_s"] - 1]
    assert next(z for z in before["zones"] if z["id"] == main["id"])["load_15m"] > 0.85  # forecast was over earlier


def test_real_balancer_boosts_stay_within_20_percent(run):
    """Rule 2 per wave: the boosts that start together from a zone target <= 20% of its people."""
    waves = {}
    for b in run["boosts"]:
        waves.setdefault((b["from_zones"][0], b["starts_t"]), []).append(b)
    for (src, t), boosts in waves.items():
        people = next(z["count"] for z in run["steps"][t // run["dt_s"]]["zones"] if z["id"] == src)
        assert sum(b["targets"] for b in boosts) <= 0.2 * people + 5 * len(boosts), (src, t)  # 1 agent = 5


def test_cache_key_follows_the_balancer_switch():
    assert cache_key("saturday", True) != cache_key("saturday", False)


def wait_until(predicate, seconds=10):
    deadline = time.monotonic() + seconds
    while not predicate():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.05)


def test_server_plays_the_sim_and_its_boosts_reach_a_phone(run):
    """Criterion 4 with the balancer: a boost of the sim arrives on an open, opted-in phone.
    Demo mode off (a real festival): in demo mode the demo path comes first (next test)."""
    app = create_app(source="sim", demo_auto=False)
    hub = app.state.hub
    assert hub.source == "sim" and hub.balancer
    first = run["boosts"][0]
    with TestClient(app) as client:
        s = client.get("/api/state").json()
        assert [z["id"] for z in s["zones"]] == IDS
        assert client.post("/api/join", json={"attendee_id": "a_1", "age_band": "18+", "opt_in": True,
                                              "zone_id": None}).json()["ok"]
        with client.websocket_connect("/ws/attendee/a_1") as ws:
            assert ws.receive_json()["type"] == "hello"
            wait_until(lambda: "a_1" in hub.phones.sockets)
            hub.evening.t = first["starts_t"] - STEP_T  # skip the quiet start of the evening
            m = ws.receive_json()
            while m["type"] != "boost":
                m = ws.receive_json()
        offer = m["boost"]
        assert offer["id"] in {b["id"] for b in run["boosts"] if b["starts_t"] == first["starts_t"]}
        assert "reason" not in offer and offer["text"].startswith("Festival bonus la ")   # rule 5
        wait_until(lambda: any(b["id"] == offer["id"] and b["targets"] == first["targets"] + 1
                               for b in client.get("/api/state").json()["boosts"]))      # /ops sees it


def test_demo_mode_jurors_phone_gets_the_test_boost_while_the_balancer_runs(run):
    """MP_DEMO_AUTO on, the balancer's boosts are running when a juror opens /p: nothing from the
    balancer takes the phone's first offer, so the operator's test boost arrives at once."""
    app = create_app(source="sim", demo_auto=True)
    hub = app.state.hub
    with TestClient(app) as client:
        hub.evening.t = run["boosts"][0]["starts_t"] + STEP_T
        wait_until(lambda: client.get("/api/state").json()["boosts"])        # balancer boosts on
        client.post("/api/join", json={"attendee_id": "a_jury", "age_band": "18+", "opt_in": True,
                                       "zone_id": None})
        with client.websocket_connect("/ws/attendee/a_jury") as ws:
            assert ws.receive_json()["type"] == "hello"
            wait_until(lambda: "a_jury" in hub.phones.sockets)
            time.sleep(1.5)                                   # 3 ticks with the balancer running
            assert client.get("/api/state").json()["boosts"]
            r = client.post("/api/control", json={"action": "test_boost"}).json()
            assert r["ok"] and r["waiting_phones"] == 1
            m = ws.receive_json()                              # the first offer: the test boost
            assert m["type"] == "boost" and m["boost"]["id"] == r["boost_id"]


def test_camera_warning_on_a_balancer_target_blocks_only_that_target(run):
    """Rule 1: the sim planned boosts to stage_east; the camera puts stage_east in warning."""
    app = create_app(source="sim")
    hub = app.state.hub
    first = run["boosts"][0]
    with TestClient(app) as client:
        hub.evening.t = first["starts_t"] - STEP_T
        wait_until(lambda: {"stage_east", "food_court_a"} <= {b["to_zone"] for b in client.get("/api/state").json()["boosts"]})
        r = client.post("/api/sensor", json=dict(SENSOR, zone_id="stage_east", ts=hub.evening.t))
        assert r.json() == {"tier": "warning"}
        wait_until(lambda: "stage_east" not in {b["to_zone"] for b in client.get("/api/state").json()["boosts"]})
        s = client.get("/api/state").json()
        assert "food_court_a" in {b["to_zone"] for b in s["boosts"]}
        assert next(z for z in s["zones"] if z["id"] == "stage_east")["tier"] == "warning"


def test_reset_starts_the_sim_evening_again():
    app = create_app(source="sim")
    hub = app.state.hub
    with TestClient(app) as client:
        wait_until(lambda: hub.evening.t >= 2 * STEP_T)
        assert client.post("/api/control", json={"action": "reset"}).json()["t"] == 0
        assert hub.evening.source == "sim" and hub.evening.suffix == "_r2"


# ------------------------------------------------------------------ switches and fallback

def test_mp_state_mock_switches_to_the_mock(monkeypatch):
    monkeypatch.setenv("MP_STATE", "mock")
    hub = create_app().state.hub
    assert hub.source == "mock" and hub.evening.source == "mock"
    assert [z["id"] for z in hub.state["zones"]] == IDS  # same zones as the sim


def test_mp_balancer_off_plays_the_evening_without_boosts(monkeypatch):
    monkeypatch.setenv("MP_BALANCER", "off")
    hub = create_app(source="sim").state.hub
    assert hub.source == "sim" and not hub.balancer
    assert hub.sim_run["boosts"] == []


def test_a_broken_sim_falls_back_to_the_mock(monkeypatch):
    def broken(**_):
        raise ImportError("sim/ is broken")
    monkeypatch.setattr(server.main, "load_run", broken)
    with TestClient(create_app(source="sim")) as client:
        assert client.app.state.hub.source == "mock"
        assert client.get("/api/state").status_code == 200


def test_unknown_zone_reading_is_refused():
    with TestClient(create_app(source="mock")) as client:
        r = client.post("/api/sensor", json=dict(SENSOR, zone_id="exit_e1", ts=0))
        assert r.status_code == 422 and "exit_e1" in r.text
        assert client.post("/api/sensor", json=dict(SENSOR, zone_id="stage_east", ts=0)).status_code == 200


# ------------------------------------------------------------------ /p from web/out

@pytest.mark.skipif(not (WEB_OUT / "p" / "index.html").is_file(), reason="web/out not built")
@pytest.mark.parametrize("name", ["p", "ops", "sponsor"])
def test_web_pages_are_served_from_the_static_export(name):
    with TestClient(create_app(source="mock")) as client:
        page = client.get(f"/{name}/")
        assert page.status_code == 200 and "text/html" in page.headers["content-type"]
        assert "MOVE, PLEASE!" in page.text
        assert client.get(f"/{name}", follow_redirects=True).status_code == 200
        for asset in re.findall(r'(?:href|src)="(/_next/static/[^"]+)"', page.text):
            assert client.get(asset).status_code == 200, asset
        assert client.get("/favicon.ico").status_code == 204   # no icon, and no 404 in the console


TUNNEL = {"cf-ray": "8f00000000000000-OTP", "cf-connecting-ip": "198.51.100.7"}


@pytest.mark.skipif(not (WEB_OUT / "ops" / "index.html").is_file(), reason="web/out not built")
def test_through_the_tunnel_ops_is_view_only():
    with TestClient(create_app(source="mock")) as client:
        assert client.get("/ops/", headers=TUNNEL).status_code == 200
        with client.websocket_connect("/ws/dashboard", headers=TUNNEL) as ws:
            assert "zones" in ws.receive_json()
        assert client.post("/api/control", json={"action": "reset"}, headers=TUNNEL).status_code == 403
        assert client.post("/api/ack/al_0001", headers=TUNNEL).status_code == 403
        reading = {"zone_id": "stage_east", "ts": 0, "source": "cv", "count": 900, "density": 4.5,
                   "speed_var": 0.001, "pressure": 0.0045, "confidence": 0.8}
        assert client.post("/api/sensor", json=reading, headers=TUNNEL).status_code == 403


# ------------------------------------------------------------------ demo loop

def test_loop_point_is_after_the_last_change():
    assert activity_end(fake_run()) == 90                                   # counts change each step
    assert activity_end(fake_run([sim_boost("b_3_1", 30)])) == 930          # ... the boost ends later
    ev = SimEvening(ZONES, fake_run(steps=200))
    assert ev.loop_t == min(1990 + LOOP_HOLD_S, ev.end_t)


def test_real_evening_moves_until_3_am_and_loops_at_its_end(run):
    """saturday.json has events all evening (18:00-03:00): /ops never freezes, and the demo loop
    comes at the end of the evening (before, the evening stood still from t = 4340, ~72 s real)."""
    end = run["steps"][-1]["t"]
    assert end == 32400                                              # 03:00
    for hour in range(9):                                            # zones change every hour
        steps = [s for s in run["steps"] if hour * 3600 <= s["t"] < (hour + 1) * 3600]
        assert len({tuple(z["count"] for z in s["zones"]) for s in steps}) > 300
        assert any(hour * 3600 <= b["starts_t"] < (hour + 1) * 3600 for b in run["boosts"])
    assert activity_end(run) >= end
    assert SimEvening(ZONES, run).loop_t == end


def test_hub_starts_the_evening_again_and_phones_keep_rule_3():
    hub = server.main.Hub(source="sim", balancer=True, loop=True)
    hub.phones.join({"attendee_id": "a_1", "age_band": "18+", "opt_in": True, "zone_id": None}, 0)
    hub.phones.attendees["a_1"].offers["b_85_1"] = 870
    hub.evening.t = hub.evening.loop_t
    asyncio.run(hub.tick())
    assert hub.evening.t == 0 and hub.state["t"] == 0 and hub.evening_no == 2
    assert hub.phones.attendees["a_1"].offers["b_85_1"] == 870 - hub.evening.loop_t
    asyncio.run(hub.tick())
    assert hub.evening.t == STEP_T


# ------------------------------------------------------------------ rule 1 end to end (docs/REVIEW.md, problem 1)

class FakeSocket:
    def __init__(self):
        self.sent = []

    async def send_text(self, text):
        self.sent.append(json.loads(text))


def offers_to(socket, zone_id):
    return [m["boost"]["id"] for m in socket.sent if m["type"] == "boost" and m["boost"]["to_zone"] == zone_id]


def test_live_evening_without_sensors_is_the_precomputed_run(run):
    from sim.run import Evening
    ev = SimEvening(ZONES, run, live=Evening())
    while ev.t < 2400:
        ev.step()
    n = 2400 // 10 + 1
    assert ev.steps[:n] == run["steps"][:n]
    assert ev.boosts == [b for b in run["boosts"] if b["starts_t"] <= 2400]


def test_the_live_balancer_plans_nothing_to_a_zone_the_camera_has_in_warning(run):
    from sim.run import Evening
    ev = SimEvening(ZONES, run, live=Evening())
    while ev.t < 3000:
        ev.step({"stage_east": "warning"})
    targets = {b["to_zone"] for b in ev.boosts}
    assert ev.boosts and "stage_east" not in targets           # it balances, around stage_east
    assert "stage_east" in {b["to_zone"] for b in run["boosts"] if b["starts_t"] <= 3000}  # without the camera it would


def test_after_the_demo_loop_no_boost_goes_to_the_zone_the_camera_has_in_warning(run):
    """The review's case: camera warning on stage_east, the demo loop, then the balancer's first
    boosts (t = 860 on, stage_east among their targets without the camera). Before, the loop
    cleared the tier and 1 -> 5 boosts to stage_east showed up for ~7 s."""
    hub = server.main.Hub(source="sim", balancer=True, loop=True)
    hub.phones.join({"attendee_id": "a_1", "age_band": "18+", "opt_in": True, "zone_id": None}, 0)
    phone = hub.phones.sockets["a_1"] = FakeSocket()
    assert hub.on_reading(dict(SENSOR, zone_id="stage_east", ts=4000)) == "warning"
    [alert] = hub.alerts
    hub.evening.t = hub.evening.loop_t

    async def evening():
        await hub.tick()                                     # the loop: t back to 0
        assert hub.evening.t == 0 and hub.evening_no == 2
        assert hub.tiers["stage_east"] == "warning"          # the camera's tier stays
        assert hub.alerts == [alert] and alert["needs_ack"]  # and so does its alert
        # a reading stamped just before the loop, then the camera going on from t = 0
        hub.on_reading(dict(SENSOR, zone_id="stage_east", ts=hub.evening.loop_t - 10))
        hub.on_reading(dict(SENSOR, zone_id="stage_east", ts=0))
        shown = set()
        while hub.evening.t < 1800:
            await hub.tick()
            shown |= {b["to_zone"] for b in hub.state["boosts"]}
            assert hub.state["zones"][IDS.index("stage_east")]["tier"] == "warning"
        return shown

    shown = asyncio.run(evening())
    assert "stage_east" not in shown and "stage_east" not in {b["to_zone"] for b in hub.evening.boosts}
    assert offers_to(phone, "stage_east") == []
    assert {"food_court_a", "sponsor_lounge"} & shown       # the balancer works around it
    assert phone.sent and any(m["type"] == "boost" for m in phone.sent)


def test_an_offer_is_checked_again_when_it_is_sent():
    """A reading puts the target in warning between plan() and the send: the offer stays home
    and does not use up one of the phone's 3 offers (rule 3)."""
    hub = server.main.Hub(source="mock", balancer=False, loop=False)
    hub.phones.join({"attendee_id": "a_1", "age_band": "18+", "opt_in": True, "zone_id": None}, 0)
    phone = hub.phones.sockets["a_1"] = FakeSocket()
    bid = hub.phones.create_test_boost(hub.evening.t, hub.tiers_now())[0]["id"]
    base = hub.base_state()
    messages = [m for aid, m in hub.phones.plan(base) if aid == "a_1"]
    hub.state = hub.phones.overlay(base)
    assert [m["boost"]["id"] for m in messages if m["type"] == "boost"] == [bid]
    hub.on_reading(dict(SENSOR, zone_id="food_court_a", ts=hub.evening.t))   # food_court_a: warning
    asyncio.run(hub._send_phone("a_1", messages))
    assert offers_to(phone, "food_court_a") == []
    assert bid not in hub.phones.attendees["a_1"].offers and hub.phones.offered[bid] == 0


def test_no_loop_when_switched_off():
    hub = server.main.Hub(source="sim", balancer=True, loop=False)
    hub.evening.t = hub.evening.end_t
    asyncio.run(hub.tick())
    assert hub.evening.t == hub.evening.end_t and hub.evening_no == 1


def test_mp_loop_off(monkeypatch):
    monkeypatch.setenv("MP_LOOP", "off")
    assert server.main.env_on("MP_LOOP") is False
    monkeypatch.setenv("MP_LOOP", "on")
    assert server.main.env_on("MP_LOOP") is True


# ------------------------------------------------------------------ reward spend

def test_reward_spend_adds_claims_times_reward_value_as_boosts_start():
    ev = SimEvening(ZONES, fake_run([sim_boost("b_3_1", 30), sim_boost("b_6_1", 60)]))
    assert ev.state()["metrics"]["reward_cost_lei"] == 0
    ev.step()                                                       # t = 30: b_3_1 started
    assert ev.state()["metrics"]["reward_cost_lei"] == 20 * 5       # claimed x value_lei
    ev.step()                                                       # t = 60: b_6_1 too
    assert ev.state()["metrics"]["reward_cost_lei"] == 2 * 20 * 5


def test_real_reward_spend_is_claims_times_value_not_one_leu_per_person(run):
    ev = SimEvening(ZONES, run)
    ev.t = ev.end_t
    m = ev.state()["metrics"]
    assert m["reward_cost_lei"] == sum(b["claimed"] * b["reward"]["value_lei"] for b in run["boosts"])
    assert m["reward_cost_lei"] == 5 * m["moved_total"]  # every reward of the sim's balancer is worth 5 lei


# ------------------------------------------------------------------ with / without the balancer

def test_peak_without_comes_from_the_other_run_at_the_same_t():
    on, off = fake_run(), fake_run()
    for i, step in enumerate(off["steps"]):
        step["metrics"]["peak_density"] = 2.0 + i / 10
    ev = SimEvening(ZONES, on, baseline=off)
    ev.step()                                                       # t = 30 -> step 3
    m = ev.state()["metrics"]
    assert m["peak_density"] == 1.0 and m["peak_density_without"] == 2.3
    assert SimEvening(ZONES, on).state()["metrics"]["peak_density_without"] is None


def test_real_evening_without_is_worse_than_with(run):
    off = load_run(balancer=False)
    ev = SimEvening(ZONES, run, baseline=off)
    ev.t = ev.end_t
    m = ev.state()["metrics"]
    # what `python -m sim.run` prints for seed 42: OFF 3.4610, ON 2.8800 (balancer on the load now;
    # 2.9742 when it started on the 15-minute forecast, which spent rule 3's 3 offers early)
    assert round(m["peak_density_without"], 4) == 3.4610 and round(m["peak_density"], 4) == 2.8800


def test_hub_sends_peak_without():
    hub = server.main.Hub(source="sim", balancer=True)
    hub.evening.t = hub.evening.end_t
    m = hub.build_state()["metrics"]
    assert m["peak_density_without"] > m["peak_density"]
    hub_off = server.main.Hub(source="sim", balancer=False)
    hub_off.evening.t = hub_off.evening.end_t
    m = hub_off.build_state()["metrics"]
    assert m["peak_density_without"] == m["peak_density"]        # the run shown IS the one without


def test_server_clock_is_the_sims_clock():
    from sim.run import simulate
    for s in simulate(3, scenario="saturday", balancer=False, seed=42):
        assert clock(s.t) == s.clock
    assert clock(0) == "18:00"
