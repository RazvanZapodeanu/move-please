"""Alert tiers per zone, from SensorReadings (shared/contracts.md #3 -> #6).

Pure NumPy: server/ imports TierEngine and calls engine.update(reading) on every
POST /api/sensor (and on simulated readings), so it must stay light.

Rules (docs/playbook.md, "Niveluri de alerta"):
  advisory  density >= 3/m2  or robust z >= 2.5
  warning   density >= 4/m2  or robust z >= 3.5 or CUSUM alarm (fast rise)
  critical  density >= 5/m2  or robust z >= 5   or pressure robust z >= 5
A tier goes up at once and comes down only after 2 simulated minutes AND 10 real seconds below it.
"""
import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np

TIERS = ["normal", "advisory", "warning", "critical"]
TIER_LEVEL = {name: i for i, name in enumerate(TIERS)}  # compare severities: TIER_LEVEL[a] > TIER_LEVEL[b]

DENSITY_THRESHOLDS = (3.0, 4.0, 5.0)  # advisory, warning, critical (Stockton: > 4/m2 is unstable)
Z_THRESHOLDS = (2.5, 3.5, 5.0)        # advisory, warning, critical (Drishti 2026)
PRESSURE_Z_CRITICAL = 5.0
MAD_TO_SIGMA = 1.4826                 # MAD * 1.4826 ~ sigma for normal data

# --- engine tuning (Dev C owns these; each choice has its reason) ---
BASELINE_S = 30 * 60        # rolling baseline per zone (playbook: last 30 min)
HOLD_S = 120.0              # hysteresis: a tier drops only after 2 min (simulated) below it...
HOLD_REAL_S = 10.0          # ...and after 10 real seconds: at speed 60 the 2 simulated minutes are
                            # 2 real seconds, and /ops would flicker between tiers
MIN_SAMPLES = 10            # warm-up: no z-score until the baseline has 10 readings
RELATIVE_MIN_DENSITY = 2.0  # z / CUSUM / pressure rules only at >= 2/m2 (outdoor planning density):
                            # below it a relative rise is not a crowd risk, and ops get fewer false alarms
DENSITY_MIN_SCALE = 0.1     # people/m2: a deviation smaller than this is below sensor precision
PRESSURE_MIN_SCALE = 0.002  # 1/s2: 10% of Helbing's ~0.02/s2 turbulence level
CUSUM_K = 1.5               # slack in z units. A steady linear fill gives z ~ 1.35 against a 30-min
                            # median baseline, whatever its slope, so k = 1.5 ignores normal fills
                            # and only accumulates a rise that is faster than the recent trend
CUSUM_H = 5.0               # alarm when the accumulated excess passes 5

SUGGESTED = {  # templates only (hard rule 6); these go to ops, never to the public
    "advisory": ["evidentiaza zona pe harta", "verifica zona pe camere"],
    "warning": ["oprire boost-uri spre zona", "info de redirectionare spre zone libere",
                "anunta staff-ul din zona"],
    "critical": ["deschide iesirile suplimentare", "panouri: rute alternative",
                 "trimite staff la zona", "pregateste echipele medicale"],
}


def fmt(x, nd=1):
    """4.3 -> '4,3' (Romanian decimal comma, as in the Alert example)."""
    return f"{x:.{nd}f}".replace(".", ",")


# ---------------------------------------------------------------------------
# Detection rules (tests: vision/tests/test_tiers.py)
# ---------------------------------------------------------------------------

def robust_z(x, window, min_scale=0.1):
    """How unusual x is compared to the values in `window`, in "sigmas", robust to outliers.

    z = (x - median(window)) / scale,  scale = max(MAD_TO_SIGMA * MAD(window), min_scale)
    where MAD(window) = median(|window - median(window)|).
    min_scale avoids division by zero (and huge z) when the window is almost constant.
    Empty window -> 0.0. Returns a Python float.

    Why median/MAD and not mean/std: a few glitches (camera flash, a bad frame) drag the
    mean and inflate std, so a real anomaly looks normal. Median and MAD ignore up to
    half the window being outliers.
    """
    w = np.asarray(window, dtype=float)
    if w.size == 0:
        return 0.0
    median = np.median(w)
    mad = np.median(np.abs(w - median))
    return float((x - median) / max(MAD_TO_SIGMA * mad, min_scale))


