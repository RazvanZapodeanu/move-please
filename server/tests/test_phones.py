"""Phone flow: POST /api/join, WS /ws/attendee/{id}, POST /api/event (+ FraudDetector),
and POST /api/control (reset, test boost).

Unit tests drive Phones with hand-made States (fast, deterministic) for hard rules 1-5;
the endpoint tests at the end run the real app, ticks included (criterion 4 rehearsal).
"""
import asyncio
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
           "moved_total": 0, "reward_cost_lei": 0, "sponsor_visits": 0, "accept_rate": 0.12,
           "peak_density_without": None}
SENSOR_WARNING = {"zone_id": "food_court_a", "source": "cv", "count": 2250, "density": 4.5,
                  "speed_var": 0.001, "pressure": 0.0045, "confidence": 0.8}


def boost(bid="b_0001", alcohol=False, targets=120, expires_t=900, max_claims=100, claimed=0):
    return {"id": bid, "type": "flash", "from_zones": ["bar_east"], "to_zone": "food_court_a",
            "reward": {"label": "2 la 1 la limonada", "value_lei": 15, "sponsor_id": "sp_drinks",
                       "alcohol": alcohol},
            "starts_t": 0, "expires_t": expires_t, "targets": targets, "max_claims": max_claims,
            "accepted": 0, "claimed": claimed, "status": "active",
            "reason": "bar_east la 92%, food_court_a la 38%"}


def state(t, boosts, people=1000):
    zones = [{"id": z["id"], "count": people if z["id"] == "bar_east" else 500} for z in ZONES]
    return {"t": t, "zones": zones, "boosts": boosts, "metrics": dict(METRICS)}


def phones(*attendees):
    """attendees: (id, age_band, opt_in, zone_id); all with the page open."""
    ph = Phones(ZONES)
    for aid, age, opt_in, zone in attendees:
        ph.join({"attendee_id": aid, "age_band": age, "opt_in": opt_in, "zone_id": zone}, 0)
        ph.sockets[aid] = object()
    return ph


def plan(ph, t, boosts, people=1000):
    """One tick with these boosts registered for phones (as the test boost or the balancer would)."""
    for b in boosts:
        ph.add_phone_boost(b)
    return ph.plan(state(t, boosts, people))


def offered(messages):
    return [(aid, m["boost"]["id"]) for aid, m in messages if m["type"] == "boost"]


def ev(aid, kind, bid="b_0001", **extra):
    return dict({"attendee_id": aid, "type": kind, "boost_id": bid, "zone_id": None, "code": None}, **extra)


ADULT = ("a_1", "18+", True, "bar_east")


# ------------------------------------------------------------------ offers (rules 2-5)

def test_offer_is_neutral_and_has_no_ops_data():
    """Rule 5: reward, place and time only; no reason, loads or targets."""
    msgs = plan(phones(ADULT), 0, [boost()])
    assert offered(msgs) == [("a_1", "b_0001")]
    view = msgs[0][1]["boost"]
    assert set(view) == PUBLIC_KEYS
    assert view["text"] == "2 la 1 la limonada la Food Court A. Valabil pana la 18:15."
    low = view["text"].lower()
    assert not [w for w in DANGER if w in low]


def test_the_mock_evenings_own_boosts_never_reach_phones():
    """At speed 60 they would use up rule 3's 3 offers in the first real minute of the demo."""
    ph = phones(ADULT)
    assert offered(ph.plan(state(0, [boost()]))) == []  # in the State, but not registered for phones


def test_no_offer_without_opt_in():
    assert offered(plan(phones(("a_1", "18+", False, "bar_east")), 0, [boost()])) == []


def test_offer_waits_for_the_page_to_be_open():
    ph = phones(ADULT)
    del ph.sockets["a_1"]
    assert offered(plan(ph, 0, [boost()])) == []
    ph.sockets["a_1"] = object()
    assert offered(plan(ph, 30, [boost()])) == [("a_1", "b_0001")]
    assert offered(plan(ph, 60, [boost()])) == []  # once per boost


def test_at_most_3_offers_30_minutes_apart():
    """Rule 3."""
    ph = phones(ADULT)
    got = []
    for t, bid in [(0, "b_1"), (600, "b_2"), (1800, "b_3"), (3600, "b_4"), (5400, "b_5")]:
        got += offered(plan(ph, t, [boost(bid, expires_t=t + 900)]))
    assert got == [("a_1", "b_1"), ("a_1", "b_3"), ("a_1", "b_4")]  # b_2 too soon, b_5 over 3


