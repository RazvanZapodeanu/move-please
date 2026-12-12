"""Deterministic vectorized festival evening simulation."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .balancer import AttendeePool, BoostRequest, plan_boosts, select_targets
from .forecast import LoadForecast

SEED = 42
PEOPLE_PER_AGENT = 5
STEP_S = 10


@dataclass(frozen=True)
class Zone:
    id: str
    name: str
    area_m2: float
    capacity_plan: int
    capacity_unstable: int
    polygon: list
    type: str


REPO_ROOT = Path(__file__).resolve().parents[1]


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


def load_scenario(name: str = "saturday") -> dict:
    """Load a shared scenario by name, independent of the caller's working directory."""
    scenario_name = Path(name).stem
    scenario_path = REPO_ROOT / "shared" / "scenarios" / f"{scenario_name}.json"
    if not scenario_path.is_file():
        raise ValueError(f"unknown scenario: {name} (expected {scenario_path})")
    with scenario_path.open(encoding="utf-8") as source:
        scenario = json.load(source)
    if not isinstance(scenario.get("zones"), list) or not scenario["zones"]:
        raise ValueError(f"scenario has no zones: {scenario_path}")
    return scenario


def _zones_from_scenario(scenario: dict) -> list[Zone]:
    return [Zone(id=item["id"], name=item["name"], area_m2=float(item["area_m2"]),
                 capacity_plan=int(item["capacity_plan"]),
                 capacity_unstable=int(item["capacity_unstable"]),
                 polygon=item.get("polygon", []), type=item["type"])
            for item in scenario["zones"]]


def _tier(density: float) -> str:
    if density >= 5:
        return "critical"
    if density >= 4:
        return "warning"
    if density >= 3:
        return "advisory"
    return "normal"


