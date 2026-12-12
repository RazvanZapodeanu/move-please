"""Spec for vision/tiers.py. Run one group at a time, e.g.:
    ..\\.venv\\Scripts\\python.exe -m pytest vision/tests/test_tiers.py -k robust_z -v
"""
from collections import deque

import numpy as np
import pytest

from vision import synthetic as syn
from vision.tiers import (TIER_LEVEL, TierEngine, apply_hysteresis, cusum_update,
                          raw_tier, robust_z)


# ---------------------------------------------------------------- robust_z

def test_robust_z_center_is_zero():
    assert robust_z(3.0, np.array([1, 2, 3, 4, 5.0])) == pytest.approx(0.0)


def test_robust_z_uses_median_and_mad():
    # median 3, MAD = median(|[-2,-1,0,1,2]|) = 1 -> scale 1.4826 -> z = 3 / 1.4826
    assert robust_z(6.0, np.array([1, 2, 3, 4, 5.0])) == pytest.approx(3 / 1.4826, rel=1e-4)


def test_robust_z_ignores_outliers():
    # 200 readings around 1.5/m2, then 10 of them become 20/m2 (glitches, a camera flash...)
    rng = np.random.default_rng(42)
    clean = rng.normal(1.5, 0.1, 200)
    dirty = clean.copy()
    dirty[::20] = 20.0
    x = 2.0
    classic = (x - dirty.mean()) / dirty.std()
    assert classic < 0            # mean/std: the outliers make 2.0 look BELOW normal
    assert robust_z(x, dirty) > 3.5            # median/MAD: still clearly unusual
    assert robust_z(x, dirty) == pytest.approx(robust_z(x, clean), rel=0.15)


def test_robust_z_constant_window_uses_min_scale():
    window = np.full(20, 2.0)     # MAD = 0
    assert robust_z(2.0, window, min_scale=0.1) == pytest.approx(0.0)
    assert robust_z(2.5, window, min_scale=0.1) == pytest.approx(5.0)


def test_robust_z_empty_window():
    assert robust_z(2.5, np.array([])) == 0.0


def test_robust_z_returns_python_float():
    assert type(robust_z(6.0, np.array([1, 2, 3, 4, 5.0]))) is float


# ---------------------------------------------------------------- cusum

def test_cusum_stays_zero_below_k():
    s = 0.0
    for z in [0.0, 0.3, -2.0, 0.5, -5.0]:
        s, alarm = cusum_update(s, z, k=0.5, h=5.0)
        assert s == 0.0 and alarm is False


def test_cusum_accumulates_sustained_shift():
    # z = 1.5 with k = 0.5 adds exactly 1 per step: s = 1, 2, ..., first alarm when s = 6 > 5
    s, alarms = 0.0, []
    for _ in range(8):
        s, alarm = cusum_update(s, 1.5, k=0.5, h=5.0)
        alarms.append(alarm)
    assert s == pytest.approx(8.0)
    assert alarms.index(True) == 5


def test_cusum_single_spike_decays():
    s, alarm = cusum_update(0.0, 4.0, k=0.5, h=5.0)
    assert s == pytest.approx(3.5) and alarm is False
    s, alarm = cusum_update(s, 0.0, k=0.5, h=5.0)
    assert s == pytest.approx(3.0) and alarm is False


# ---------------------------------------------------------------- raw_tier

def test_raw_tier_normal():
    assert raw_tier(1.5, 0.5, False, 0.0) == ("normal", [])


@pytest.mark.parametrize("density, expected", [
    (2.9, "normal"), (3.2, "advisory"), (4.0, "warning"), (4.3, "warning"), (5.1, "critical"),
])
def test_raw_tier_density_thresholds(density, expected):
    tier, reasons = raw_tier(density, 0.0, False, 0.0)
    assert tier == expected
    assert any("densitate" in r for r in reasons) == (expected != "normal")


def test_raw_tier_density_reason_text():
    assert raw_tier(4.3, 0.0, False, 0.0) == ("warning", ["densitate 4,3/m2"])


@pytest.mark.parametrize("z, expected", [
    (2.4, "normal"), (2.6, "advisory"), (3.6, "warning"), (5.2, "critical"), (-6.0, "normal"),
])
def test_raw_tier_z_thresholds(z, expected):
    tier, reasons = raw_tier(2.2, z, False, 0.0)
    assert tier == expected
    assert any("abatere" in r for r in reasons) == (expected != "normal")


def test_raw_tier_cusum_gives_warning():
    tier, reasons = raw_tier(2.2, 0.0, True, 0.0)
    assert tier == "warning"
    assert reasons == ["crestere rapida (CUSUM)"]


