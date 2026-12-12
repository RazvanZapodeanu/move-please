"""POST /api/ack/{alert_id}: ops confirm an alert (contract #6, needs_ack)."""
from fastapi.testclient import TestClient

from server.main import create_app

READING = {"zone_id": "food_court_a", "source": "cv", "count": 2200, "density": 4.4,
           "speed_var": 0.001, "pressure": 0.0044, "confidence": 0.8}


def raise_alert(client, density=4.4, zone_id="food_court_a"):
    """One sensor reading over the threshold -> one Alert; returns it."""
    t = client.app.state.hub.evening.t
    client.post("/api/sensor", json=dict(READING, zone_id=zone_id, density=density, ts=t))
    return client.app.state.hub.alerts[-1]


def alert_in_next_state(ws, alert_id):
    ws.receive_json()  # the State that may have been built before our request
    s = ws.receive_json()
    return next(a for a in s["alerts"] if a["id"] == alert_id), s


def test_ack_clears_needs_ack_on_the_dashboard():
    with TestClient(create_app()) as client:
        alert = raise_alert(client)
        assert alert["tier"] == "warning" and alert["needs_ack"] is True
        r = client.post(f"/api/ack/{alert['id']}")
        assert r.status_code == 200 and r.json() == {"ok": True, "alert_id": alert["id"], "already": False}
        with client.websocket_connect("/ws/dashboard") as ws:
            shown, _ = alert_in_next_state(ws, alert["id"])
    assert shown["needs_ack"] is False
    assert shown["tier"] == "warning" and shown["reason"] == alert["reason"]  # nothing else changes


def test_ack_twice_is_not_an_error():
    with TestClient(create_app()) as client:
        alert = raise_alert(client)
        client.post(f"/api/ack/{alert['id']}")
        assert client.post(f"/api/ack/{alert['id']}").json()["already"] is True


def test_advisory_needs_no_ack_but_acking_it_is_harmless():
    with TestClient(create_app()) as client:
        alert = raise_alert(client, density=3.2)
        assert alert["tier"] == "advisory" and alert["needs_ack"] is False
        assert client.post(f"/api/ack/{alert['id']}").json()["already"] is True


def test_unknown_alert_is_404():
    with TestClient(create_app()) as client:
        assert client.post("/api/ack/al_9999").status_code == 404


def test_ack_does_not_open_the_circuit_breaker():
    """Rule 1: the click confirms the alert; the zone stays blocked while the sensors say so."""
    with TestClient(create_app()) as client:
        alert = raise_alert(client)
        client.post(f"/api/ack/{alert['id']}")
        hub = client.app.state.hub
        assert hub.tiers["food_court_a"] == "warning"
        assert client.post("/api/control", json={"action": "test_boost"}).json() == \
            {"ok": False, "reason": "target_blocked"}
        with client.websocket_connect("/ws/dashboard") as ws:
            _, s = alert_in_next_state(ws, alert["id"])
    assert not any(b["to_zone"] == "food_court_a" for b in s["boosts"])


def test_ack_only_from_the_laptop():
    with TestClient(create_app()) as client:
        alert = raise_alert(client)
        assert client.post(f"/api/ack/{alert['id']}", headers={"cf-ray": "8f1c2d3e4f5a6b7c-OTP"}).status_code == 403
        assert client.app.state.hub.alerts[-1]["needs_ack"] is True


def test_alerts_of_an_old_evening_are_gone_after_reset():
    with TestClient(create_app()) as client:
        alert = raise_alert(client)
        client.post("/api/control", json={"action": "reset"})
        assert client.post(f"/api/ack/{alert['id']}").status_code == 404
