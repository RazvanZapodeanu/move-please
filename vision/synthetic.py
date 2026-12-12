"""Synthetic sensor data for tests and for the fake sensor. Deterministic: seed 42."""
import numpy as np


def flat(duration_s, dt=2.0, base=1.5, noise=0.1, seed=42):
    """Density around `base` (people/m2) with Gaussian noise, one value every dt seconds.

    Returns (ts, density) as NumPy arrays.
    """
    rng = np.random.default_rng(seed)
    ts = np.arange(0.0, duration_s, dt)
    density = base + rng.normal(0.0, noise, ts.size)
    return ts, np.clip(density, 0.0, None)


def add_ramp(ts, values, start_s, ramp_s, delta):
    """Copy of `values` that moves linearly by `delta` between start_s and start_s + ramp_s,
    then stays shifted. Negative delta = a drop. ramp_s = 0 gives a step."""
    frac = np.clip((ts - start_s) / max(ramp_s, 1e-9), 0.0, 1.0)
    return np.clip(values + delta * frac, 0.0, None)


def to_readings(zone_id, ts, density, speed_var=0.001, area_m2=1000.0, source="sim"):
    """SensorReading dicts (shared/contracts.md #3). pressure = density * speed_var (Helbing)."""
    speed_var = np.broadcast_to(np.asarray(speed_var, dtype=float), np.shape(ts))
    readings = []
    for t, d, v in zip(ts, density, speed_var):
        readings.append({
            "zone_id": zone_id,
            "ts": int(round(float(t))),
            "source": source,
            "count": int(round(float(d) * area_m2)),
            "density": round(float(d), 3),
            "speed_var": round(float(v), 5),
            "pressure": round(float(d) * float(v), 5),
            "confidence": 1.0,
        })
    return readings