def test_raw_tier_pressure_only_critical():
    assert raw_tier(2.2, 0.0, False, 4.0) == ("normal", [])
    tier, reasons = raw_tier(2.2, 0.0, False, 5.5)
    assert tier == "critical"
    assert reasons == ["presiune anormala"]


def test_raw_tier_takes_most_severe_and_keeps_all_reasons():
    tier, reasons = raw_tier(3.2, 2.7, True, 0.0)   # advisory + advisory + warning
    assert tier == "warning"
    assert reasons == ["densitate 3,2/m2", "abatere 2,7 fata de normal", "crestere rapida (CUSUM)"]


# ---------------------------------------------------------------- hysteresis

def _history_warning_then_normal(until):
    h = deque([(0.0, "warning")])
    h.extend((float(t), "normal") for t in range(2, until + 1, 2))
    return h


def test_hysteresis_holds_tier_for_120s():
    assert apply_hysteresis(_history_warning_then_normal(118), 118.0, 120.0) == "warning"


def test_hysteresis_drops_after_120s_and_prunes():
    history = _history_warning_then_normal(130)
    assert apply_hysteresis(history, 130.0, 120.0) == "normal"
    assert all(ts >= 130.0 - 120.0 for ts, _ in history)


def test_hysteresis_goes_up_immediately():
    history = deque((float(t), "normal") for t in range(0, 20, 2))
    history.append((20.0, "critical"))
    assert apply_hysteresis(history, 20.0, 120.0) == "critical"


def test_hysteresis_empty_is_normal():
    assert apply_hysteresis(deque(), 50.0, 120.0) == "normal"


def _history_at_speed_60(until_real):
    """warning at real 0 s, then normal every 2 real s; 120 simulated s per reading (speed 60)."""
    h = deque([(0.0, "warning", 0.0)])
    h.extend((real * 60.0, "normal", float(real)) for real in range(2, until_real + 1, 2))
    return h


def test_hysteresis_holds_10_real_seconds_at_speed_60():
    # 480 simulated s have passed (4x the 120 s hold), but only 8 real seconds
    assert apply_hysteresis(_history_at_speed_60(8), 480.0, 120.0, 8.0, 10.0) == "warning"


def test_hysteresis_drops_after_10_real_seconds_at_speed_60():
    assert apply_hysteresis(_history_at_speed_60(12), 720.0, 120.0, 12.0, 10.0) == "normal"


def test_hysteresis_without_real_time_is_simulated_time_only():
    # the old behaviour, kept for callers that pass no real time: 2 real seconds at speed 60
    assert apply_hysteresis(_history_at_speed_60(4), 240.0, 120.0) == "normal"


# ---------------------------------------------------------------- engine (needs all four)

def _run(engine, readings, speed=1.0):
    """Feed readings as a replay at `speed` (real time = ts / speed);
    return (list of (ts, density, tier), list of alerts)."""
    trace, alerts = [], []
    for r in readings:
        tier, alert = engine.update(r, now_real=r["ts"] / speed)
        trace.append((r["ts"], r["density"], tier))
        if alert:
            alerts.append(alert)
    return trace, alerts


def _first(trace, level):
    return next((t for t, _, tier in trace if TIER_LEVEL[tier] >= TIER_LEVEL[level]), None)


def test_engine_spike_gives_warning_within_30s():
    # CRITERIA.md #6: injected density spike -> warning within 30 s (readings every 2 s)
    ts, d = syn.flat(900, dt=2, base=1.5, noise=0.1)
    d = syn.add_ramp(ts, d, start_s=300, ramp_s=60, delta=3.0)
    trace, alerts = _run(TierEngine(), syn.to_readings("stage_main", ts, d))
    first_warning = _first(trace, "warning")
    assert first_warning is not None and first_warning - 300 <= 30
    assert _first(trace[:150], "advisory") is None      # nothing before the spike


def test_engine_alert_format_and_only_on_escalation():
    ts, d = syn.flat(900, dt=2, base=1.5, noise=0.1)
    d = syn.add_ramp(ts, d, start_s=300, ramp_s=60, delta=3.0)
    _, alerts = _run(TierEngine(), syn.to_readings("stage_main", ts, d))
    assert 1 <= len(alerts) <= 3                         # one per step up, not one per reading
    assert len({a["id"] for a in alerts}) == len(alerts)
    levels = [TIER_LEVEL[a["tier"]] for a in alerts]
    assert levels == sorted(levels)
    for a in alerts:
        assert set(a) == {"id", "zone_id", "tier", "score", "reason", "ts", "suggested", "needs_ack"}
        assert a["zone_id"] == "stage_main" and a["reason"] and a["suggested"]
        assert a["needs_ack"] == (TIER_LEVEL[a["tier"]] >= TIER_LEVEL["warning"])