def cusum_update(s, z, k=0.5, h=5.0):
    """One step of a one-sided (upward) CUSUM.

    s_new = max(0, s + z - k); alarm = s_new > h.
    Returns (s_new, alarm). Only increases matter: negative z can only pull s back to 0.

    Why CUSUM: it sums small excesses over k, so a shift that stays under the z thresholds
    but persists (a wave that builds up) still trips it. A fixed threshold would wait
    until the zone is already over it.
    """
    s_new = max(0.0, float(s) + float(z) - k)
    return s_new, bool(s_new > h)


def raw_tier(density, z, cusum_alarm, pressure_z):
    """Tier for ONE reading, before hysteresis. Returns (tier, reasons).

    Each rule that fires proposes a tier; the result is the most severe one.
      density >= 3 / 4 / 5             -> advisory / warning / critical  reason: f"densitate {fmt(density)}/m2"
      z >= 2.5 / 3.5 / 5               -> advisory / warning / critical  reason: f"abatere {fmt(z)} fata de normal"
      cusum_alarm                      -> warning                        reason: "crestere rapida (CUSUM)"
      pressure_z >= PRESSURE_Z_CRITICAL -> critical                      reason: "presiune anormala"
    Thresholds: DENSITY_THRESHOLDS, Z_THRESHOLDS. Negative z never fires (a drop is not a risk).
    reasons: one string per rule that fired, in the order above; [] when the tier is "normal".
    """
    level, reasons = 0, []

    # number of thresholds passed = tier level (0 normal, 1 advisory, 2 warning, 3 critical)
    n = sum(density >= t for t in DENSITY_THRESHOLDS)
    if n:
        level = max(level, n)
        reasons.append(f"densitate {fmt(density)}/m2")

    n = sum(z >= t for t in Z_THRESHOLDS)
    if n:
        level = max(level, n)
        reasons.append(f"abatere {fmt(z)} fata de normal")

    if cusum_alarm:
        level = max(level, TIER_LEVEL["warning"])
        reasons.append("crestere rapida (CUSUM)")

    if pressure_z >= PRESSURE_Z_CRITICAL:
        level = TIER_LEVEL["critical"]
        reasons.append("presiune anormala")

    return TIERS[level], reasons


def apply_hysteresis(history, now, hold_s=HOLD_S, now_real=None, hold_real_s=0.0):
    """Tier after hysteresis: the most severe raw tier still held.

    history: deque of (ts, raw_tier, real_time), oldest first, already including the current
    reading. An entry is held while it is younger than hold_s simulated seconds, or (when
    now_real is given) younger than hold_real_s real seconds.
    1. Drop from the left every entry that is no longer held (mutate the deque: it is the memory).
    2. Return the most severe tier left (use TIER_LEVEL), or "normal" if the deque is empty.
    Effect: a tier goes up immediately and comes down only after hold_s simulated seconds AND
    hold_real_s real seconds below it, so it stays on each level at least that long.
    Why: without it a zone hovering at a threshold flips tier every reading, and the
    circuit breaker would open and close every 2 seconds. The real-time floor is there because
    the simulated hold shrinks with the sim speed (2 min at speed 60 = 2 real seconds).
    """
    def expired(entry):
        if entry[0] >= now - hold_s:
            return False
        return now_real is None or entry[2] < now_real - hold_real_s

    while history and expired(history[0]):
        history.popleft()
    return max((entry[1] for entry in history), key=TIER_LEVEL.__getitem__, default="normal")


# ---------------------------------------------------------------------------
# Engine: per-zone state + Alert (contract #6). Glue around the four functions above.
# ---------------------------------------------------------------------------

@dataclass
class _ZoneState:
    density: deque = field(default_factory=deque)   # (ts, value) baseline
    pressure: deque = field(default_factory=deque)  # (ts, value) baseline
    history: deque = field(default_factory=deque)   # (ts, raw tier, real time) for hysteresis
    cusum: float = 0.0
    prev_z: float = 0.0
    prev_pz: float = 0.0
    tier: str = "normal"