def test_demo_loop_keeps_rule_3_unlike_reset():
    """The server's demo loop starts the evening again (t back to 0), but the phones belong to the
    same people on the same real evening: rule 3 keeps counting, as if time had gone on."""
    ph = phones(ADULT)
    assert offered(plan(ph, 0, [boost("b_1", expires_t=900)])) == [("a_1", "b_1")]
    assert offered(plan(ph, 1800, [boost("b_2", expires_t=2700)])) == [("a_1", "b_2")]
    ph.new_loop(2000)                                        # open b_2 ends on the phone
    assert ("a_1", {"type": "boost_end", "boost_id": "b_2", "text": "Oferta s-a incheiat."}) in ph.pending
    assert offered(plan(ph, 0, [boost("b_3", expires_t=900)])) == []          # 200 s after b_2: too soon
    assert offered(plan(ph, 1800, [boost("b_4", expires_t=2700)])) == [("a_1", "b_4")]
    assert offered(plan(ph, 3600, [boost("b_5", expires_t=4500)])) == []      # 3 this evening
    ph.reset()                                               # the operator's reset: a new evening
    assert offered(plan(ph, 0, [boost("b_6", expires_t=900)])) == [("a_1", "b_6")]


def test_alcohol_only_for_adults_and_nothing_targeted_under_16():
    """Rule 4."""
    people = [("a_adult", "18+", True, None), ("a_teen", "16-17", True, None), ("a_kid", "<16", True, None)]
    assert offered(plan(phones(*people), 0, [boost(alcohol=True)])) == [("a_adult", "b_0001")]
    assert offered(plan(phones(*people), 0, [boost()])) == [("a_adult", "b_0001"), ("a_teen", "b_0001")]


def test_age_band_cannot_be_loosened_but_opt_out_works():
    ph = phones(("a_1", "16-17", True, None))
    r = ph.join({"attendee_id": "a_1", "age_band": "18+", "opt_in": False, "zone_id": None}, 30)
    assert r["age_band"] == "16-17" and r["opt_in"] is False
    assert offered(plan(ph, 60, [boost()])) == []


def test_offers_stay_within_20_percent_of_the_zone():
    """Rule 2: 650 people -> 130 may be targeted; the boost already targets 120 -> 10 phones."""
    ph = phones(*[(f"a_{i}", "18+", True, "bar_east") for i in range(15)])
    msgs = plan(ph, 0, [boost(targets=120)], people=650)
    assert len(offered(msgs)) == 10
    shown = ph.overlay(state(0, [boost(targets=120)], people=650))["boosts"][0]
    assert shown["targets"] == 130 <= 0.2 * 650


def test_only_phones_in_the_source_zone_or_without_a_zone():
    ph = phones(("a_here", "18+", True, "bar_east"), ("a_there", "18+", True, "stage_east"),
                ("a_qr", "18+", True, None))
    assert offered(plan(ph, 0, [boost()])) == [("a_here", "b_0001"), ("a_qr", "b_0001")]


# ------------------------------------------------------------------ test boost + reset

def test_test_boost_is_refused_towards_a_zone_in_warning():
    """Rule 1."""
    ph = phones(ADULT)
    b, reason = ph.create_test_boost(100, {"food_court_a": "warning"})
    assert b is None and reason == "target_blocked"
    b, reason = ph.create_test_boost(100, {"food_court_a": "advisory"})
    assert reason is None and b["id"] == "b_test_01" and b["expires_t"] == 100 + 900
    assert b["targets"] == 0 and b["reward"]["alcohol"] is False


def test_test_boost_is_in_the_state_only_while_active_and_unblocked():
    ph = phones(("a_1", "18+", True, "stage_main"))
    b, _ = ph.create_test_boost(100, {})
    assert [x["id"] for x in ph.state_boosts(100, {})] == [b["id"]]
    assert ph.state_boosts(100, {"food_court_a": "critical"}) == []  # rule 1
    assert ph.state_boosts(1000, {}) == []                         # expired
    assert ph.waiting_phones(b, 100) == 1


