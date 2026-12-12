"""POST /api/sensor -> vision.tiers -> State.zones[].tier + State.alerts (vision/README.md)."""
import socket
import threading
import time

import pytest
import requests
import uvicorn
from fastapi.testclient import TestClient

from server.main import create_app
from vision import fake_sensor
from vision.sensor_out import make_reading, validate_reading

CONTRACT_EXAMPLE = {"zone_id": "stage_main", "ts": 8455, "source": "cv", "count": 39800,
                    "density": 1.33, "speed_var": 0.0012, "pressure": 0.0016, "confidence": 0.8}
ALERT_KEYS = {"id", "zone_id", "tier", "score", "reason", "ts", "suggested", "needs_ack"}  # contract #6


def reading(zone_id, ts, density, source="cv"):
    return dict(CONTRACT_EXAMPLE, zone_id=zone_id, ts=ts, density=density, source=source,
                count=round(density * 1000))


def zone_tier(state, zone_id):
    return next(z["tier"] for z in state["zones"] if z["id"] == zone_id)


def wait_for(ws, condition, max_states=6):
    """Next State on the socket for which condition(state) holds (the change lands at a tick)."""
    for _ in range(max_states):
        s = ws.receive_json()
        if condition(s):
            return s
    raise AssertionError("condition not met within 3 s of States")


def test_contract_example_is_accepted():
    with TestClient(create_app()) as client:
        r = client.post("/api/sensor", json=CONTRACT_EXAMPLE)
        assert r.status_code == 200 and r.json() == {"tier": "normal"}


def test_vision_readings_are_accepted():
    """What vision/ sends (make_reading) is what the server takes."""
    r0 = make_reading("exit_e1", 120.0, 2.1, speed_var=0.002, area_m2=1200.0)
    assert validate_reading(r0) == []
    with TestClient(create_app()) as client:
        assert client.post("/api/sensor", json=r0).status_code == 200


@pytest.mark.parametrize("change", [
    {"density": 13.0},              # not physical
    {"confidence": 1.5},
    {"count": -1},
    {"ts": -5},
    {"source": "camera"},           # not in contract #3
    {"zone_id": ""},
    {"extra_field": 1},             # contract #3 has no such field
    {"density": "lots"},
])
def test_bad_readings_get_422_and_vision_agrees(change):
    bad = dict(CONTRACT_EXAMPLE, **change)
    assert validate_reading(bad), "vision should reject it too"
    with TestClient(create_app()) as client:
        assert client.post("/api/sensor", json=bad).status_code == 422


def test_missing_field_gets_422():
    bad = {k: v for k, v in CONTRACT_EXAMPLE.items() if k != "pressure"}
    with TestClient(create_app()) as client:
        assert client.post("/api/sensor", json=bad).status_code == 422


def test_spike_gives_warning_and_alert_on_the_dashboard():
    with TestClient(create_app()) as client:
        for i in range(15):  # 30 calm simulated minutes
            assert client.post("/api/sensor", json=reading("stage_main", i * 120, 1.5)).json() == {"tier": "normal"}
        r = client.post("/api/sensor", json=reading("stage_main", 15 * 120, 4.4))
        assert r.json() == {"tier": "warning"}  # over 4/m2
        with client.websocket_connect("/ws/dashboard") as ws:
            s = wait_for(ws, lambda st: st["alerts"])
    assert zone_tier(s, "stage_main") == "warning"
    assert zone_tier(s, "bar_main_1") == "normal"
    [alert] = s["alerts"]
    assert set(alert) == ALERT_KEYS
    assert alert["zone_id"] == "stage_main" and alert["tier"] == "warning" and alert["needs_ack"] is True
    assert alert["id"] == "al_0001" and alert["ts"] == 15 * 120


def test_alert_only_when_the_tier_goes_up():
    with TestClient(create_app()) as client:
        for i, d in enumerate([4.2, 4.3, 4.4, 5.5, 5.6]):  # warning x3, then critical x2
            client.post("/api/sensor", json=reading("stage_main", i * 2, d))
        alerts = client.app.state.hub.alerts
    assert [a["tier"] for a in alerts] == ["warning", "critical"]


def test_warning_on_the_target_zone_stops_the_mock_boost():
    """Rule 1 end to end: a sensor puts bar_east_2 in warning, its boost disappears."""
    with TestClient(create_app()) as client:
        with client.websocket_connect("/ws/dashboard") as ws:
            before = ws.receive_json()
            assert any(b["to_zone"] == "bar_east_2" for b in before["boosts"])
            client.post("/api/sensor", json=reading("bar_east_2", before["t"], 4.5))
            after = wait_for(ws, lambda st: zone_tier(st, "bar_east_2") == "warning")
    assert not any(b["to_zone"] == "bar_east_2" for b in after["boosts"])


def test_sources_have_separate_engines_and_the_worst_tier_wins():
    with TestClient(create_app()) as client:
        hub = client.app.state.hub
        client.post("/api/sensor", json=reading("stage_main", 10, 4.5, source="cv"))
        client.post("/api/sensor", json=reading("stage_main", 10, 1.0, source="sim"))
        assert hub.tiers["stage_main"] == "warning"  # the calm sim reading does not hide the camera
        assert set(hub.engines) == {"cv", "sim"}
        client.post("/api/sensor", json=reading("exit_e1", 12, 5.5, source="sim"))
        assert [a["id"] for a in hub.alerts] == ["al_0001", "al_0002"]  # unique across engines


# --- criterion 6 rehearsal with the real server (uvicorn) and vision's fake_sensor ---------

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def live_server():
    app, port = create_app(), free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    yield app, f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def test_fake_sensor_spike_reaches_the_real_server(live_server, tmp_path):
    app, base = live_server
    out = tmp_path / "readings.jsonl"
    result = fake_sensor.main([
        "--zones", "stage_main,bar_main_1", "--spike", "stage_main@4", "--spike-ramp", "4",
        "--every", "0.5", "--duration", "12", "--quiet",
        "--url", f"{base}/api/sensor", "--state-url", f"{base}/api/state", "--out", str(out),
    ])
    assert result["written"] == 0 and result["posted"] == 2 * 24   # every reading reached the server
    assert not out.exists()
    time.sleep(0.6)  # one tick, so the State carries the new tiers
    s = requests.get(f"{base}/api/state", timeout=2).json()
    assert zone_tier(s, "stage_main") in {"warning", "critical"}
    assert zone_tier(s, "bar_main_1") == "normal"
    warnings = [a for a in s["alerts"] if a["zone_id"] == "stage_main" and a["tier"] == "warning"]
    assert warnings and set(warnings[0]) == ALERT_KEYS
    assert warnings[0]["ts"] > 0  # ts came from State.t, not from the sensor's own clock