def test_engine_tier_comes_down_after_2_minutes():
    ts, d = syn.flat(1200, dt=2, base=1.5, noise=0.1)
    d = syn.add_ramp(ts, d, start_s=300, ramp_s=60, delta=3.0)
    d = syn.add_ramp(ts, d, start_s=600, ramp_s=60, delta=-3.0)   # back to 1.5 by t = 660
    trace, _ = _run(TierEngine(), syn.to_readings("stage_main", ts, d))
    tier_at = {t: tier for t, _, tier in trace}
    assert TIER_LEVEL[tier_at[700]] >= TIER_LEVEL["warning"]     # still held
    assert tier_at[900] == "normal"                                # released


def test_engine_no_false_alarm_on_noise():
    # 2 hours of a busy but steady zone (2.5/m2 +- 0.1): never warning
    ts, d = syn.flat(7200, dt=2, base=2.5, noise=0.1)
    trace, _ = _run(TierEngine(), syn.to_readings("bar_main_1", ts, d))
    assert _first(trace, "warning") is None


def test_engine_slow_fill_is_not_a_warning():
    # a stage filling normally: 1.0 -> 3.5/m2 over 90 minutes. Advisory at 3/m2 is fine,
    # but no warning: the circuit breaker must not fire on every headliner build-up.
    ts, d = syn.flat(10 * 60 + 100 * 60, dt=2, base=1.0, noise=0.05)
    d = syn.add_ramp(ts, d, start_s=600, ramp_s=90 * 60, delta=2.5)
    trace, _ = _run(TierEngine(), syn.to_readings("stage_main", ts, d))
    assert _first(trace, "advisory") is not None
    assert _first(trace, "warning") is None


def test_engine_cusum_catches_sustained_shift_below_thresholds():
    # busy zone jumps +0.25/m2 and stays there: z ~ 1.7, far under the 3.5 warning threshold,
    # density under 3. Only CUSUM sees it (checked on 100 seeds: always, within 44 s).
    ts, d = syn.flat(1200, dt=2, base=2.5, noise=0.1)
    d = syn.add_ramp(ts, d, start_s=600, ramp_s=0, delta=0.25)
    trace, alerts = _run(TierEngine(), syn.to_readings("bar_main_1", ts, d))
    warning = next(a for a in alerts if a["tier"] == "warning")
    assert 600 <= warning["ts"] <= 720
    assert "CUSUM" in warning["reason"]


def test_engine_pressure_spike_is_critical():
    # same density, but people start pushing: speed variance x10 (pressure ~0.025/s2, Helbing ~0.02)
    ts, d = syn.flat(900, dt=2, base=2.5, noise=0.1)
    speed_var = np.where(ts >= 600, 0.01, 0.001)
    trace, alerts = _run(TierEngine(), syn.to_readings("exit_e1", ts, d, speed_var=speed_var))
    critical = next(a for a in alerts if a["tier"] == "critical")
    assert 600 <= critical["ts"] <= 630
    assert "presiune" in critical["reason"]


def test_engine_absolute_density_works_without_baseline():
    # very first reading of a zone already at 4.2/m2: no baseline yet, the absolute rule still fires
    tier, alert = TierEngine().update(
        {"zone_id": "gate_n", "ts": 0, "density": 4.2, "pressure": 0.0042})
    assert tier == "warning"
    assert "densitate" in alert["reason"]


def test_engine_zones_are_independent():
    ts, d = syn.flat(900, dt=2, base=1.5, noise=0.1)
    spike = syn.add_ramp(ts, d, start_s=300, ramp_s=60, delta=3.0)
    engine = TierEngine()
    for ra, rb in zip(syn.to_readings("zone_a", ts, spike), syn.to_readings("zone_b", ts, d)):
        engine.update(ra)
        engine.update(rb)
    assert TIER_LEVEL[engine.tier("zone_a")] >= TIER_LEVEL["warning"]
    assert engine.tier("zone_b") == "normal"


# ---------------------------------------------------------------- no flicker at any sim speed