def test_test_boost_reaches_every_open_phone_not_already_at_the_target():
    ph = phones(("a_main", "18+", True, "stage_main"), ("a_east", "18+", True, "stage_east"),
                ("a_garden", "16-17", True, "chill_garden"), ("a_qr", "18+", True, None),
                ("a_there", "18+", True, "food_court_a"), ("a_no", "18+", False, "stage_main"),
                ("a_kid", "<16", True, "stage_main"))
    b, _ = ph.create_test_boost(0, {})
    assert "food_court_a" not in b["from_zones"]
    assert ph.waiting_phones(b, 0) == 4
    got = offered(ph.plan(state(0, [b])))
    assert sorted(aid for aid, _ in got) == ["a_east", "a_garden", "a_main", "a_qr"]  # rules 3 and 4 hold


def test_test_boost_keeps_rule_3_30_minutes_and_3_offers():
    ph = phones(("a_1", "18+", True, "stage_east"))
    assert offered(plan(ph, 0, [boost("b_sim", expires_t=900)])) == []  # bar_east boost: not from stage_east
    got = []
    for t in (0, 600, 1800, 3600, 5400):
        b, _ = ph.create_test_boost(t, {})
        got += offered(ph.plan(state(t, [b])))
    assert [bid for _, bid in got] == ["b_test_01", "b_test_03", "b_test_04"]  # 600: too soon; 5400: 4th


def test_test_boost_never_walks_anyone_through_a_zone_in_warning():
    """Rule 1, "through": stage_east -> food_court_a walks through bar_east (150 + 180 s)."""
    ph = phones(("a_east", "18+", True, "stage_east"), ("a_main", "18+", True, "stage_main"))
    assert ph.routes[("stage_east", "food_court_a")] == ["bar_east", "food_court_a"]
    b, _ = ph.create_test_boost(0, {})
    st = state(0, [b])
    for z in st["zones"]:
        z["tier"] = "warning" if z["id"] == "bar_east" else "normal"
    assert ph.waiting_phones(b, 0, {"bar_east": "warning"}) == 1
    assert offered(ph.plan(st)) == [("a_main", b["id"])]                 # stage_main is next door


def test_reset_forgets_where_phones_were():
    ph = phones(("a_1", "18+", True, "food_court_a"))
    b, _ = ph.create_test_boost(0, {})
    assert offered(ph.plan(state(0, [b]))) == []                         # already at the target
    ph.reset()
    assert ph.attendees["a_1"].zone_id is None
    b, _ = ph.create_test_boost(0, {})
    assert offered(ph.plan(state(0, [b]))) == [("a_1", b["id"])]


def test_reset_ends_open_offers_and_clears_the_limits():
    ph = phones(ADULT)
    for t, bid in [(0, "b_1"), (1800, "b_2"), (3600, "b_3")]:
        plan(ph, t, [boost(bid, expires_t=t + 900)])
    assert offered(plan(ph, 5400, [boost("b_4", expires_t=6300)])) == []  # rule 3: 3 already
    plan(ph, 3700, [boost("b_3", expires_t=4500)])  # b_3 still open on the phone
    ph.reset()
    msgs = plan(ph, 0, [boost("b_new")])
    assert ("a_1", {"type": "boost_end", "boost_id": "b_3", "text": "Oferta s-a incheiat."}) in msgs
    assert offered(msgs) == [("a_1", "b_new")]  # a new evening: limits start again
    assert ph.attendees["a_1"].opt_in  # still joined, no new scan


def test_reset_starts_a_new_anti_fraud_history():
    """With t back at 0, an old claim at t = 3600 would make the next move look impossible."""
    def evening_with_a_claim():
        ph = phones(ADULT)
        plan(ph, 3000, [boost("b_1", expires_t=4000)])
        ph.event(ev("a_1", "accept", "b_1"), 3000)
        assert ph.event(ev("a_1", "claim", "b_1"), 3600)["ok"]  # now at food_court_a
        return ph

    kept = evening_with_a_claim()  # t goes back to 0 but the history stays
    assert kept.event(ev("a_1", "checkin", None, zone_id="bar_east"), 0)["flags"] == ["impossible_travel"]

    ph = evening_with_a_claim()
    ph.reset()
    assert ph.event(ev("a_1", "checkin", None, zone_id="bar_east"), 0) == {"ok": True, "flags": []}
    plan(ph, 0, [boost("b_2")])
    ph.event(ev("a_1", "accept", "b_2"), 0)
    assert ph.event(ev("a_1", "claim", "b_2"), 150) == {"ok": True, "flags": []}


