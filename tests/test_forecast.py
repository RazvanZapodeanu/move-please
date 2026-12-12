"""15-minute load forecast (sim/forecast.py), shown on /ops; the balancer starts on the load now,
and on the forecast only with forecast=True (comparison)."""

import numpy as np
import pytest

from sim.forecast import ALPHA, LoadForecast
from sim.run import simulate


def test_flat_loads_forecast_the_same_load_and_no_trend():
    fc = LoadForecast(dt_s=10)
    for _ in range(50):
        out = fc.update([0.4, 0.9])
    assert out == pytest.approx([0.4, 0.9])
    assert fc.trend_per_min == pytest.approx([0.0, 0.0])


def test_first_step_has_no_history_so_it_forecasts_the_load_now():
    assert LoadForecast(dt_s=10).update([0.7]) == pytest.approx([0.7])


def test_steady_growth_is_extrapolated_fifteen_minutes_ahead():
    fc = LoadForecast(dt_s=10)
    slope = 0.001  # load per 10 s step: +0.006 per minute, +0.09 in 15 minutes
    for step in range(300):
        load = 0.5 + slope * step
        out = fc.update([load])
    assert fc.trend_per_min[0] == pytest.approx(0.006, rel=1e-3)
    # Holt's level lags a ramp a little; the forecast lands within 0.01 of the true load in 15 min.
    assert out[0] == pytest.approx(load + 90 * slope, abs=0.01)
    assert out[0] > load + 0.08


def test_a_falling_zone_is_never_forecast_below_empty():
    fc = LoadForecast(dt_s=10)
    for step in range(25):  # 0.30 -> 0.06, still falling: a straight line would go below 0
        out = fc.update([0.3 - 0.01 * step])
    assert fc.level[0] + fc.steps_ahead * fc.trend[0] < 0
    assert out[0] == 0.0


def test_level_is_an_ewma_with_alpha_0_3():
    fc = LoadForecast(dt_s=10, beta=0.0)  # no trend: a plain EWMA
    fc.update([0.0])
    assert fc.update([1.0]) == pytest.approx([ALPHA])


@pytest.fixture(scope="module")
def first_half_hour():
    """The saturday surge starts at t = 600 s; 30 simulated minutes cover the balancer's start."""
    return (simulate(30, balancer=True, forecast=True), simulate(30, balancer=True, forecast=False))


def test_balancer_starts_on_the_forecast_before_the_load_reaches_0_85(first_half_hour):
    with_fc, without_fc = first_half_hour
    first_fc = min(b["starts_t"] for s in with_fc for b in s.boosts)
    first_now = min(b["starts_t"] for s in without_fc for b in s.boosts)
    assert first_fc < first_now
    at_start = next(s for s in with_fc if s.t == first_fc)
    main = next(z for z in at_start.zones if z["id"] == "stage_main")
    assert main["load"] <= 0.85 < main["load_15m"]


def test_by_default_the_balancer_starts_on_the_load_now(first_half_hour):
    _, without_fc = first_half_hour
    default = simulate(30, balancer=True)
    assert [s.boosts for s in default] == [s.boosts for s in without_fc]
    first = min(b["starts_t"] for s in default for b in s.boosts)
    at_start = next(s for s in default if s.t == first)
    assert next(z for z in at_start.zones if z["id"] == "stage_main")["load"] > 0.85


def test_every_zone_in_the_state_carries_its_forecast_and_trend(first_half_hour):
    with_fc, _ = first_half_hour
    for state in with_fc:
        for zone in state.zones:
            assert zone["load_15m"] >= 0 and np.isfinite(zone["load_15m"])
            assert np.isfinite(zone["trend"])


def test_forecast_keeps_the_hard_rules_of_the_boosts(first_half_hour):
    with_fc, _ = first_half_hour
    for state in with_fc:
        tiers = {z["id"]: z["tier"] for z in state.zones}
        people = {z["id"]: z["count"] for z in state.zones}
        for boost in state.boosts:
            assert tiers[boost["to_zone"]] == "normal"  # rule 1
            assert boost["reward"]["alcohol"] is False   # rule 4 (no age check needed)
        planned = sum(b["max_claims"] for b in state.boosts)
        sources = {z for b in state.boosts for z in b["from_zones"]}
        if state.boosts:
            # rule 2 (the split over >= 2 cold zones is planned in plan_boosts, tests/test_hard_rules.py;
            # a planned boost whose zone has nobody left to notify is not emitted)
            # rule 2: at most 20% of the source zone (the State's counts are from before the step's moves)
            assert planned <= 0.2 * sum(people[z] for z in sources)
