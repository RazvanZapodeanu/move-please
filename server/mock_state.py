"""Mock State (shared/contracts.md #2): the fallback when the sim from sim/ cannot run.

The server runs Dev A's simulation by default (server/sim_evening.py). This mock is used with
MP_STATE=mock, or automatically if sim/ fails to load, so /ops always has something to draw.

One deterministic evening (seed 42) on the zones of shared/scenarios/saturday.json: each zone's
load follows a smooth curve plus a little noise, so the map moves, some zones get hot
(load > 0.85) and some stay cold (< 0.5). Tiers and alerts never come from here: the server
takes them from POST /api/sensor (vision.tiers).

The numbers are invented so the frontend has something to draw; nothing here models real crowds.
"""
import math

import numpy as np

from sim.forecast import LoadForecast
from server.evening import SEED, SPEED, START_CLOCK_S, STEP_T, TICK_S, clock, load_zones  # noqa: F401
from vision.tiers import TIER_LEVEL

NOISE = 0.01                # std of the load noise added at every tick
QUEUE_SHARE = 0.01          # share of the people above 50% load who stand in a queue
PRESSURE_PER_DENSITY = 0.002  # calm speed variance (m2/s2), so pressure ~ the contract example

# Mock boosts: one every 30 simulated minutes, active for 15, from the busy bar to the food court.
BOOST_FROM, BOOST_TO = "bar_east", "food_court_a"
BOOST_EVERY_S = 1800
BOOST_LEN_S = 900
BOOST_TARGETS = 2400        # 10% of bar_east's capacity_plan; rule 2 allows at most 20% of its people
BOOST_MAX_CLAIMS = 2000
BOOST_ACCEPTS = 288         # accepts per boost by the end: 12% of the targets (contract #2 accept_rate)
BOOST_CLAIMS = 250          # most of those who accept get there and claim
BOOST_REWARD = {"label": "2 la 1 la limonada", "value_lei": 15, "sponsor_id": "sp_drinks", "alcohol": False}

# Fictional zones (rule 7), the same ids as the sim: shared/scenarios/saturday.json.
ZONES = load_zones()

# load(t) = base + amplitude * sin(2 pi t / period + phase), period in simulated minutes.
CURVES = {
    "stage_main":     (0.70, 0.20, 120, 0.0),   # peaks at 0.90: hot
    "stage_east":     (0.45, 0.25, 90, 1.5),
    "food_court_a":   (0.35, 0.08, 30, 2.0),    # never above 0.43: cold, the boosts' target
    "bar_east":       (0.80, 0.15, 30, 0.5),    # peaks at 0.95: hot, the boosts' source
    "chill_garden":   (0.30, 0.10, 60, 2.5),
    "sponsor_lounge": (0.30, 0.10, 45, 0.0),
}


def curve_load(zone_id, t):
    base, amp, period_min, phase = CURVES.get(zone_id, (0.5, 0.0, 60, 0.0))
    return base + amp * math.sin(2 * math.pi * t / (period_min * 60) + phase)


def wait_s(zone, load):
    """Playbook queue rule: wait = queue length / (servers / service time)."""
    if not zone["servers"]:
        return 0
    queue = max(0.0, load - 0.5) * zone["capacity_plan"] * QUEUE_SHARE
    return round(queue * zone["service_s"] / zone["servers"])


def boost_progress(total, index, t):
    """Accepts or claims of mock boost number `index` at time t: linear while it is active."""
    elapsed = t - index * BOOST_EVERY_S
    return round(total * min(1.0, max(0.0, elapsed / BOOST_LEN_S)))