# ------------------------------------------------------------------ events + anti-fraud

def test_accept_then_claim_too_soon_is_refused():
    ph = phones(ADULT)
    plan(ph, 0, [boost()])
    assert ph.event(ev("a_1", "accept"), 0)["ok"]
    # bar_east -> food_court_a is 180 s on foot; a claim before half of it is too fast
    r = ph.event(ev("a_1", "claim"), 60)
    # the rule refuses it; the Isolation Forest, active from the first claim, finds it unusual too
    assert r == {"ok": False, "reason": "not_verified", "flags": ["too_fast", "unusual_pattern"]}


def test_claim_after_the_walk_counts_once_and_ops_sees_it():
    ph = phones(ADULT)
    plan(ph, 0, [boost()])
    ph.event(ev("a_1", "accept"), 0)
    s = ph.overlay(state(10, [boost()]))
    assert s["boosts"][0]["accepted"] == 1 and s["boosts"][0]["claimed"] == 0
    assert ph.event(ev("a_1", "claim"), 150) == {"ok": True, "flags": []}
    again = ph.event(ev("a_1", "claim"), 160)
    assert again["ok"] is False and "duplicate" in again["flags"]
    s = ph.overlay(state(160, [boost()]))
    assert s["boosts"][0]["claimed"] == 1 and s["boosts"][0]["targets"] == 121
    assert s["metrics"]["moved_total"] == 1 and s["metrics"]["sponsor_visits"] == 1
    assert s["metrics"]["reward_cost_lei"] == 15  # the boost's reward.value_lei, not a flat rate


# ------------------------------------------------------------------ anti-fraud model (Isolation Forest)

def test_anti_fraud_model_is_ready_from_the_first_claim_of_every_evening():
    ph = phones(ADULT)
    assert ph.fraud.model_ready and ph.fraud.real_claims == 0
    ph.reset()
    assert ph.fraud.model_ready
    ph.new_loop(5830)
    assert ph.fraud.model_ready


def test_model_marks_a_claim_just_above_the_too_fast_limit_and_it_is_still_paid():
    ph = phones(ADULT)
    plan(ph, 0, [boost()])
    ph.event(ev("a_1", "accept"), 0)
    # bar_east -> food_court_a is 180 s: 110 s is 0.61x the walk, above too_fast (0.5x), so no
    # rule refuses it, but no honest claim the model learned from is that quick
    assert ph.event(ev("a_1", "claim"), 110) == {"ok": True, "flags": ["unusual_pattern"]}
    s = ph.overlay(state(110, [boost()]))
    assert s["boosts"][0]["claimed"] == 1 and s["metrics"]["sponsor_visits"] == 1


def test_model_leaves_honest_claims_alone():
    ph = phones(ADULT, ("a_2", "18+", True, None))
    plan(ph, 0, [boost()])
    for aid in ("a_1", "a_2"):
        ph.event(ev(aid, "accept"), 0)
    assert ph.event(ev("a_1", "claim"), 230) == {"ok": True, "flags": []}   # 1.3x the walk
    # a phone that never said where it was: no walk to compare with
    assert ph.event(ev("a_2", "claim"), 120) == {"ok": True, "flags": []}


def test_hub_refits_the_model_in_a_thread_every_10_claims():
    from server.main import Hub
    from server.phones import REFIT_EVERY
    from vision.fraud import SYNTH_CLAIMS

    async def go():
        hub = Hub("mock", balancer=False, loop=False)
        first = hub.phones.fraud._model
        for i in range(REFIT_EVERY - 1):
            hub.phones.fraud.check({"attendee_id": f"x{i}", "type": "claim", "ts": 60 * i, "zone_id": "bar_east"})
        assert not hub.phones.refit_due
        hub.phones.fraud.check({"attendee_id": "x9", "type": "claim", "ts": 600, "zone_id": "bar_east"})
        assert hub.phones.refit_due
        hub.refit_fraud()
        assert not hub.phones.refit_due      # taken: the next one is due 10 claims later
        await hub.refit_task
        assert hub.phones.fraud._model is not first
        assert len(hub.phones.fraud.training_rows()) == SYNTH_CLAIMS + REFIT_EVERY

    asyncio.run(go())


