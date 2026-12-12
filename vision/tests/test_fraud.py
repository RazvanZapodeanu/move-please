"""Spec for vision/fraud.py, on a small fictional site:

    A --120 s-- B --180 s-- C        A --600 s-- D        (A -> C = 300 s, via B)
"""
import numpy as np
import pytest

from vision.fraud import FraudDetector, build_graph, shortest_walks

ZONES = [
    {"id": "A", "neighbors": [{"to": "B", "walk_s": 120, "width_m": 10},
                              {"to": "D", "walk_s": 600, "width_m": 5}]},
    {"id": "B", "neighbors": [{"to": "C", "walk_s": 180, "width_m": 10}]},
    {"id": "C", "neighbors": []},
    {"id": "D", "neighbors": []},
]
BOOST = {"id": "b1", "type": "flash", "from_zones": ["A"], "to_zone": "C", "targets": 20}


def ev(who, kind, ts, zone, boost_id="b1", **extra):
    return {"attendee_id": who, "type": kind, "boost_id": boost_id, "zone_id": zone,
            "ts": ts, "age_band": "18+", **extra}


@pytest.fixture
def det():
    d = FraudDetector(ZONES)
    d.add_boost(BOOST)
    return d


# ---------------------------------------------------------------- walking times

def test_walk_time_direct_two_hops_and_both_ways(det):
    assert det.walk_time("A", "A") == 0
    assert det.walk_time("A", "B") == 120
    assert det.walk_time("B", "A") == 120          # listed once, walkable both ways
    assert det.walk_time("A", "C") == 300          # A -> B -> C
    assert det.walk_time("C", "D") == 900


def test_walk_time_picks_shortest_path():
    zones = ZONES + [{"id": "A", "neighbors": [{"to": "C", "walk_s": 500, "width_m": 3}]}]
    assert shortest_walks(build_graph(zones), "A")["C"] == 300


def test_walk_time_unknown_zone_is_none(det):
    assert det.walk_time("A", "nowhere") is None


# ---------------------------------------------------------------- honest attendee

def test_honest_journey_has_no_flags(det):
    events = [
        ev("a_1", "join", 0, "A", boost_id=None),
        ev("a_1", "accept", 10, "A"),
        ev("a_1", "claim", 330, "C", code="K7Q2"),     # walked 300 s
        ev("a_1", "checkin", 340, "C", boost_id=None),
        ev("a_1", "leave", 900, "C", boost_id=None),
        ev("a_1", "checkin", 1500, "A", boost_id=None),
    ]
    assert [det.check(e) for e in events] == [[]] * len(events)
    assert det.flags("a_1") == {}


# ---------------------------------------------------------------- rules

def test_impossible_travel(det):
    det.add_boost({"id": "b2", "to_zone": "D", "targets": 20})
    assert det.check(ev("a_2", "claim", 0, "A", boost_id="b0")) == []
    # A -> D is 600 s; 100 s later is impossible (limit: 0.5 * 600 = 300 s)
    assert "impossible_travel" in det.check(ev("a_2", "claim", 100, "D", boost_id="b2"))


def test_travel_at_a_plausible_pace_is_fine(det):
    det.check(ev("a_3", "checkin", 0, "A", boost_id=None))
    assert det.check(ev("a_3", "checkin", 400, "D", boost_id=None)) == []


def test_too_fast(det):
    det.check(ev("a_4", "accept", 0, "A"))
    # A -> C is 300 s; a claim 60 s after accepting means they did not walk
    assert det.check(ev("a_4", "claim", 60, "C")) == ["too_fast"]


def test_burst(det):
    # boost b1 has 20 targets -> limit max(10, 0.2 * 20) = 10 claims per minute
    for i in range(10):
        det.check(ev(f"a_{i}", "accept", 0, "A"))
        assert det.check(ev(f"a_{i}", "claim", 400 + i, "C")) == []
    det.check(ev("a_10", "accept", 0, "A"))
    assert det.check(ev("a_10", "claim", 410, "C")) == ["burst"]


def test_claims_spread_over_time_are_not_a_burst(det):
    for i in range(20):
        det.check(ev(f"a_{i}", "accept", 0, "A"))
        assert det.check(ev(f"a_{i}", "claim", 400 + 30 * i, "C")) == []


