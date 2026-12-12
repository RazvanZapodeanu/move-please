"""Deterministic vectorized festival evening simulation."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass

import numpy as np

from .balancer import AttendeePool, BoostRequest, plan_boosts, select_targets

SEED = 42
AGENT_COUNT = 31_000
PEOPLE_PER_AGENT = 5
STEP_S = 10


@dataclass(frozen=True)
class Zone:
    id: str
    name: str
    area_m2: float
    capacity_plan: int
    polygon: list


@dataclass(frozen=True)
class State:
    t: int
    clock: str
    seed: int
    speed: int
    zones: list[dict]
    boosts: list[dict]
    alerts: list[dict]
    metrics: dict

    def as_dict(self) -> dict:
        return {"t": self.t, "clock": self.clock, "seed": self.seed, "speed": self.speed,
                "zones": self.zones, "boosts": self.boosts, "alerts": self.alerts, "metrics": self.metrics}


def saturday_zones() -> list[Zone]:
    """Compact built-in Saturday map used until shared scenario JSON is checked in."""
    specs = [
        ("stage_main", "Main Stage", 26000, 52000),
        ("stage_east", "East Stage", 24000, 48000),
        ("food_court_a", "Food Court A", 18000, 36000),
        ("bar_east", "East Bar", 12000, 24000),
        ("chill_garden", "Chill Garden", 30000, 60000),
        ("sponsor_lounge", "Sponsor Lounge", 20000, 40000),
    ]
    return [Zone(zid, name, float(area), cap, [[i * 10, 0], [i * 10 + 8, 0], [i * 10 + 8, 8], [i * 10, 8]])
            for i, (zid, name, area, cap) in enumerate(specs)]


def _tier(density: float) -> str:
    if density >= 5:
        return "critical"
    if density >= 4:
        return "warning"
    if density >= 3:
        return "advisory"
    return "normal"


def simulate(minutes: int = 60, *, scenario: str = "saturday", balancer: bool = True,
             seed: int = SEED) -> list[State]:
    if scenario != "saturday":
        raise ValueError(f"unknown scenario: {scenario}")
    zones = saturday_zones()
    rng = np.random.default_rng(seed)
    # One zone index per agent; all crowd operations below use NumPy masks/counts.
    # Start with a busy main stage and several cold alternatives for safe balancing.
    initial_agents = np.asarray([7500, 4000, 3000, 3500, 8000, 5000])
    assignment = np.repeat(np.arange(len(zones)), initial_agents)
    rng.shuffle(assignment)
    target_zone = assignment.copy()
    opted_in = rng.random(AGENT_COUNT) < 0.40
    age_bands = rng.choice(np.asarray(["<16", "16-17", "18+"]), size=AGENT_COUNT,
                           p=[0.08, 0.12, 0.80])
    notification_times: dict[int, list[int]] = {}
    states: list[State] = []
    peak_density = 0.0
    moved_total = 0
    steps = max(1, minutes * 60 // STEP_S)
    hot_active = False
    for step in range(steps + 1):
        t = step * STEP_S
        counts_agents = np.bincount(assignment, minlength=len(zones))
        people = counts_agents * PEOPLE_PER_AGENT
        density = people / np.asarray([z.area_m2 for z in zones])
        loads = people / np.asarray([z.capacity_plan for z in zones])
        peak_density = max(peak_density, float(density.max()))
        boosts = []
        hot = int(np.argmax(loads))
        hot_active = loads[hot] > 0.85 or (hot_active and loads[hot] > 0.75)
        if balancer and hot_active:
            cold_idx = np.flatnonzero((loads < 0.5) & (np.arange(len(zones)) != hot))
            cold = {zones[i].id: max(1, int((0.5 - loads[i]) * zones[i].capacity_plan)) for i in cold_idx}
            zone_ids = {z.id: _tier(float(density[i])) for i, z in enumerate(zones)}
            routes = {zones[i].id: [zones[hot].id, zones[i].id] for i in cold_idx}
            # Rebalancing is allowed only when it has multiple cool destinations.
            request = BoostRequest(zones[hot].id, int(people[hot]), float(loads[hot]), cold, zone_ids, routes)
            # Target up to 20% of the hot-zone crowd per boost wave. At 45%
            # acceptance, each wave moves about 9%; planner enforces the hard cap.
            requested_people = int(people[hot] * 0.20)
            proposed = plan_boosts(request, requested_people)
            if proposed:
                attendee_pool = AttendeePool(
                    ids=np.arange(AGENT_COUNT),
                    zones=np.asarray([z.id for z in zones], dtype=object)[assignment],
                    opted_in=opted_in,
                    age_bands=age_bands,
                    notification_times=notification_times,
                )
                for boost in proposed:
                    dest = next(i for i, z in enumerate(zones) if z.id == boost.to_zone)
                    target_count = min(int(np.ceil(boost.targets / PEOPLE_PER_AGENT)),
                                       int(counts_agents[hot] * 0.20))
                    target_ids = select_targets(attendee_pool, zones[hot].id, t, target_count,
                                                rng, personalized=False)
                    for attendee_id in target_ids:
                        notification_times.setdefault(int(attendee_id), []).append(t)
                    # A deterministic seeded response model turns notifications into
                    # movement; declined offers remain in the source zone.
                    accepted = target_ids[rng.random(len(target_ids)) < 0.45]
                    target_zone[accepted] = dest
                    assignment[accepted] = target_zone[accepted]
                    if len(target_ids):
                        boosts.append({"id": f"b_{step}_{dest}", "type": "flash", "from_zones": [zones[hot].id],
                                       "to_zone": boost.to_zone, "reward": {"label": "Festival bonus", "value_lei": 5,
                                       "sponsor_id": "sp_fictional", "alcohol": False}, "starts_t": t,
                                       "expires_t": t + 900, "targets": int(len(target_ids) * PEOPLE_PER_AGENT),
                                       "max_claims": int(boost.targets), "claimed": int(len(accepted) * PEOPLE_PER_AGENT),
                                       "status": "active", "reason": "Optional nearby visit"})
                    moved_total += len(accepted) * PEOPLE_PER_AGENT
        zones_state = [{"id": z.id, "count": int(people[i]), "density": round(float(density[i]), 4),
                        "load": round(float(loads[i]), 4), "wait_s": 0, "tier": _tier(float(density[i])),
                        "trend": 0.0, "pressure": 0.0} for i, z in enumerate(zones)]
        minute_of_day = 18 * 60 + t // 60
        clock = f"{minute_of_day // 60 % 24:02d}:{minute_of_day % 60:02d}"
        states.append(State(t, clock, seed, 60, zones_state, boosts, [], {
            "peak_density": round(peak_density, 4), "minutes_over_4": 0, "avg_wait_bar_s": 0,
            "exit_rate_ppm": 0, "moved_total": moved_total, "reward_cost_lei": moved_total,
            "sponsor_visits": moved_total, "accept_rate": 0.12,
        }))
        if step == steps:
            break
        # A fictional headliner arrival surge transfers attendees into the main stage
        # during minutes 10-30. It is the same seeded demand in both paired runs.
        surge_agents = 55 if 600 <= t < 1800 else 0
        if surge_agents:
            source_pool = np.flatnonzero(assignment != 0)
            n = min(surge_agents, len(source_pool))
            arrivals = rng.choice(source_pool, size=n, replace=False)
            assignment[arrivals] = 0
            target_zone[arrivals] = 0
    return states


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default="saturday")
    parser.add_argument("--minutes", type=int, default=60)
    args = parser.parse_args(argv)
    off = simulate(args.minutes, scenario=args.scenario, balancer=False)
    on = simulate(args.minutes, scenario=args.scenario, balancer=True)
    peak_off = max(max(z["density"] for z in s.zones) for s in off)
    peak_on = max(max(z["density"] for z in s.zones) for s in on)
    print(f"scenario={args.scenario} seed={SEED} agents={AGENT_COUNT} steps={len(off)}")
    print(f"balancer=OFF peak_density={peak_off:.4f}")
    print(f"balancer=ON  peak_density={peak_on:.4f}")
    print("final_state=" + json.dumps(on[-1].as_dict(), separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
