"""GET /api/state and WS /ws/dashboard with the mock State (contract #2)."""
import time

from fastapi.testclient import TestClient

from server.main import create_app
from server.mock_state import STEP_T, MockEvening, clock

STATE_KEYS = {"t", "clock", "seed", "speed", "zones", "boosts", "alerts", "metrics"}
ZONE_KEYS = {"id", "count", "density", "load", "wait_s", "tier", "trend", "pressure", "load_15m"}
METRIC_KEYS = {"peak_density", "minutes_over_4", "avg_wait_bar_s", "exit_rate_ppm",
               "moved_total", "reward_cost_lei", "sponsor_visits", "accept_rate", "peak_density_without"}
BOOST_KEYS = {"id", "type", "from_zones", "to_zone", "reward", "starts_t", "expires_t",
              "targets", "max_claims", "accepted", "claimed", "status", "reason"}
REWARD_KEYS = {"label", "value_lei", "sponsor_id", "alcohol"}


def check_state(s):
    assert set(s) == STATE_KEYS
    assert s["seed"] == 42 and s["clock"] == clock(s["t"])
    assert s["zones"], "the map needs zones"
    for z in s["zones"]:
        assert set(z) == ZONE_KEYS
        assert isinstance(z["count"], int) and z["count"] >= 0
        assert z["tier"] in {"normal", "advisory", "warning", "critical"}
        assert z["load_15m"] >= 0  # 15-minute forecast (sim/forecast.py)
    assert set(s["metrics"]) == METRIC_KEYS
    for b in s["boosts"]:
        assert set(b) == BOOST_KEYS and set(b["reward"]) == REWARD_KEYS
        assert b["targets"] >= b["accepted"] >= b["claimed"] >= 0


def test_clock_matches_contract_example():
    assert clock(0) == "18:00"     # as the sim (sim/run.py)
    assert clock(8460) == "20:21"  # contract #2
    assert clock(7 * 3600) == "01:00"  # past midnight


def test_mock_is_deterministic_and_follows_the_contract():
    a, b = MockEvening(), MockEvening()
    for _ in range(600):  # 5 simulated hours
        a.step()
        b.step()
        assert a.state() == b.state()
        check_state(a.state())
    assert a.t == 600 * STEP_T


def test_mock_has_hot_and_cold_zones():
    ev = MockEvening()
    max_load = {}
    for _ in range(480):  # 4 simulated hours
        ev.step()
        for z in ev.state()["zones"]:
            max_load[z["id"]] = max(max_load.get(z["id"], 0), z["load"])
    assert max_load["stage_main"] > 0.85 and max_load["bar_east"] > 0.85   # hot
    assert max_load["food_court_a"] < 0.5                                       # cold


def test_mock_boosts_respect_the_hard_rules():
    ev = MockEvening()
    seen = 0
    for _ in range(480):
        ev.step()
        s = ev.state()
        zones = {z["id"]: z for z in s["zones"]}
        for b in s["boosts"]:
            seen += 1
            src = zones[b["from_zones"][0]]
            assert b["targets"] <= 0.2 * src["count"]           # rule 2
            assert zones[b["to_zone"]]["load"] < 0.5            # goes to a cold zone
            assert b["reward"]["alcohol"] is False
            assert b["starts_t"] <= s["t"] < b["expires_t"]
    assert seen > 0


def test_no_mock_boost_towards_a_zone_in_warning():
    ev = MockEvening()
    ev.step()  # t = 30 s: the first boost is active
    assert ev.state()["boosts"]
    assert ev.state(tiers={"food_court_a": "warning"})["boosts"] == []   # rule 1
    assert ev.state(tiers={"food_court_a": "critical"})["boosts"] == []
    assert ev.state(tiers={"food_court_a": "advisory"})["boosts"]


def test_tiers_from_the_server_go_into_the_zones():
    s = MockEvening().state(tiers={"stage_main": "warning"})
    tiers = {z["id"]: z["tier"] for z in s["zones"]}
    assert tiers["stage_main"] == "warning" and tiers["bar_east"] == "normal"


def test_get_state():
    with TestClient(create_app()) as client:
        r = client.get("/api/state")
        assert r.status_code == 200
        check_state(r.json())


def test_cors_lets_the_local_dashboard_fetch_the_state():
    with TestClient(create_app()) as client:
        for origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
            r = client.get("/api/state", headers={"Origin": origin})
            assert r.headers["access-control-allow-origin"] == origin


def test_ws_dashboard_sends_a_state_twice_a_second():
    with TestClient(create_app()) as client:
        with client.websocket_connect("/ws/dashboard") as ws:
            first = ws.receive_json()  # sent right away on connect
            check_state(first)
            start = time.monotonic()
            states = [ws.receive_json() for _ in range(6)]
            elapsed = time.monotonic() - start
    for s in states:
        check_state(s)
    ts = [s["t"] for s in states]
    assert all(b - a == STEP_T for a, b in zip(ts, ts[1:])), ts   # one tick each, none skipped
    assert 2.0 <= elapsed <= 4.0, elapsed  # 6 ticks at 0.5 s (the first may come early)


def test_closed_dashboard_is_forgotten():
    app = create_app()
    hub = app.state.hub
    with TestClient(app) as client:
        with client.websocket_connect("/ws/dashboard") as ws:
            ws.receive_json()
            ws.receive_json()  # a tick reached it, so it is registered
            assert len(hub.dashboards) == 1
        deadline = time.monotonic() + 2
        while hub.dashboards and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not hub.dashboards


def test_two_dashboards_get_the_same_state():
    with TestClient(create_app()) as client:
        with client.websocket_connect("/ws/dashboard") as a, client.websocket_connect("/ws/dashboard") as b:
            a.receive_json()
            b.receive_json()
            sa, sb = a.receive_json(), b.receive_json()
            while sa["t"] != sb["t"]:  # one of them may have connected a tick later
                if sa["t"] < sb["t"]:
                    sa = a.receive_json()
                else:
                    sb = b.receive_json()
            assert sa == sb