def _spike_then_calm(every_sim_s, n_calm_before=20, n_spike=3, n_after=80):
    """Readings 2 real seconds apart: calm 1.5/m2, a short 4.5/m2 spike, calm again.
    The spike goes warning (over 4/m2), then critical (z ~ 30 against the calm baseline);
    n_after = 160 real s, longer than the 120 s hold at speed 1."""
    d = [1.5] * n_calm_before + [4.5] * n_spike + [1.5] * n_after
    return [{"zone_id": "stage_main", "ts": i * every_sim_s, "density": x, "pressure": 0.0}
            for i, x in enumerate(d)], n_calm_before + n_spike - 1


def _level_durations(trace, speed):
    """(tier, real seconds it was held) for every level the trace left by going down."""
    out, start = [], 0
    for i in range(1, len(trace)):
        prev, cur = trace[i - 1][2], trace[i][2]
        if cur != prev:
            if TIER_LEVEL[cur] < TIER_LEVEL[prev]:
                out.append((prev, (trace[i][0] - trace[start][0]) / speed))
            start = i
    return out


@pytest.mark.parametrize("speed", [1, 10, 60, 120])
def test_engine_every_level_lasts_at_least_10_real_seconds(speed):
    readings, last_spike = _spike_then_calm(every_sim_s=2 * speed)
    trace, _ = _run(TierEngine(), readings, speed=speed)
    drops = _level_durations(trace, speed)
    assert drops, "the tier should come down once the spike is over"
    for tier, held in drops:
        assert held >= 10.0, (tier, held)


def test_engine_at_speed_60_releases_after_10_real_seconds():
    readings, last_spike = _spike_then_calm(every_sim_s=120)
    trace, _ = _run(TierEngine(), readings, speed=60)
    tier = {i: t for i, (_, _, t) in enumerate(trace)}
    assert tier[last_spike] == "critical"
    assert tier[last_spike + 5] == "critical"  # 10 real s later: held (the old engine dropped it after 4)
    assert tier[last_spike + 6] == "normal"    # 12 real s later: released


def test_engine_at_speed_1_keeps_the_2_minute_hold():
    readings, last_spike = _spike_then_calm(every_sim_s=2)
    trace, _ = _run(TierEngine(), readings, speed=1)
    tier = {i: t for i, (_, _, t) in enumerate(trace)}
    assert tier[last_spike + 60] == "critical"  # 120 s later: the simulated hold is the longer one
    assert tier[last_spike + 61] == "normal"    # 122 s later


def test_engine_near_a_threshold_does_not_flicker_at_speed_60():
    # density hovering around 4/m2: warning, advisory, advisory, warning, ... every 2 real seconds
    d = [4.2, 3.8, 3.8] * 10
    readings = [{"zone_id": "stage_main", "ts": i * 120, "density": x, "pressure": 0.0}
                for i, x in enumerate(d)]
    trace, alerts = _run(TierEngine(), readings, speed=60)
    assert {tier for _, _, tier in trace} == {"warning"}
    assert len(alerts) == 1
    # the same data with only the simulated hold: the tier flips and ops get an alert per flip
    trace_old, alerts_old = _run(TierEngine(hold_real_s=0.0), readings, speed=60)
    flips = sum(a[2] != b[2] for a, b in zip(trace_old, trace_old[1:]))
    assert flips >= 5 and len(alerts_old) >= 3


# ---------------------------------------------------------------- shift (server/'s demo loop)

def _reading(ts, density):
    return {"zone_id": "z", "ts": ts, "density": density, "pressure": 0.0}


def test_shift_keeps_tier_baseline_and_hysteresis_across_a_clock_set_back():
    """The demo loop sets the evening's clock back by its length: shift(-length) moves the
    engine's stored times, so the engine goes on exactly as if the clock had not jumped (a zone
    in warning stays in warning; no "time running backwards")."""
    shifted, plain = TierEngine(), TierEngine()
    for i in range(20):
        for engine in (shifted, plain):
            engine.update(_reading(1000 + 30 * i, 1.5), now_real=float(i))
    for engine in (shifted, plain):
        assert engine.update(_reading(1600, 4.5), now_real=20.0)[0] == "warning"
    length = 1630
    shifted.shift(-length)
    assert shifted._zones["z"].history[-1][0] == 1600 - length and len(shifted._zones["z"].density) == 20
    assert shifted.tier("z") == "warning"
    # the camera goes on: from t = 0 on the shifted clock, from t = 1630 on the plain one
    for k, density in enumerate([4.5, 3.5, 3.5, 1.5, 1.5, 1.5]):
        a = shifted.update(_reading(30 * k, density), now_real=21.0 + k)
        b = plain.update(_reading(length + 30 * k, density), now_real=21.0 + k)
        assert a[0] == b[0] and (a[1] is None) == (b[1] is None)
        if a[1]:
            assert a[1]["ts"] == b[1]["ts"] - length