def test_duplicate_claim_same_boost(det):
    det.check(ev("a_5", "accept", 0, "A"))
    assert det.check(ev("a_5", "claim", 400, "C")) == []
    assert det.check(ev("a_5", "claim", 420, "C")) == ["duplicate"]


def test_duplicate_code_by_another_attendee(det):
    det.check(ev("a_6", "accept", 0, "A"))
    det.check(ev("a_7", "accept", 0, "A"))
    assert det.check(ev("a_6", "claim", 400, "C", code="X1Y2")) == []
    assert det.check(ev("a_7", "claim", 405, "C", code="X1Y2")) == ["duplicate"]


def test_farming(det):
    det.check(ev("a_8", "checkin", 0, "C", boost_id=None))
    flags = []
    for i in range(3):   # leave and come back 3 times in 30 min
        det.check(ev("a_8", "leave", 300 + 500 * i, "C", boost_id=None))
        flags.append(det.check(ev("a_8", "checkin", 400 + 500 * i, "C", boost_id=None)))
    assert flags == [[], [], ["farming"]]


def test_coming_back_a_few_times_in_an_evening_is_not_farming(det):
    det.check(ev("a_9", "checkin", 0, "C", boost_id=None))
    for i in range(3):   # 3 cycles, one per hour
        det.check(ev("a_9", "leave", 1800 + 3600 * i, "C", boost_id=None))
        assert det.check(ev("a_9", "checkin", 2400 + 3600 * i, "C", boost_id=None)) == []


def test_flags_accumulate_per_attendee(det):
    det.check(ev("a_x", "accept", 0, "A"))
    det.check(ev("a_x", "claim", 10, "C"))
    det.check(ev("a_x", "claim", 20, "C"))
    assert det.flags("a_x") == {"too_fast": 2, "duplicate": 1}
    assert det.flags("someone_else") == {}


# ---------------------------------------------------------------- Isolation Forest (optional layer)

def _honest_claim(det, who, boost_id, target, t0, rng):
    det.add_boost({"id": boost_id, "to_zone": target, "targets": 20})
    pace = float(np.clip(rng.normal(1.3, 0.2), 0.8, 2.5))     # walk time x 0.8 .. 2.5
    det.check(ev(who, "accept", t0, "A", boost_id=boost_id))
    return det.check(ev(who, "claim", t0 + det.walk_time("A", target) * pace, target, boost_id=boost_id))


def _honest_evening(det, n=200, seed=42):
    """n honest attendees: accept in A, walk to B, C or D (2, 5 or 10 min) at their own pace;
    30% take a second boost 40 min later (rule 3 allows at most 2 notifications in an hour)."""
    rng = np.random.default_rng(seed)
    for i in range(n):
        for k in range(1 + int(rng.random() < 0.3)):
            flags = _honest_claim(det, f"h_{i}", f"h{i}_{k}", str(rng.choice(["B", "C", "D"])),
                                  60.0 * i + 2400 * k, rng)
            assert flags == []                                # no model yet, no rule fires


def test_model_needs_enough_claims(det):
    _honest_evening(det, n=10)
    assert det.fit_model() is False


def test_model_false_alarms_stay_rare(det):
    _honest_evening(det)
    det.fit_model()
    rng = np.random.default_rng(7)
    flagged = sum(_honest_claim(det, f"n_{i}", f"n{i}", str(rng.choice(["B", "C", "D"])),
                                50000 + 60 * i, rng) != [] for i in range(200))
    assert flagged <= 10            # contamination 2% -> ~4 of 200; at most 5% (measured 1.3% on 30 seeds)


def test_model_flags_a_pattern_the_rules_miss(det):
    _honest_evening(det)
    assert det.fit_model() is True
    # a farmer: 4 boosts in an hour, each claimed at 0.6x the walking time (180 s for 300 s):
    # above the too_fast limit (0.5x = 150 s), so no rule fires, but nobody honest looks like this
    flags = []
    for j in range(4):
        b = f"f{j}"
        det.add_boost({"id": b, "to_zone": "C", "targets": 20})
        t0 = 30000 + 900 * j
        det.check(ev("x_bad", "accept", t0, "A", boost_id=b))
        flags.append(det.check(ev("x_bad", "claim", t0 + 180, "C", boost_id=b)))
    assert all("too_fast" not in f for f in flags)
    assert flags[-1] == ["unusual_pattern"]