class MockEvening:
    """step() moves the evening one tick (30 simulated s); state(...) is the State to broadcast."""

    source = "mock"

    def __init__(self, zones=ZONES, seed=SEED):
        self.zones = zones
        self.rng = np.random.default_rng(seed)
        self.t = 0
        self.loop_t = None  # the mock's curves go on forever: no demo loop
        self.peak_density = 0.0
        self.seconds_over_4 = 0
        self.forecast = LoadForecast(STEP_T)  # the same 15-minute forecast as the sim (sim/forecast.py)
        self.zone_states = self._zone_states()

    def step(self, tiers=None):
        """tiers (the sensors'): unused, the mock's curves do not react to them."""
        self.t += STEP_T
        self.zone_states = self._zone_states()

    def new_boosts(self):
        """Boosts for phones that started since the last call: none, the mock's stay on /ops."""
        return []

    def _zone_states(self):
        out = []
        noise = self.rng.normal(0.0, NOISE, len(self.zones))
        for zone, eps in zip(self.zones, noise):
            load = max(0.0, curve_load(zone["id"], self.t) + float(eps))
            count = round(load * zone["capacity_plan"])
            density = count / zone["area_m2"]
            out.append({
                "id": zone["id"],
                "count": count,
                "density": round(density, 2),
                "load": round(count / zone["capacity_plan"], 2),
                "wait_s": wait_s(zone, load),
                "tier": "normal",
                # load change over the last simulated minute, from the curve (no noise)
                "trend": round(curve_load(zone["id"], self.t) - curve_load(zone["id"], self.t - 60), 4),
                "pressure": round(density * PRESSURE_PER_DENSITY, 4),
            })
        load_15m = self.forecast.update([z["load"] for z in out])
        for z, ahead in zip(out, load_15m):
            z["load_15m"] = round(float(ahead), 4)
        densest = max(z["density"] for z in out)
        self.peak_density = max(self.peak_density, densest)
        if densest > 4:
            self.seconds_over_4 += STEP_T
        return out

    def _boosts(self, zones, tiers):
        index = self.t // BOOST_EVERY_S
        start = index * BOOST_EVERY_S
        src, dst = BOOST_FROM, BOOST_TO
        if self.t >= start + BOOST_LEN_S or src not in zones or dst not in zones:
            return []  # between two boosts
        if TIER_LEVEL[tiers.get(dst, "normal")] >= TIER_LEVEL["warning"]:
            return []  # rule 1 (circuit breaker): no boost towards a zone in warning or critical
        return [{
            "id": f"b_{index + 1:04d}", "type": "flash", "from_zones": [src], "to_zone": dst,
            "reward": dict(BOOST_REWARD),
            "starts_t": start, "expires_t": start + BOOST_LEN_S,
            "targets": BOOST_TARGETS, "max_claims": BOOST_MAX_CLAIMS,
            "accepted": boost_progress(BOOST_ACCEPTS, index, self.t),
            "claimed": boost_progress(BOOST_CLAIMS, index, self.t), "status": "active",
            "reason": f"{src} la {zones[src]['load']:.0%}, {dst} la {zones[dst]['load']:.0%}",
        }]

    def state(self, tiers=None, alerts=None):
        """State (contract #2). tiers: zone_id -> tier from vision.tiers; alerts: list of Alert (#6)."""
        tiers = tiers or {}
        zones = [dict(z, tier=tiers.get(z["id"], "normal")) for z in self.zone_states]
        by_id = {z["id"]: z for z in zones}
        bars = [z["wait_s"] for z, cfg in zip(zones, self.zones) if cfg["type"] == "bar"]
        moved = sum(boost_progress(BOOST_CLAIMS, i, self.t) for i in range(self.t // BOOST_EVERY_S + 1))
        return {
            "t": self.t, "clock": clock(self.t), "seed": SEED, "speed": SPEED,
            "zones": zones,
            "boosts": self._boosts(by_id, tiers),
            "alerts": list(alerts or []),
            "metrics": {
                "peak_density": round(self.peak_density, 2),
                "minutes_over_4": self.seconds_over_4 // 60,
                "avg_wait_bar_s": round(sum(bars) / len(bars)) if bars else 0,
                "exit_rate_ppm": 0,  # not modeled in the mock
                "moved_total": moved,
                "reward_cost_lei": moved * BOOST_REWARD["value_lei"],  # each claim gets the reward's value
                "sponsor_visits": moved,  # every mock claim is a verified visit
                "accept_rate": round(BOOST_ACCEPTS / BOOST_TARGETS, 2),
                "peak_density_without": None,  # the mock has no evening without the balancer
            },
        }
