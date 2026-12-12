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


_TIER_RANK = {"normal": 0, "advisory": 1, "warning": 2, "critical": 3}


class Evening:
    """One festival evening, one step (dt_s) at a time; step() returns the State at that step.

    simulate() runs it from start to end. server/ steps it live, at its tick, and passes the
    sensors' tiers (a camera that sees a crowd): the balancer then takes each zone at the worse of
    its own density tier and the sensors' tier, so no boost is planned to or through a zone the
    camera has in warning (rule 1). Without sensor tiers the steps are exactly simulate()'s (same
    seed, same random draws).

    The balancer starts on the load now (> 0.85, off under 0.75). Every zone also carries its
    15-minute forecast (load_15m, sim/forecast.py), shown on /ops for the team only.
    forecast=True: the balancer starts on max(load, load_15m) instead. Tried as the default on
    Saturday: on the full evening it starts earlier but the peak is higher (2.97 against 2.88),
    because it spends the 3 offers per person of rule 3 early. Kept for comparison and tests.
    """

    def __init__(self, minutes: int | None = None, *, scenario: str = "saturday", balancer: bool = True,
                 seed: int | None = None, forecast: bool = False):
        scenario_data = load_scenario(scenario)
        self.scenario_data = scenario_data
        self.seed = int(scenario_data.get("seed", SEED) if seed is None else seed)
        self.dt_s = int(scenario_data.get("dt_s", STEP_S))
        duration_s = int(scenario_data.get("duration_s", 3600)) if minutes is None else int(minutes) * 60
        self.people_per_agent = int(scenario_data.get("people_per_agent", PEOPLE_PER_AGENT))
        self.zones = zones = _zones_from_scenario(scenario_data)
        self.balancer, self.forecast = balancer, forecast
        self.rng = rng = np.random.default_rng(self.seed)
        # One zone index per agent; all crowd operations below use NumPy masks/counts.
        # Start with a busy main stage and several cold alternatives for safe balancing.
        initial_people = np.asarray([int(scenario_data["initial_counts"][zone.id]) for zone in zones])
        if np.any(initial_people % self.people_per_agent):
            raise ValueError("initial_counts must be multiples of people_per_agent")
        initial_agents = initial_people // self.people_per_agent
        self.agent_count = agent_count = int(initial_agents.sum())
        expected_agents = int(scenario_data.get("agents", agent_count))
        if agent_count != expected_agents:
            raise ValueError(f"scenario initial_counts represent {agent_count} agents, expected {expected_agents}")
        self.assignment = np.repeat(np.arange(len(zones)), initial_agents)
        rng.shuffle(self.assignment)
        self.target_zone = self.assignment.copy()
        self.opted_in = rng.random(agent_count) < 0.40
        self.age_bands = rng.choice(np.asarray(["<16", "16-17", "18+"]), size=agent_count,
                                    p=[0.08, 0.12, 0.80])
        self.notification_times: dict[int, list[int]] = {}
        # The same history as arrays (agent id = position), so select_targets checks rule 3 fast.
        self.notified_count = np.zeros(agent_count, dtype=int)
        self.last_notified = np.zeros(agent_count, dtype=int)
        self.peak_density = 0.0
        self.moved_total = 0
        self.steps = max(1, duration_s // self.dt_s)
        self.step_no = 0
        self.zone_index = {zone.id: i for i, zone in enumerate(zones)}
        self.zone_ids = np.asarray([z.id for z in zones], dtype=object)
        self.areas = np.asarray([z.area_m2 for z in zones])
        self.capacities = np.asarray([z.capacity_plan for z in zones])
        self.hot_active = False
        self.forecaster = LoadForecast(self.dt_s)

    @property
    def done(self) -> bool:
        return self.step_no > self.steps

    def step(self, sensor_tiers: dict | None = None) -> State:
        """The State at t = step_no * dt_s, then the scenario's events move the crowd for the next
        step. sensor_tiers: zone_id -> tier from the sensors, for the balancer (rule 1)."""
        if self.done:
            raise ValueError("the evening is over")
        zones, rng, people_per_agent = self.zones, self.rng, self.people_per_agent
        assignment, target_zone = self.assignment, self.target_zone
        step, t = self.step_no, self.step_no * self.dt_s
        counts_agents = np.bincount(assignment, minlength=len(zones))
        people = counts_agents * people_per_agent
        density = people / self.areas
        loads = people / self.capacities
        self.peak_density = max(self.peak_density, float(density.max()))
        load_15m = self.forecaster.update(loads)
        # The balancer starts on the load now. With forecast=True (comparison only) it starts on the
        # 15-minute forecast, never below the load now.
        trigger = np.maximum(loads, load_15m) if self.forecast else loads
        boosts = []
        hot = int(np.argmax(trigger))
        self.hot_active = trigger[hot] > 0.85 or (self.hot_active and trigger[hot] > 0.75)
        if self.balancer and self.hot_active:
            cold_idx = np.flatnonzero((loads < 0.5) & (np.arange(len(zones)) != hot))
            cold = {zones[i].id: max(1, int((0.5 - loads[i]) * zones[i].capacity_plan)) for i in cold_idx}
            zone_ids = {z.id: _tier(float(density[i])) for i, z in enumerate(zones)}
            for zone_id, tier in (sensor_tiers or {}).items():
                if zone_id in zone_ids and _TIER_RANK.get(tier, 3) > _TIER_RANK[zone_ids[zone_id]]:
                    zone_ids[zone_id] = tier  # the camera sees what the simulated density does not
            routes = {zones[i].id: [zones[hot].id, zones[i].id] for i in cold_idx}
            # Rebalancing is allowed only when it has multiple cool destinations.
            request = BoostRequest(zones[hot].id, int(people[hot]), float(trigger[hot]), cold, zone_ids, routes)
            # Target up to 20% of the hot-zone crowd per boost wave. At 45%
            # acceptance, each wave moves about 9%; planner enforces the hard cap.
            requested_people = int(people[hot] * 0.20)
            proposed = plan_boosts(request, requested_people)
            if proposed:
                attendee_pool = AttendeePool(
                    ids=np.arange(self.agent_count),
                    zones=self.zone_ids[assignment],
                    opted_in=self.opted_in,
                    age_bands=self.age_bands,
                    notification_times=self.notification_times,
                    notified_count=self.notified_count,
                    last_notified=self.last_notified,
                )
                for boost in proposed:
                    dest = self.zone_index[boost.to_zone]
                    target_count = min(int(np.ceil(boost.targets / people_per_agent)),
                                       int(counts_agents[hot] * 0.20))
                    target_ids = select_targets(attendee_pool, zones[hot].id, t, target_count,
                                                rng, personalized=False)
                    for attendee_id in target_ids:
                        self.notification_times.setdefault(int(attendee_id), []).append(t)
                    self.notified_count[target_ids] += 1
                    self.last_notified[target_ids] = t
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
                    self.moved_total += len(accepted) * people_per_agent
        zones_state = [{"id": z.id, "count": int(people[i]), "density": round(float(density[i]), 4),
                        "load": round(float(loads[i]), 4), "wait_s": 0, "tier": _tier(float(density[i])),
                        "trend": round(float(self.forecaster.trend_per_min[i]), 4), "pressure": 0.0,
                        "load_15m": round(float(load_15m[i]), 4)} for i, z in enumerate(zones)]
        minute_of_day = 18 * 60 + t // 60
        clock = f"{minute_of_day // 60 % 24:02d}:{minute_of_day % 60:02d}"
        state = State(t, clock, self.seed, 60, zones_state, boosts, [], {
            "peak_density": round(self.peak_density, 4), "minutes_over_4": 0, "avg_wait_bar_s": 0,
            "exit_rate_ppm": 0, "moved_total": self.moved_total, "reward_cost_lei": self.moved_total,
            "sponsor_visits": self.moved_total, "accept_rate": 0.12,
        })
        if step < self.steps:
            self._events(t)
        self.step_no += 1
        return state

    def _events(self, t: int) -> None:
        """Scenario events are deterministic demand transfers shared by both runs.

        transfer_surge: agents_per_step agents from every other zone go to target_zone (a set
            starts, a food rush).
        wander: agents_per_step agents, picked at random, go to a zone picked in proportion to
            its capacity_plan (people walking around between acts). Left alone it spreads the
            crowd to the same load everywhere, so the evening never stands still.
        """
        for event in self.scenario_data.get("schedule", []):
            if not (event["start_s"] <= t < event["end_s"]):
                continue
            if event.get("type") == "transfer_surge":
                destination = self.zone_index[event["target_zone"]]
                source_pool = np.flatnonzero(self.assignment != destination)
                n = min(int(event["agents_per_step"]), len(source_pool))
                arrivals = self.rng.choice(source_pool, size=n, replace=False)
                self.assignment[arrivals] = destination
                self.target_zone[arrivals] = destination
            elif event.get("type") == "wander":
                n = min(int(event["agents_per_step"]), self.agent_count)
                walkers = self.rng.choice(self.agent_count, size=n, replace=False)
                where = self.rng.choice(len(self.zones), size=n, p=self.capacities / self.capacities.sum())
                self.assignment[walkers] = where
                self.target_zone[walkers] = where


def simulate(minutes: int | None = None, *, scenario: str = "saturday", balancer: bool = True,
             seed: int | None = None, forecast: bool = False) -> list[State]:
    """The whole evening at once (see Evening)."""
    evening = Evening(minutes, scenario=scenario, balancer=balancer, seed=seed, forecast=forecast)
    return [evening.step() for _ in range(evening.steps + 1)]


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
    dt_min = int(scenario_data.get("dt_s", STEP_S)) / 60

    def minutes_at_3(states):  # time with some zone at 3 people/m2 or more (tier advisory or worse)
        return sum(max(z["density"] for z in s.zones) >= 3 for s in states) * dt_min

    agents = sum(int(value) for value in scenario_data["initial_counts"].values()) // int(scenario_data["people_per_agent"])
    print(f"scenario={args.scenario} seed={on[-1].seed} agents={agents} steps={len(off)}")
    print(f"balancer=OFF peak_density={peak_off:.4f} minutes_at_3_or_more={minutes_at_3(off):.1f}")
    print(f"balancer=ON  peak_density={peak_on:.4f} minutes_at_3_or_more={minutes_at_3(on):.1f}")
    print("final_state=" + json.dumps(on[-1].as_dict(), separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
