"""Phone flow: POST /api/join, WS /ws/attendee/{id}, POST /api/event (+ FraudDetector).

Unit tests drive Phones with hand-made States (fast, deterministic) for hard rules 1-5;
the endpoint tests at the end run the real app, ticks included (criterion 4 rehearsal).
"""
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from server.main import create_app
from server.mock_state import ZONES
from server.phones import Phones

PUBLIC_KEYS = {"id", "type", "to_zone", "to_zone_name", "reward", "expires_t", "expires_clock", "text"}
DANGER = ["pericol", "aglomer", "alert", "risc", "evacu", "urgen", "critical", "warning", "densit", "%"]
METRICS = {"peak_density": 0, "minutes_over_4": 0, "avg_wait_bar_s": 0, "exit_rate_ppm": 0,
           "moved_total": 0, "reward_cost_lei": 0, "sponsor_visits": 0, "accept_rate": 0.12}


def boost(bid="b_0001", alcohol=False, targets=120, expires_t=900, max_claims=100, claimed=0):
    return {"id": bid, "type": "flash", "from_zones": ["bar_main_1"], "to_zone": "bar_east_2",
            "reward": {"label": "2 la 1 la limonada", "value_lei": 15, "sponsor_id": "sp_drinks",
                       "alcohol": alcohol},
            "starts_t": 0, "expires_t": expires_t, "targets": targets, "max_claims": max_claims,
            "claimed": claimed, "status": "active", "reason": "bar_main_1 la 92%, bar_east_2 la 38%"}


def state(t, boosts, people=1000):
    zones = [{"id": z["id"], "count": people if z["id"] == "bar_main_1" else 500} for z in ZONES]
    return {"t": t, "zones": zones, "boosts": boosts, "metrics": dict(METRICS)}


def phones(*attendees):
    """attendees: (id, age_band, opt_in, zone_id); all with the page open."""
    ph = Phones(ZONES)
    for aid, age, opt_in, zone in attendees:
        ph.join({"attendee_id": aid, "age_band": age, "opt_in": opt_in, "zone_id": zone}, 0)
        ph.sockets[aid] = object()
    return ph


def offered(messages):
    return [(aid, m["boost"]["id"]) for aid, m in messages if m["type"] == "boost"]


def ev(aid, kind, bid="b_0001", **extra):
    return dict({"attendee_id": aid, "type": kind, "boost_id": bid, "zone_id": None, "code": None}, **extra)


ADULT = ("a_1", "18+", True, "bar_main_1")


# ------------------------------------------------------------------ offers (rules 2-5)

def test_offer_is_neutral_and_has_no_ops_data():
    """Rule 5: reward, place and time only; no reason, loads or targets."""
    msgs = phones(ADULT).plan(state(0, [boost()]))
    assert offered(msgs) == [("a_1", "b_0001")]
    view = msgs[0][1]["boost"]
    assert set(view) == PUBLIC_KEYS
    assert view["text"] == "2 la 1 la limonada la Bar est. Valabil pana la 20:15."
    low = view["text"].lower()
    assert not [w for w in DANGER if w in low]


def test_no_offer_without_opt_in():
    assert offered(phones(("a_1", "18+", False, "bar_main_1")).plan(state(0, [boost()]))) == []


def test_offer_waits_for_the_page_to_be_open():
    ph = phones(ADULT)
    del ph.sockets["a_1"]
    assert offered(ph.plan(state(0, [boost()]))) == []
    ph.sockets["a_1"] = object()
    assert offered(ph.plan(state(30, [boost()]))) == [("a_1", "b_0001")]
    assert offered(ph.plan(state(60, [boost()]))) == []  # once per boost


def test_at_most_3_offers_30_minutes_apart():
    """Rule 3."""
    ph = phones(ADULT)
    got = []
    for t, bid in [(0, "b_1"), (600, "b_2"), (1800, "b_3"), (3600, "b_4"), (5400, "b_5")]:
        got += offered(ph.plan(state(t, [boost(bid, expires_t=t + 900)])))
    assert got == [("a_1", "b_1"), ("a_1", "b_3"), ("a_1", "b_4")]  # b_2 too soon, b_5 over 3


def test_alcohol_only_for_adults_and_nothing_targeted_under_16():
    """Rule 4."""
    people = [("a_adult", "18+", True, None), ("a_teen", "16-17", True, None), ("a_kid", "<16", True, None)]
    assert offered(phones(*people).plan(state(0, [boost(alcohol=True)]))) == [("a_adult", "b_0001")]
    assert offered(phones(*people).plan(state(0, [boost()]))) == [("a_adult", "b_0001"), ("a_teen", "b_0001")]