def test_a_refit_that_ends_after_a_reset_is_dropped():
    from server.main import Hub

    async def go():
        hub = Hub("mock", balancer=False, loop=False)
        for i in range(10):
            hub.phones.fraud.check({"attendee_id": f"x{i}", "type": "claim", "ts": 60 * i, "zone_id": "bar_east"})
        hub.refit_fraud()
        hub.reset()
        fresh = hub.phones.fraud._model
        await hub.refit_task
        assert hub.phones.fraud._model is fresh and hub.phones.fraud.real_claims == 0

    asyncio.run(go())


def test_without_scikit_learn_the_rules_still_decide(monkeypatch):
    import server.phones

    def missing():
        raise ImportError("no sklearn")

    monkeypatch.setattr(server.phones, "synthetic_model", missing)
    assert server.phones.fraud_prior.__wrapped__() == (None, None)
    monkeypatch.setattr(server.phones, "fraud_prior", lambda: (None, None))
    ph = phones(ADULT)
    assert not ph.fraud.model_ready and not ph.refit_due
    plan(ph, 0, [boost()])
    ph.event(ev("a_1", "accept"), 0)
    assert ph.event(ev("a_1", "claim"), 60)["flags"] == ["too_fast"]


def test_accepting_twice_counts_once():
    ph = phones(ADULT)
    plan(ph, 0, [boost()])
    ph.event(ev("a_1", "accept"), 0)
    ph.event(ev("a_1", "accept"), 30)
    assert ph.overlay(state(30, [boost()]))["boosts"][0]["accepted"] == 1


def test_the_phone_cannot_choose_its_own_time():
    """ts in the request is ignored: a cheater sending ts = 10^6 is still too fast."""
    ph = phones(ADULT)
    plan(ph, 0, [boost()])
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
    plan(ph, 0, [boost(claimed=claimed)])
    if "accept" in setup:
        ph.event(ev("a_1", "accept"), 0)
    bid = "b_other" if "other" in setup else "b_0001"
    assert ph.event(ev("a_1", kind, bid), 200)["reason"] == reason


def test_decline_and_checkin():
    ph = phones(ADULT)
    plan(ph, 0, [boost()])
    assert ph.event(ev("a_1", "decline"), 10)["ok"]
    assert ph.event(ev("a_1", "checkin", None, zone_id="stage_main"), 400)["ok"]
    assert ph.attendees["a_1"].zone_id == "stage_main"
    assert ph.event(ev("a_1", "leave", None), 500) == {"ok": False, "reason": "zone_required"}


def test_ended_boost_tells_the_phone_and_refuses_accepts():
    """Rule 1: a boost whose target zone is in warning leaves the State; phones are told."""
    ph = phones(ADULT)
    plan(ph, 0, [boost()])
    msgs = ph.plan(state(30, []))
    assert msgs == [("a_1", {"type": "boost_end", "boost_id": "b_0001", "text": "Oferta s-a incheiat."})]
    assert ph.event(ev("a_1", "accept"), 30) == {"ok": False, "reason": "ended"}


# ------------------------------------------------------------------ endpoints (real app, real ticks)

def join(client, aid="a_1", **body):
    # stage_main: the test boost's source zone, so the phone may get it
    return client.post("/api/join", json=dict({"attendee_id": aid, "age_band": "18+", "opt_in": True,
                                              "zone_id": "stage_main"}, **body))


def control(client, action, **headers):
    return client.post("/api/control", json={"action": action}, headers=headers)


def post_event(client, kind, bid, aid="a_1"):
    return client.post("/api/event", json={"attendee_id": aid, "type": kind, "boost_id": bid}).json()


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


def state_after(ops, t):
    """The first State on the dashboard socket built after simulated time t."""
    while True:
        s = ops.receive_json()
        if s["t"] > t:
            return s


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


def test_ops_endpoints_refuse_requests_through_the_tunnel():
    with TestClient(create_app()) as client:
        for headers in ({"cf-ray": "8f1c2d3e4f5a6b7c-OTP"}, {"cf-connecting-ip": "203.0.113.7"}):
            assert control(client, "reset", **headers).status_code == 403
            r = client.post("/api/sensor", json=dict(SENSOR_WARNING, ts=0), headers=headers)
            assert r.status_code == 403
        assert control(client, "reset").status_code == 200   # from the laptop itself
        assert control(client, "explode").status_code == 422


