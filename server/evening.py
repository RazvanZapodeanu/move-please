"""What every evening source (the sim from sim/, or the mock) shares: zones, tick, clock.

Zones come from shared/scenarios/saturday.json (contract #1), read here as plain JSON and not
through sim/, so the mock fallback still starts when sim/ cannot be imported.
"""
import json
from pathlib import Path

from vision.tiers import TIER_LEVEL

REPO = Path(__file__).resolve().parents[1]
SCENARIO = "saturday"
SEED = 42
SPEED = 60                  # simulated seconds per real second (the 9 h evening in 9 min)
TICK_S = 0.5                # real seconds between two States (2 Hz)
STEP_T = int(SPEED * TICK_S)
START_CLOCK_S = 20 * 3600   # t = 0 is 20:00 (contract #2: t 8460 -> "22:21")
COST_PER_VISIT_LEI = 3      # contract #7 example: what a verified phone visit costs the sponsor

# Walking paths (a, b, walk_s, width_m), both ways, used only while the scenario has no
# `neighbors` (saturday.json has them empty for now). vision.fraud needs walking times for
# too_fast and impossible_travel. Invented for the fictional festival: every cold zone the
# balancer uses is within 5 min of stage_main, the hot zone (playbook: "cold zone within 5 min").
WALK_PATHS = [
    ("stage_main", "stage_east", 240, 15), ("stage_main", "food_court_a", 150, 12),
    ("stage_main", "bar_east", 180, 10), ("stage_east", "bar_east", 150, 10),
    ("stage_east", "chill_garden", 180, 12), ("food_court_a", "bar_east", 180, 8),
    ("food_court_a", "sponsor_lounge", 120, 8), ("bar_east", "chill_garden", 120, 10),
    ("bar_east", "sponsor_lounge", 90, 8), ("chill_garden", "sponsor_lounge", 150, 10),
]
ZONE_KEYS = ("id", "name", "type", "polygon", "area_m2", "capacity_plan", "capacity_unstable",
             "servers", "service_s", "sponsor_id", "neighbors")


def scenario_path(name=SCENARIO):
    return REPO / "shared" / "scenarios" / f"{name}.json"


def load_scenario(name=SCENARIO):
    return json.loads(scenario_path(name).read_text(encoding="utf-8"))


def load_zones(name=SCENARIO):
    """The scenario's zones (contract #1), with WALK_PATHS as neighbors if it has none."""
    zones = [{k: z.get(k) for k in ZONE_KEYS} for z in load_scenario(name)["zones"]]
    for z in zones:
        z["neighbors"] = list(z["neighbors"] or [])
        z["servers"], z["service_s"] = z["servers"] or 0, z["service_s"] or 0
    if not any(z["neighbors"] for z in zones):
        by_id = {z["id"]: z for z in zones}
        for a, b, walk, width in WALK_PATHS:
            if a in by_id and b in by_id:  # a path to a zone the scenario dropped is skipped
                by_id[a]["neighbors"].append({"to": b, "walk_s": walk, "width_m": width})
                by_id[b]["neighbors"].append({"to": a, "walk_s": walk, "width_m": width})
    return zones


def clock(t):
    minutes = int((START_CLOCK_S + t) // 60) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def worst_tier(*tiers):
    return max(tiers, key=TIER_LEVEL.__getitem__)