def simulate(minutes: int | None = None, *, scenario: str = "saturday", balancer: bool = True,
             seed: int | None = None, forecast: bool = True) -> list[State]:
    """forecast=False: the balancer reacts to the load now, not to the 15-minute forecast
    (the behavior before the forecast; kept for comparison and tests)."""
    scenario_data = load_scenario(scenario)
    effective_seed = int(scenario_data.get("seed", SEED) if seed is None else seed)
    dt_s = int(scenario_data.get("dt_s", STEP_S))
    duration_s = int(scenario_data.get("duration_s", 3600)) if minutes is None else int(minutes) * 60
    people_per_agent = int(scenario_data.get("people_per_agent", PEOPLE_PER_AGENT))
    zones = _zones_from_scenario(scenario_data)
    rng = np.random.default_rng(effective_seed)
    # One zone index per agent; all crowd operations below use NumPy masks/counts.
    # Start with a busy main stage and several cold alternatives for safe balancing.
    initial_people = np.asarray([int(scenario_data["initial_counts"][zone.id]) for zone in zones])
    if np.any(initial_people % people_per_agent):
        raise ValueError("initial_counts must be multiples of people_per_agent")
    initial_agents = initial_people // people_per_agent
    agent_count = int(initial_agents.sum())
    expected_agents = int(scenario_data.get("agents", agent_count))
    if agent_count != expected_agents:
        raise ValueError(f"scenario initial_counts represent {agent_count} agents, expected {expected_agents}")
    assignment = np.repeat(np.arange(len(zones)), initial_agents)
    rng.shuffle(assignment)
    target_zone = assignment.copy()
    opted_in = rng.random(agent_count) < 0.40
    age_bands = rng.choice(np.asarray(["<16", "16-17", "18+"]), size=agent_count,
                           p=[0.08, 0.12, 0.80])
    notification_times: dict[int, list[int]] = {}
    states: list[State] = []
    peak_density = 0.0
    moved_total = 0
    steps = max(1, duration_s // dt_s)
    zone_index = {zone.id: i for i, zone in enumerate(zones)}
    hot_active = False
    forecaster = LoadForecast(dt_s)
    for step in range(steps + 1):
        t = step * dt_s
        counts_agents = np.bincount(assignment, minlength=len(zones))
        people = counts_agents * people_per_agent
        density = people / np.asarray([z.area_m2 for z in zones])
        loads = people / np.asarray([z.capacity_plan for z in zones])
        peak_density = max(peak_density, float(density.max()))
        load_15m = forecaster.update(loads)
        # The balancer starts on the 15-minute forecast, never below the load now: a zone already
        # over 0.85 still counts as hot even when its forecast is falling.
        trigger = np.maximum(loads, load_15m) if forecast else loads
        boosts = []
        hot = int(np.argmax(trigger))
        hot_active = trigger[hot] > 0.85 or (hot_active and trigger[hot] > 0.75)
        if balancer and hot_active:
            cold_idx = np.flatnonzero((loads < 0.5) & (np.arange(len(zones)) != hot))
            cold = {zones[i].id: max(1, int((0.5 - loads[i]) * zones[i].capacity_plan)) for i in cold_idx}
            zone_ids = {z.id: _tier(float(density[i])) for i, z in enumerate(zones)}
            routes = {zones[i].id: [zones[hot].id, zones[i].id] for i in cold_idx}
            # Rebalancing is allowed only when it has multiple cool destinations.
            request = BoostRequest(zones[hot].id, int(people[hot]), float(trigger[hot]), cold, zone_ids, routes)
            # Target up to 20% of the hot-zone crowd per boost wave. At 45%
            # acceptance, each wave moves about 9%; planner enforces the hard cap.
            requested_people = int(people[hot] * 0.20)
            proposed = plan_boosts(request, requested_people)
            if proposed:
                attendee_pool = AttendeePool(
                    ids=np.arange(agent_count),
                    zones=np.asarray([z.id for z in zones], dtype=object)[assignment],
                    opted_in=opted_in,
                    age_bands=age_bands,
                    notification_times=notification_times,
                )
                for boost in proposed:
                    dest = next(i for i, z in enumerate(zones) if z.id == boost.to_zone)
                    target_count = min(int(np.ceil(boost.targets / people_per_agent)),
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
                                       "expires_t": t + 900, "targets": int(len(target_ids) * people_per_agent),
                                       "max_claims": int(boost.targets), "claimed": int(len(accepted) * people_per_agent),
                                       "status": "active", "reason": "Optional nearby visit"})
                    moved_total += len(accepted) * people_per_agent
        zones_state = [{"id": z.id, "count": int(people[i]), "density": round(float(density[i]), 4),
                        "load": round(float(loads[i]), 4), "wait_s": 0, "tier": _tier(float(density[i])),
                        "trend": round(float(forecaster.trend_per_min[i]), 4), "pressure": 0.0,
                        "load_15m": round(float(load_15m[i]), 4)} for i, z in enumerate(zones)]
        minute_of_day = 18 * 60 + t // 60
        clock = f"{minute_of_day // 60 % 24:02d}:{minute_of_day % 60:02d}"
        states.append(State(t, clock, effective_seed, 60, zones_state, boosts, [], {
            "peak_density": round(peak_density, 4), "minutes_over_4": 0, "avg_wait_bar_s": 0,
            "exit_rate_ppm": 0, "moved_total": moved_total, "reward_cost_lei": moved_total,
            "sponsor_visits": moved_total, "accept_rate": 0.12,
        }))
        if step == steps:
            break
        # Scenario events are deterministic demand transfers shared by both runs.
        for event in scenario_data.get("schedule", []):
            if event.get("type") != "transfer_surge" or not (event["start_s"] <= t < event["end_s"]):
                continue
            destination = zone_index[event["target_zone"]]
            source_pool = np.flatnonzero(assignment != destination)
            n = min(int(event["agents_per_step"]), len(source_pool))
            arrivals = rng.choice(source_pool, size=n, replace=False)
            assignment[arrivals] = destination
            target_zone[arrivals] = destination
    return states


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default="saturday")
    parser.add_argument("--minutes", type=int)
    args = parser.parse_args(argv)
    scenario_data = load_scenario(args.scenario)
    off = simulate(args.minutes, scenario=args.scenario, balancer=False)
    on = simulate(args.minutes, scenario=args.scenario, balancer=True)
    peak_off = max(max(z["density"] for z in s.zones) for s in off)
    peak_on = max(max(z["density"] for z in s.zones) for s in on)
    agents = sum(int(value) for value in scenario_data["initial_counts"].values()) // int(scenario_data["people_per_agent"])
    print(f"scenario={args.scenario} seed={on[-1].seed} agents={agents} steps={len(off)}")
    print(f"balancer=OFF peak_density={peak_off:.4f}")
    print(f"balancer=ON  peak_density={peak_on:.4f}")
    print("final_state=" + json.dumps(on[-1].as_dict(), separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