def test_scenario_buttons_only_on_the_laptop():
    """/ops shows Reset and the test offer only when GET /api/control says local: never through
    the tunnel (local false there, and the actions themselves get 403)."""
    with TestClient(create_app(source="mock")) as client:
        assert client.get("/api/control").json() == {"local": True, "actions": ["reset", "test_boost"]}
        for headers in ({"cf-ray": "8f1c2d3e4f5a6b7c-OTP"}, {"cf-connecting-ip": "203.0.113.7"}):
            assert client.get("/api/control", headers=headers).json() == {"local": False, "actions": []}
            assert control(client, "test_boost", **headers).status_code == 403
        assert control(client, "test_boost").json()["ok"]


def test_criterion_4_test_boost_reaches_the_phone_and_ops_sees_accept_and_claim():
    """Join from the QR, trigger, boost on the phone in <= 5 s, accept and claim show on /ops."""
    with TestClient(create_app()) as client:
        hub = client.app.state.hub
        assert join(client, zone_id=None).json()["ok"]  # the QR on the projector names no zone
        with client.websocket_connect("/ws/attendee/a_1") as phone, \
                client.websocket_connect("/ws/dashboard") as ops:
            assert phone.receive_json()["type"] == "hello"
            start = time.monotonic()
            r = control(client, "test_boost").json()
            assert r == {"ok": True, "boost_id": "b_test_01", "waiting_phones": 1}
            offer = next_message(phone, "boost")["boost"]
            assert time.monotonic() - start <= 5.0 and offer["id"] == "b_test_01"

            accept_t = hub.evening.t
            assert post_event(client, "accept", offer["id"]) == {"ok": True, "flags": []}
            [b] = [b for b in state_after(ops, accept_t)["boosts"] if b["id"] == offer["id"]]
            assert (b["targets"], b["accepted"], b["claimed"]) == (1, 1, 0)

            wait_sim(client, accept_t + 120)  # the walk is 180 s: under 90 s would be too fast
            assert post_event(client, "claim", offer["id"]) == {"ok": True, "flags": []}
            claim_t = hub.evening.t
            s = state_after(ops, claim_t)
    [b] = [b for b in s["boosts"] if b["id"] == offer["id"]]
    assert (b["targets"], b["accepted"], b["claimed"]) == (1, 1, 1)


def test_second_test_boost_waits_for_rule_3():
    with TestClient(create_app()) as client:
        join(client)
        with client.websocket_connect("/ws/attendee/a_1") as phone:
            phone.receive_json()
            control(client, "test_boost")
            next_message(phone, "boost")
            r = control(client, "test_boost").json()  # seconds later: < 30 simulated minutes
    assert r["ok"] and r["waiting_phones"] == 0


def test_warning_on_the_target_zone_ends_the_test_boost_on_the_phone():
    """Rule 1 end to end: sensor -> warning on food_court_a -> boost_end; new test boosts refused."""
    with TestClient(create_app()) as client:
        join(client)
        with client.websocket_connect("/ws/attendee/a_1") as phone:
            phone.receive_json()
            control(client, "test_boost")
            offer = next_message(phone, "boost")["boost"]
            client.post("/api/sensor", json=dict(SENSOR_WARNING, ts=client.app.state.hub.evening.t))
            assert next_message(phone, "boost_end")["boost_id"] == offer["id"]
        assert post_event(client, "accept", offer["id"]) == {"ok": False, "reason": "ended"}
        assert control(client, "test_boost").json() == {"ok": False, "reason": "target_blocked"}


def test_reset_restarts_the_evening_for_ops_and_phones():
    with TestClient(create_app()) as client:
        hub = client.app.state.hub
        join(client)
        with client.websocket_connect("/ws/attendee/a_1") as phone:
            phone.receive_json()
            control(client, "test_boost")
            first = next_message(phone, "boost")["boost"]
            client.post("/api/sensor", json=dict(SENSOR_WARNING, zone_id="stage_main", ts=hub.evening.t))
            wait_sim(client, 600)
            assert hub.alerts and hub.tiers
            r = control(client, "reset").json()
            assert r["ok"] and r["t"] == 0 and r["clock"] == "18:00"
            assert not hub.alerts and not hub.tiers
            assert next_message(phone, "boost_end")["boost_id"] == first["id"]
            r = control(client, "test_boost").json()
            assert r["waiting_phones"] == 1  # limits start again: no 30-minute wait
            assert next_message(phone, "boost")["boost"]["id"] == "b_test_02"