def test_age_band_cannot_be_loosened_but_opt_out_works():
    ph = phones(("a_1", "16-17", True, None))
    r = ph.join({"attendee_id": "a_1", "age_band": "18+", "opt_in": False, "zone_id": None}, 30)
    assert r["age_band"] == "16-17" and r["opt_in"] is False
    assert offered(ph.plan(state(60, [boost()]))) == []


def test_offers_stay_within_20_percent_of_the_zone():
    """Rule 2: 650 people -> 130 may be targeted; the boost already targets 120 -> 10 phones."""
    ph = phones(*[(f"a_{i}", "18+", True, "bar_main_1") for i in range(15)])
    msgs = ph.plan(state(0, [boost(targets=120)], people=650))
    assert len(offered(msgs)) == 10
    shown = ph.overlay(state(0, [boost(targets=120)], people=650))["boosts"][0]
    assert shown["targets"] == 130 <= 0.2 * 650


def test_only_phones_in_the_source_zone_or_without_a_zone():
    ph = phones(("a_here", "18+", True, "bar_main_1"), ("a_there", "18+", True, "stage_2"),
                ("a_qr", "18+", True, None))
    assert offered(ph.plan(state(0, [boost()]))) == [("a_here", "b_0001"), ("a_qr", "b_0001")]


# ------------------------------------------------------------------ events + anti-fraud

def test_accept_then_claim_after_walking():
    ph = phones(ADULT)
    ph.plan(state(0, [boost()]))
    assert ph.event(ev("a_1", "accept"), 0)["ok"]
    # bar_main_1 -> bar_east_2 is 180 s on foot; a claim before half of it is too fast
    r = ph.event(ev("a_1", "claim"), 60)
    assert r == {"ok": False, "reason": "not_verified", "flags": ["too_fast"]}


def test_claim_after_the_walk_counts_once():
    ph = phones(ADULT)
    ph.plan(state(0, [boost()]))
    ph.event(ev("a_1", "accept"), 0)
    assert ph.event(ev("a_1", "claim"), 150) == {"ok": True, "flags": []}
    again = ph.event(ev("a_1", "claim"), 160)
    assert again["ok"] is False and "duplicate" in again["flags"]
    s = ph.overlay(state(160, [boost()]))
    assert s["boosts"][0]["claimed"] == 1 and s["boosts"][0]["targets"] == 121
    assert s["metrics"]["moved_total"] == 1 and s["metrics"]["sponsor_visits"] == 1
    assert s["metrics"]["reward_cost_lei"] == 3


def test_the_phone_cannot_choose_its_own_time():
    """ts in the request is ignored: a cheater sending ts = 10^6 is still too fast."""
    ph = phones(ADULT)
    ph.plan(state(0, [boost()]))
    ph.event(ev("a_1", "accept", ts=0), 0)
    assert "too_fast" in ph.event(ev("a_1", "claim", ts=10**6), 30)["flags"]


@pytest.mark.parametrize("kind, setup, reason", [
    ("claim", [], "not_accepted"),
    ("accept", ["other"], "not_offered"),
    ("claim", ["accept", "full"], "full"),
])
def test_refused_events(kind, setup, reason):
    ph = phones(ADULT)
    claimed = 100 if "full" in setup else 0
    ph.plan(state(0, [boost(claimed=claimed)]))
    if "accept" in setup:
        ph.event(ev("a_1", "accept"), 0)
    bid = "b_other" if "other" in setup else "b_0001"
    assert ph.event(ev("a_1", kind, bid), 200)["reason"] == reason


def test_decline_and_checkin():
    ph = phones(ADULT)
    ph.plan(state(0, [boost()]))
    assert ph.event(ev("a_1", "decline"), 10)["ok"]
    assert ph.event(ev("a_1", "checkin", None, zone_id="stage_main"), 400)["ok"]
    assert ph.attendees["a_1"].zone_id == "stage_main"
    assert ph.event(ev("a_1", "leave", None), 500) == {"ok": False, "reason": "zone_required"}


def test_ended_boost_tells_the_phone_and_refuses_accepts():
    """Rule 1: the State drops a boost whose target zone is in warning; phones are told."""
    ph = phones(ADULT)
    ph.plan(state(0, [boost()]))
    msgs = ph.plan(state(30, []))
    assert msgs == [("a_1", {"type": "boost_end", "boost_id": "b_0001", "text": "Oferta s-a incheiat."})]
    assert ph.event(ev("a_1", "accept"), 30) == {"ok": False, "reason": "ended"}


# ------------------------------------------------------------------ endpoints (real app, real ticks)

