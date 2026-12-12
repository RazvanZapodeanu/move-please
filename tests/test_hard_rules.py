"""Safety invariants for the simulation and its optional incentive balancer."""

import numpy as np
import pytest

from sim.balancer import (
    AttendeePool,
    BoostRequest,
    plan_boosts,
    route_is_safe,
    select_targets,
)
from sim.run import load_scenario, simulate


def test_saturday_scenario_is_shared_contract_data_from_any_working_directory(monkeypatch, tmp_path):
    scenario = load_scenario("saturday")
    monkeypatch.chdir(tmp_path)
    assert load_scenario("saturday") == scenario
    assert scenario["seed"] == 42
    assert scenario["dt_s"] == 10
    assert scenario["duration_s"] > 0
    assert sum(scenario["initial_counts"].values()) == scenario["agents"] * scenario["people_per_agent"]
    assert all({"id", "name", "type", "polygon", "area_m2", "capacity_plan", "capacity_unstable"} <= zone.keys()
               for zone in scenario["zones"])


def test_routes_cannot_enter_or_cross_warning_zone():
    tiers = {"hot": "normal", "connector": "warning", "cold": "normal"}
    assert not route_is_safe(["hot", "connector", "cold"], tiers)
    assert not route_is_safe(["connector", "cold"], tiers)
    assert route_is_safe(["hot", "cold"], tiers)


def test_boosts_are_limited_to_twenty_percent_and_split_across_cold_zones():
    request = BoostRequest(
        source_zone="hot", source_people=100, source_load=0.93,
        cold_zones={"cold_a": 40, "cold_b": 60, "warning": 100},
        zone_tiers={"hot": "normal", "cold_a": "normal", "cold_b": "normal", "warning": "warning"},
        routes={"cold_a": ["hot", "cold_a"], "cold_b": ["hot", "cold_b"], "warning": ["hot", "warning"]},
    )
    boosts = plan_boosts(request, requested_targets=80)
    assert len(boosts) >= 2
    assert sum(boost.targets for boost in boosts) <= 20
    assert {boost.to_zone for boost in boosts} == {"cold_a", "cold_b"}
    assert all(boost.targets > 0 for boost in boosts)


def test_targets_are_opted_in_and_rate_limited_to_three_thirty_minutes_apart():
    pool = AttendeePool(
        ids=np.arange(5), zones=np.array(["hot"] * 5), opted_in=np.array([1, 1, 1, 1, 0], dtype=bool),
        age_bands=np.array(["18+", "18+", "18+", "18+", "18+"]),
        notification_times={0: [0, 1800], 1: [0, 1801, 3602], 2: [0], 3: [], 4: []},
    )
    targets = select_targets(pool, source_zone="hot", now_s=5400, count=5, rng=np.random.default_rng(42))
    assert set(targets).issubset({0, 2, 3})
    for attendee_id in targets:
        previous = pool.notification_times.get(int(attendee_id), [])
        assert len(previous) < 3
        assert all(5400 - timestamp >= 1800 for timestamp in previous)


@pytest.mark.parametrize("age_band", ["<16", "16-17"])
def test_alcohol_rewards_are_never_sent_to_under_18(age_band):
    pool = AttendeePool(
        ids=np.array([1]), zones=np.array(["hot"]), opted_in=np.array([True]),
        age_bands=np.array([age_band]), notification_times={},
    )
    assert select_targets(pool, source_zone="hot", now_s=0, count=1,
                          rng=np.random.default_rng(1), alcohol_reward=True).size == 0


def test_under_16_are_never_personalized():
    pool = AttendeePool(
        ids=np.array([1, 2]), zones=np.array(["hot", "hot"]), opted_in=np.array([True, True]),
        age_bands=np.array(["<16", "16-17"]), notification_times={},
    )
    assert select_targets(pool, source_zone="hot", now_s=0, count=2,
                          rng=np.random.default_rng(1), personalized=True).tolist() == [2]


def test_simulation_is_deterministic_and_emits_contract_states():
    first = [state.as_dict() for state in simulate(2, seed=42)]
    second = [state.as_dict() for state in simulate(2, seed=42)]
    assert first == second
    assert first[0].keys() == {"t", "clock", "seed", "speed", "zones", "boosts", "alerts", "metrics"}
    assert all({"id", "count", "density", "load", "wait_s", "tier", "trend", "pressure"} <= zone.keys()
               for zone in first[0]["zones"])