def test_reloaded_page_gets_its_open_offer_back():
    with TestClient(create_app()) as client:
        join(client)
        with client.websocket_connect("/ws/attendee/a_1") as phone:
            phone.receive_json()
            control(client, "test_boost")
            offer = next_message(phone, "boost")["boost"]
        post_event(client, "accept", offer["id"])
        assert join(client).status_code == 200  # the reload joins again with the same id
        with client.websocket_connect("/ws/attendee/a_1") as phone:
            hello = phone.receive_json()
    assert hello["type"] == "hello"
    assert [(o["id"], o["accepted"]) for o in hello["offers"]] == [(offer["id"], True)]


# ------------------------------------------------------------------ demo mode (MP_DEMO_AUTO)

def auto(ph, now, tiers=None):
    """One tick of the demo mode at `now` real seconds (sim t = 60 x now, speed 60); returns offers."""
    t = int(now * 60)
    ph.auto_offers(now, t, tiers or {})
    st = state(t, ph.state_boosts(t, tiers or {}))
    for z in st["zones"]:
        z["tier"] = (tiers or {}).get(z["id"], "normal")
    return offered(ph.plan(st))


def test_no_new_offer_for_a_boost_about_to_end():
    """It would use up one of rule 3's 3 offers for a card that disappears at once."""
    ph = phones(ADULT)
    assert offered(plan(ph, 400, [boost("b_1", expires_t=900)])) == []          # 500 s left < 600
    assert offered(plan(ph, 400, [boost("b_2", expires_t=1000)])) == [("a_1", "b_2")]


def test_demo_offers_come_after_15_s_then_every_60_s_and_stop_at_3():
    ph = phones(("a_1", "18+", True, None), ("a_2", "16-17", True, "stage_east"))
    assert auto(ph, 0) == [] and auto(ph, 14.5) == []
    first = auto(ph, 15)
    assert sorted(a for a, _ in first) == ["a_1", "a_2"] and first[0][1] != first[1][1]  # one offer each
    assert auto(ph, 40) == [] and auto(ph, 74.5) == []
    assert len(auto(ph, 75)) == 2 and len(auto(ph, 135)) == 2
    assert auto(ph, 195) == [] and auto(ph, 400) == []                     # rule 3: 3 already
    assert all(b["reward"]["alcohol"] is False for b in ph.phone_boosts.values())


def test_demo_offers_wait_30_s_after_any_other_offer():
    ph = phones(("a_1", "18+", True, None))
    auto(ph, 0)
    b, _ = ph.create_test_boost(int(5 * 60), {})                          # operator's test boost at 5 s
    assert offered(ph.plan(state(300, [b]))) == [("a_1", b["id"])]
    assert auto(ph, 15) == [] and auto(ph, 34.5) == []                     # rule 3: 30 s since 5 s
    assert len(auto(ph, 35)) == 1


def test_demo_offer_is_not_made_while_the_balancer_has_just_reached_the_phone():
    """The hub runs auto_offers after plan: an offer made this tick counts first (rule 3)."""
    ph = phones(("a_1", "18+", True, None))
    ph.auto_offers(0, 0, {})
    assert offered(plan(ph, 900, [boost("b_sim", expires_t=1800)])) == [("a_1", "b_sim")]  # at 15 s
    assert ph.auto_offers(15, 900, {}) == [] and ph.auto_offers(44.5, 2670, {}) == []
    made = ph.auto_offers(45, 2700, {})
    assert len(made) == 1 and made[0]["expires_t"] == 2700 + 45 * 60       # its full 45 s
    assert offered(ph.plan(state(2730, ph.state_boosts(2730, {})))) == [("a_1", made[0]["id"])]


def test_demo_offers_skip_who_may_not_get_them():
    ph = phones(("a_kid", "<16", True, None), ("a_no", "18+", False, None),
                ("a_there", "18+", True, "food_court_a"), ("a_east", "18+", True, "stage_east"))
    auto(ph, 0)
    assert auto(ph, 15) == [("a_east", "b_auto_001")]
    ph = phones(("a_east", "18+", True, "stage_east"), ("a_main", "18+", True, "stage_main"))
    auto(ph, 0)
    assert auto(ph, 15, {"bar_east": "warning"}) == [("a_main", "b_auto_001")]  # rule 1, on the way
    assert auto(ph, 80, {"food_court_a": "warning"}) == []                       # rule 1, the target
    assert ph.auto_offers(80, 4800, {"food_court_a": "critical"}) == []