class TierEngine:
    """Usage (server/): tier, alert = engine.update(reading); alert is None unless the tier went up."""

    def __init__(self, baseline_s=BASELINE_S, hold_s=HOLD_S, min_samples=MIN_SAMPLES,
                 hold_real_s=HOLD_REAL_S):
        self.baseline_s = baseline_s
        self.hold_s = hold_s
        self.hold_real_s = hold_real_s
        self.min_samples = min_samples
        self._zones = {}
        self._alert_seq = 0

    def tier(self, zone_id):
        zone = self._zones.get(zone_id)
        return zone.tier if zone else "normal"

    def tiers(self):
        return {zone_id: zone.tier for zone_id, zone in self._zones.items()}

    def shift(self, dt):
        """Move every stored time by dt seconds. server/'s demo loop sets its clock back to 0 and
        calls shift(-length): the tiers, baselines and hysteresis carry on across the loop (a zone
        in warning stays in warning), and the next readings, stamped from t = 0, come after them."""
        for zone in self._zones.values():
            zone.density = deque((ts + dt, v) for ts, v in zone.density)
            zone.pressure = deque((ts + dt, v) for ts, v in zone.pressure)
            zone.history = deque((ts + dt, raw, real) for ts, raw, real in zone.history)

    def update(self, reading, now_real=None):
        """now_real: real seconds of this reading. Live callers leave it out (time.monotonic());
        replays (tests, --fast) pass their planned timeline, because no real time passes there."""
        if now_real is None:
            now_real = time.monotonic()
        zone_id = reading["zone_id"]
        ts = float(reading["ts"])
        density = float(reading["density"])
        pressure = float(reading.get("pressure") or 0.0)
        zone = self._zones.setdefault(zone_id, _ZoneState())

        while zone.density and zone.density[0][0] < ts - self.baseline_s:
            zone.density.popleft()
            zone.pressure.popleft()

        relative_on = density >= RELATIVE_MIN_DENSITY and len(zone.density) >= self.min_samples
        if relative_on:
            z = robust_z(density, np.array([v for _, v in zone.density]), DENSITY_MIN_SCALE)
            pz = robust_z(pressure, np.array([v for _, v in zone.pressure]), PRESSURE_MIN_SCALE)
            zone.cusum, cusum_alarm = cusum_update(zone.cusum, z, CUSUM_K, CUSUM_H)
        else:
            z = pz = 0.0
            zone.cusum, cusum_alarm = 0.0, False  # CUSUM starts fresh above the planning density

        # A z-rule needs 2 readings in a row over the threshold: a single noisy frame
        # (p ~ 1/4000 for z >= 3.5) must not trigger the circuit breaker.
        z_eff, pz_eff = min(z, zone.prev_z), min(pz, zone.prev_pz)
        zone.prev_z, zone.prev_pz = z, pz

        raw, reasons = raw_tier(density, z_eff, cusum_alarm, pz_eff)
        zone.history.append((ts, raw, now_real))
        tier = apply_hysteresis(zone.history, ts, self.hold_s, now_real, self.hold_real_s)

        # Freeze the baseline during warning/critical, so a long wave never becomes "normal".
        if TIER_LEVEL[tier] < TIER_LEVEL["warning"]:
            zone.density.append((ts, density))
            zone.pressure.append((ts, pressure))

        alert = None
        if TIER_LEVEL[tier] > TIER_LEVEL[zone.tier]:
            alert = self._make_alert(zone_id, tier, max(z_eff, pz_eff), reasons, ts)
        zone.tier = tier
        return tier, alert

    def _make_alert(self, zone_id, tier, score, reasons, ts):
        self._alert_seq += 1
        return {
            "id": f"al_{self._alert_seq:04d}",
            "zone_id": zone_id,
            "tier": tier,
            "score": round(float(score), 2),
            "reason": " si ".join(reasons),
            "ts": int(round(ts)),
            "suggested": list(SUGGESTED[tier]),
            "needs_ack": TIER_LEVEL[tier] >= TIER_LEVEL["warning"],
        }
