"""Mock State (shared/contracts.md #2) for /ws/dashboard, until Dev A's sim is ready.

One deterministic evening (seed 42): each zone's load follows a smooth curve plus a little
noise, so the map moves, some zones get hot (load > 0.85) and some stay cold (< 0.5).
Tiers and alerts never come from here: the server takes them from POST /api/sensor
(vision.tiers), as it will with the real sim.

The numbers are invented so the frontend has something to draw; nothing here models real crowds.
"""
import math

import numpy as np

from vision.tiers import TIER_LEVEL

SEED = 42
SPEED = 60                  # simulated seconds per real second (a 4 h evening in 4 min)
TICK_S = 0.5                # real seconds between two States (2 Hz)
STEP_T = int(SPEED * TICK_S)
START_CLOCK_S = 20 * 3600   # t = 0 is 20:00 (contract #2: t 8460 -> "22:21")
NOISE = 0.01                # std of the load noise added at every tick
QUEUE_SHARE = 0.2           # share of the people above 50% load who stand in a queue
PRESSURE_PER_DENSITY = 0.002  # calm speed variance (m2/s2), so pressure ~ the contract example

# Mock boosts: one every 30 simulated minutes, active for 15, from the busy bar to the quiet one.
BOOST_EVERY_S = 1800
BOOST_LEN_S = 900
BOOST_TARGETS = 120         # 10% of bar_main_1's capacity_plan; rule 2 allows at most 20% of its people
BOOST_MAX_CLAIMS = 100
BOOST_ACCEPTS = 14          # accepts per boost by the end: ~12% of the targets (contract #2 accept_rate)
BOOST_CLAIMS = 12           # most of those who accept get there and claim
COST_PER_VISIT_LEI = 3      # contract #7 example


def _zone(zone_id, name, zone_type, area_m2, servers=0, service_s=0):
    """Contract #1 fields the server needs (polygon belongs to the map); neighbors are added below."""
    return {"id": zone_id, "name": name, "type": zone_type, "area_m2": area_m2,
            "capacity_plan": area_m2 * 2, "capacity_unstable": area_m2 * 4,
            "servers": servers, "service_s": service_s, "sponsor_id": None, "neighbors": []}


# Fictional names (rule 7). Ids match vision/: fake_sensor sends stage_main and bar_main_1
# by default, vision/cameras.json uses exit_e1. Dev A's shared/scenarios/saturday.json replaces this.
ZONES = [
    _zone("stage_main", "Scena principala", "stage", 30000),
    _zone("stage_2", "Scena 2", "stage", 8000),
    _zone("bar_main_1", "Bar central", "bar", 600, servers=12, service_s=45),
    _zone("bar_east_2", "Bar est", "bar", 500, servers=8, service_s=45),
    _zone("food_court_a", "Food court", "food", 2500, servers=20, service_s=90),
    _zone("toilets_n", "Toalete nord", "toilet", 300, servers=30, service_s=120),
    _zone("sponsor_lounge", "Lounge partener", "sponsor", 800),
    _zone("chill", "Zona chill", "chill", 3000),
    _zone("gate_g1", "Poarta G1", "gate", 1500),
    _zone("exit_e1", "Iesirea E1", "exit", 1200),
]

# Walking paths (a, b, walk_s, width_m), both ways. vision.fraud needs them for walking times
# (too_fast, impossible_travel); bar_east_2 is 3 min from bar_main_1 ("cold zone within 5 min").
PATHS = [
    ("stage_main", "bar_main_1", 120, 10), ("stage_main", "food_court_a", 180, 12),
    ("stage_main", "gate_g1", 300, 15), ("stage_main", "exit_e1", 240, 15),
    ("bar_main_1", "bar_east_2", 180, 6), ("bar_main_1", "toilets_n", 90, 6),
    ("food_court_a", "bar_east_2", 120, 8), ("food_court_a", "sponsor_lounge", 90, 8),
    ("sponsor_lounge", "chill", 120, 8), ("stage_2", "chill", 150, 10),
    ("stage_2", "bar_east_2", 120, 8), ("gate_g1", "chill", 200, 10), ("exit_e1", "gate_g1", 240, 12),
]
_by_id = {z["id"]: z for z in ZONES}
for _a, _b, _walk, _width in PATHS:
    _by_id[_a]["neighbors"].append({"to": _b, "walk_s": _walk, "width_m": _width})
    _by_id[_b]["neighbors"].append({"to": _a, "walk_s": _walk, "width_m": _width})

# load(t) = base + amplitude * sin(2 pi t / period + phase), period in simulated minutes.
CURVES = {
    "stage_main":     (0.70, 0.20, 120, 0.0),   # peaks at 0.90: hot
    "stage_2":        (0.45, 0.25, 90, 1.5),
    "bar_main_1":     (0.80, 0.15, 30, 0.5),    # peaks at 0.95: hot, the boosts' source
    "bar_east_2":     (0.35, 0.08, 30, 2.0),    # never above 0.43: cold, the boosts' target
    "food_court_a":   (0.55, 0.20, 60, 3.0),
    "toilets_n":      (0.60, 0.25, 20, 1.0),
    "sponsor_lounge": (0.30, 0.10, 45, 0.0),
    "chill":          (0.25, 0.10, 60, 2.5),
    "gate_g1":        (0.30, 0.25, 480, 1.57),  # busiest at 20:00 (arrivals), then empties
    "exit_e1":        (0.30, 0.30, 480, 4.71),  # empty at 20:00, fills towards midnight
}


def curve_load(zone_id, t):
    base, amp, period_min, phase = CURVES.get(zone_id, (0.5, 0.0, 60, 0.0))
    return base + amp * math.sin(2 * math.pi * t / (period_min * 60) + phase)


def clock(t):
    minutes = int((START_CLOCK_S + t) // 60) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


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

    def __init__(self, zones=ZONES, seed=SEED):
        self.zones = zones
        self.rng = np.random.default_rng(seed)
        self.t = 0
        self.peak_density = 0.0
        self.seconds_over_4 = 0
        self.zone_states = self._zone_states()

    def step(self):
        self.t += STEP_T
        self.zone_states = self._zone_states()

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
        densest = max(z["density"] for z in out)
        self.peak_density = max(self.peak_density, densest)
        if densest > 4:
            self.seconds_over_4 += STEP_T
        return out

    def _boosts(self, zones, tiers):
        index = self.t // BOOST_EVERY_S
        start = index * BOOST_EVERY_S
        src, dst = "bar_main_1", "bar_east_2"
        if self.t >= start + BOOST_LEN_S or src not in zones or dst not in zones:
            return []  # between two boosts
        if TIER_LEVEL[tiers.get(dst, "normal")] >= TIER_LEVEL["warning"]:
            return []  # rule 1 (circuit breaker): no boost towards a zone in warning or critical
        return [{
            "id": f"b_{index + 1:04d}", "type": "flash", "from_zones": [src], "to_zone": dst,
            "reward": {"label": "2 la 1 la limonada", "value_lei": 15,
                       "sponsor_id": "sp_drinks", "alcohol": False},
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
                "reward_cost_lei": moved * COST_PER_VISIT_LEI,
                "sponsor_visits": moved,  # every mock claim is a verified visit
                "accept_rate": round(BOOST_ACCEPTS / BOOST_TARGETS, 2),
            },
        }