def test_demo_offers_restart_after_reset_and_after_opting_in_again():
    ph = phones(("a_1", "18+", True, None))
    auto(ph, 0)
    assert len(auto(ph, 15)) == 1
    ph.reset()
    assert auto(ph, 16) == [] and len(auto(ph, 31)) == 1                   # 15 s after the reset
    ph.join({"attendee_id": "a_1", "age_band": "18+", "opt_in": False, "zone_id": None}, 0)
    assert auto(ph, 100) == []
    ph.join({"attendee_id": "a_1", "age_band": "18+", "opt_in": True, "zone_id": None}, 0)
    assert auto(ph, 101) == [] and len(auto(ph, 116)) == 1                 # yes again: 15 s again


def test_demo_offer_stays_out_of_the_state_details():
    ph = phones(("a_1", "18+", True, None))
    auto(ph, 0)
    auto(ph, 15)
    assert all("for_attendee" not in b for b in ph.state_boosts(900, {}))


def demo_phones(*attendees):
    """Phones as the hub sets them up in demo mode (MP_DEMO_AUTO on)."""
    ph = phones(*attendees)
    ph.demo_first = True
    return ph


def test_demo_mode_a_balancer_offer_never_holds_back_the_test_boost():
    """The balancer has boosts running when a juror opens /p; the operator's test boost a few
    seconds later still reaches the phone at once, as its first offer."""
    ph = demo_phones(("a_jury", "18+", True, None))
    sim = boost("b_sim", expires_t=4000)
    ph.add_phone_boost(sim, balancer=True)
    assert offered(ph.plan(state(300, [sim]))) == []                       # kept for the demo path
    test, _ = ph.create_test_boost(360, {})
    assert offered(ph.plan(state(360, [sim, test]))) == [("a_jury", test["id"])]
    # Without demo mode (a real festival) the balancer's offer comes first and the test boost
    # waits rule 3's 30 minutes: the case this priority is for.
    real = phones(("a_jury", "18+", True, None))
    real.add_phone_boost(sim, balancer=True)
    assert offered(real.plan(state(300, [sim]))) == [("a_jury", "b_sim")]
    test, _ = real.create_test_boost(360, {})
    assert offered(real.plan(state(360, [sim, test]))) == []


def test_demo_mode_the_first_offer_is_the_demo_offer_and_3_stay_the_limit():
    ph = demo_phones(("a_jury", "18+", True, None))
    ph.add_phone_boost(boost("b_sim", expires_t=30000), balancer=True)    # running all along
    offers = [o for now in (0, 5, 15, 40, 75, 135, 195, 300) for o in auto(ph, now)]
    assert offers == [("a_jury", "b_auto_001"), ("a_jury", "b_auto_002"), ("a_jury", "b_auto_003")]


def test_demo_mode_the_balancer_reaches_a_phone_at_the_food_court():
    """Where no demo offer can go (the phone is at the demo target, e.g. after claiming one),
    the balancer's offers do, within the same 3 (rule 3)."""
    ph = demo_phones(("a_1", "18+", True, "food_court_a"))
    out = dict(boost("b_fc", targets=0, expires_t=4000), from_zones=["food_court_a"], to_zone="chill_garden")
    ph.add_phone_boost(out, balancer=True)
    assert offered(ph.plan(state(0, [out]))) == [("a_1", "b_fc")]


def test_demo_mode_end_to_end(monkeypatch):
    import server.phones as phones_module
    monkeypatch.setattr(phones_module, "AUTO_FIRST_S", 0.5)
    with TestClient(create_app(source="mock", demo_auto=True)) as client:
        client.post("/api/join", json={"attendee_id": "a_e2e", "age_band": "18+", "opt_in": True, "zone_id": None})
        with client.websocket_connect("/ws/attendee/a_e2e") as ws:
            assert ws.receive_json()["type"] == "hello"
            msg = ws.receive_json()
            assert msg["type"] == "boost" and msg["boost"]["id"].startswith("b_auto_")
            assert "for_attendee" not in msg["boost"] and msg["boost"]["to_zone"] == "food_court_a"