def join(client, aid="a_1", **body):
    return client.post("/api/join", json=dict({"attendee_id": aid, "age_band": "18+", "opt_in": True,
                                              "zone_id": "bar_main_1"}, **body))


def next_message(ws, kind, max_messages=20):
    for _ in range(max_messages):
        m = ws.receive_json()
        if m["type"] == kind:
            return m
    raise AssertionError(f"no {kind} message")


def wait_sim(client, t):
    deadline = time.monotonic() + 10
    while client.app.state.hub.evening.t < t:
        assert time.monotonic() < deadline
        time.sleep(0.05)


@pytest.mark.parametrize("body", [
    {"age_band": "21+"}, {"zone_id": "nowhere"}, {"attendee_id": "a 1"}, {"name": "Ion"},
])
def test_join_rejects_bad_requests(body):
    with TestClient(create_app()) as client:
        assert join(client, **body).status_code == 422


def test_join_without_opt_in_is_a_no():
    with TestClient(create_app()) as client:
        r = client.post("/api/join", json={"attendee_id": "a_1", "age_band": "18+"})
        assert r.status_code == 200 and r.json()["opt_in"] is False


def test_unknown_attendee_cannot_send_events_or_open_the_socket():
    with TestClient(create_app()) as client:
        r = client.post("/api/event", json={"attendee_id": "a_x", "type": "accept", "boost_id": "b_0001"})
        assert r.status_code == 404
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws/attendee/a_x") as ws:
                ws.receive_json()


def test_phone_gets_the_boost_accepts_claims_and_ops_sees_it():
    """Criterion 4 rehearsal: join from the QR, boost in <= 5 s, accept, /ops updates."""
    with TestClient(create_app()) as client:
        hub = client.app.state.hub
        assert join(client).json()["ok"]
        with client.websocket_connect("/ws/attendee/a_1") as phone, \
                client.websocket_connect("/ws/dashboard") as ops:
            assert phone.receive_json()["type"] == "hello"
            start = time.monotonic()
            offer = next_message(phone, "boost")["boost"]
            assert time.monotonic() - start <= 5.0
            assert set(offer) == PUBLIC_KEYS

            accept_t = hub.evening.t
            r = client.post("/api/event", json={"attendee_id": "a_1", "type": "accept", "boost_id": offer["id"]})
            assert r.json() == {"ok": True, "flags": []}
            wait_sim(client, accept_t + 120)  # 180 s walk: anything under 90 s would be too fast
            r = client.post("/api/event", json={"attendee_id": "a_1", "type": "claim", "boost_id": offer["id"]})
            assert r.json() == {"ok": True, "flags": []}

            claim_t = hub.evening.t
            while True:  # the next State built after the claim
                s = ops.receive_json()
                if s["t"] > claim_t:
                    break
    [shown] = [b for b in s["boosts"] if b["id"] == offer["id"]]
    assert shown["targets"] == 120 + 1          # the phone counts as one more person offered
    assert hub.phones.claims[offer["id"]] == 1
    assert s["metrics"]["sponsor_visits"] >= 1


def test_warning_on_the_target_zone_ends_the_offer_on_the_phone():
    """Rule 1 end to end: sensor -> warning on bar_east_2 -> boost_end on the phone."""
    with TestClient(create_app()) as client:
        join(client)
        with client.websocket_connect("/ws/attendee/a_1") as phone:
            phone.receive_json()
            offer = next_message(phone, "boost")["boost"]
            t = client.app.state.hub.evening.t
            client.post("/api/sensor", json={"zone_id": "bar_east_2", "ts": t, "source": "cv", "count": 2250,
                                             "density": 4.5, "speed_var": 0.001, "pressure": 0.0045,
                                             "confidence": 0.8})
            end = next_message(phone, "boost_end")
            assert end["boost_id"] == offer["id"]
        r = client.post("/api/event", json={"attendee_id": "a_1", "type": "accept", "boost_id": offer["id"]})
        assert r.json() == {"ok": False, "reason": "ended"}


def test_reloaded_page_gets_its_open_offer_back():
    with TestClient(create_app()) as client:
        join(client)
        with client.websocket_connect("/ws/attendee/a_1") as phone:
            phone.receive_json()
            offer = next_message(phone, "boost")["boost"]
        client.post("/api/event", json={"attendee_id": "a_1", "type": "accept", "boost_id": offer["id"]})
        assert join(client).status_code == 200  # the reload joins again with the same id
        with client.websocket_connect("/ws/attendee/a_1") as phone:
            hello = phone.receive_json()
    assert hello["type"] == "hello"
    assert [(o["id"], o["accepted"]) for o in hello["offers"]] == [(offer["id"], True)]
