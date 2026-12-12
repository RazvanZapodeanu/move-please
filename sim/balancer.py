"""Small, deterministic boost planner with hard safety checks."""

from dataclasses import dataclass
from typing import Mapping, Sequence

import numpy as np


@dataclass(frozen=True)
class BoostRequest:
    source_zone: str
    source_people: int
    source_load: float
    cold_zones: Mapping[str, int]
    zone_tiers: Mapping[str, str]
    routes: Mapping[str, Sequence[str]]


@dataclass(frozen=True)
class PlannedBoost:
    from_zone: str
    to_zone: str
    targets: int


@dataclass
class AttendeePool:
    ids: np.ndarray
    zones: np.ndarray
    opted_in: np.ndarray
    age_bands: np.ndarray
    notification_times: dict[int, list[int]]
    # Optional, per pool position: how many notifications so far and the time of the last one.
    # When given they must match notification_times; select_targets then checks rule 3 with NumPy
    # instead of a Python loop over every agent (the loop took ~30 ms a call: too slow to step the
    # evening live). Same result either way.
    notified_count: np.ndarray | None = None
    last_notified: np.ndarray | None = None


_TIER_RANK = {"normal": 0, "advisory": 1, "warning": 2, "critical": 3}


def route_is_safe(route: Sequence[str], zone_tiers: Mapping[str, str]) -> bool:
    """Routes must avoid every warning or critical zone, including connectors."""
    return all(_TIER_RANK.get(zone_tiers.get(zone, "critical"), 3) < 2 for zone in route)


def plan_boosts(request: BoostRequest, requested_targets: int) -> list[PlannedBoost]:
    """Cap at 20% of source people and distribute over >=2 safe cold zones."""
    if request.source_people <= 0 or request.source_load <= 0.85:
        return []
    eligible = [(zone, max(0, int(spare))) for zone, spare in request.cold_zones.items()
                if spare > 0 and request.zone_tiers.get(zone, "critical") == "normal"
                and route_is_safe(request.routes.get(zone, (request.source_zone, zone)), request.zone_tiers)]
    if len(eligible) < 2:
        return []
    total = min(max(0, int(requested_targets)), int(request.source_people * 0.20), sum(x[1] for x in eligible))
    if total < 2:
        return []
    # Weighted distribution while reserving at least one target for each chosen zone.
    eligible.sort(key=lambda item: (-item[1], item[0]))
    chosen = eligible[:min(len(eligible), total)]
    capacities = np.asarray([spare for _, spare in chosen], dtype=float)
    raw = total * capacities / capacities.sum()
    allocations = np.minimum(np.floor(raw).astype(int), capacities.astype(int))
    allocations[allocations == 0] = 1
    while allocations.sum() > total:
        idx = int(np.argmax(allocations))
        if allocations[idx] > 1:
            allocations[idx] -= 1
        else:
            break
    while allocations.sum() < total:
        room = capacities.astype(int) - allocations
        if room.max(initial=0) <= 0:
            break
        allocations[int(np.argmax(room))] += 1
    return [PlannedBoost(request.source_zone, zone, int(n)) for (zone, _), n in zip(chosen, allocations) if n]


def select_targets(pool: AttendeePool, source_zone: str, now_s: int, count: int,
                   rng: np.random.Generator, *, alcohol_reward: bool = False,
                   personalized: bool = False) -> np.ndarray:
    """Return eligible opted-in IDs while enforcing per-evening notification limits."""
    candidates = np.flatnonzero(pool.zones == source_zone)
    # Check opt-in explicitly before consulting history or reward eligibility.
    ok = np.asarray(pool.opted_in, dtype=bool)[candidates]
    if pool.notified_count is not None:
        sent = pool.notified_count[candidates]
        ok &= (sent < 3) & ((sent == 0) | (now_s - pool.last_notified[candidates] >= 1800))
    else:
        for i, idx in enumerate(candidates):
            if ok[i]:
                previous_timestamps = pool.notification_times.get(int(pool.ids[idx]), [])
                ok[i] = len(previous_timestamps) < 3 and not any(
                    (now_s - timestamp) < 1800 for timestamp in previous_timestamps)
    if alcohol_reward:
        ok &= pool.age_bands[candidates] == "18+"
    if personalized:
        ok &= pool.age_bands[candidates] != "<16"
    allowed = candidates[ok]
    if not allowed.size or count <= 0:
        return np.asarray([], dtype=pool.ids.dtype)
    order = rng.permutation(allowed.astype(int))[:count]
    # The caller records a timestamp only when it actually sends the notification.
    return pool.ids[order]
