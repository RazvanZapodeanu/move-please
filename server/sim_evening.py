"""The evening from Dev A's simulation (sim/), played by the server at 2 Hz.

The server steps the sim live (sim.run.Evening): one tick = STEP_T simulated seconds = 3 steps
of 10 s, at SPEED, so the 9 h evening lasts 9 real minutes. Each step gets the sensors' tiers,
so the balancer never plans a boost to or through a zone a camera has in warning (rule 1).
Without sensor input the steps are exactly those of sim.run.simulate() (seed 42).

sim.run.simulate() is also run once per balancer switch (~5 s with the balancer, ~1 s without)
and cached in server/.cache/ (not in git) under a hash of sim/*.py and the scenario file: the run
without the balancer gives peak_density_without, and the run with it the demo loop's point.

What the server adds (the sim knows nothing about sensors or phones):
- tier: the most severe of the sim's own density tier and the sensors' tier (vision.tiers)
- boosts: each boost of the sim's balancer is handed to Phones.add_phone_boost when its
  starts_t comes. From there it is offered to the open phones (rules 1-5, server/phones.py) and
  shown on /ops while it is active and its target zone is below warning (rule 1)
- clock: server.evening.clock (t = 0 is 18:00, the same as the sim's own clock)
- reward_cost_lei: claimed x reward.value_lei over the balancer's boosts so far; the sim's own
  metric counts 1 leu per moved person whatever the reward is worth
- peak_density_without: peak_density of the same evening without the balancer (same seed, same
  t), for the with/without comparison on /ops. peak_density = the highest zone-average density
  (people in the zone / its area_m2) seen so far in any zone

Rule 1 is checked three times: by the sim's balancer (with the sensors' tiers), when a boost
starts (server.main, Hub.tick: a boost to a zone in warning is not handed to anyone) and when an
offer is sent to a phone (Hub._send_phone). A boost already running whose target goes to warning
disappears from the State and from the phones.
"""
import hashlib
import json
from bisect import bisect_right
import logging
import time

from server.evening import REPO, SCENARIO, SPEED, STEP_T, clock, scenario_path, worst_tier

CACHE_DIR = REPO / "server" / ".cache"
log = logging.getLogger("uvicorn.error")
_memo = {}  # cache key -> run, so tests and resets in one process compute it once


def cache_key(scenario, balancer):
    """Changes when sim/*.py, the scenario file or the balancer switch change."""
    h = hashlib.sha256()
    for path in sorted((REPO / "sim").glob("*.py")) + [scenario_path(scenario)]:
        h.update(path.name.encode())
        h.update(path.read_bytes())
    h.update(b"balancer=on" if balancer else b"balancer=off")
    return h.hexdigest()[:16]


def compute_run(scenario=SCENARIO, balancer=True):
    """One evening from sim/: every step's zones and metrics, and every boost of the balancer."""
    from sim.run import simulate  # imported here: a broken sim/ only breaks this source, not the server

    states = simulate(None, scenario=scenario, balancer=balancer)
    boosts = sorted((b for s in states for b in s.boosts), key=lambda b: b["starts_t"])
    return {"scenario": scenario, "balancer": balancer, "seed": states[0].seed,
            "dt_s": states[1].t - states[0].t,
            "steps": [{"t": s.t, "zones": s.zones, "metrics": s.metrics} for s in states],
            "boosts": boosts}


def load_run(scenario=SCENARIO, balancer=True):
    """compute_run(), from memory, from the disk cache, or computed now (and cached)."""
    key = cache_key(scenario, balancer)
    if key in _memo:
        return _memo[key]
    path = CACHE_DIR / f"{scenario}_balancer_{'on' if balancer else 'off'}_{key}.json"
    if path.is_file():
        run = json.loads(path.read_text(encoding="utf-8"))
    else:
        log.info("sim: computing the %s evening (balancer %s) once, ~20 s; cached in server/.cache/",
                 scenario, "on" if balancer else "off")
        start = time.perf_counter()
        run = compute_run(scenario, balancer)
        log.info("sim: %d steps, %d boosts, in %.1f s", len(run["steps"]), len(run["boosts"]),
                 time.perf_counter() - start)
        CACHE_DIR.mkdir(exist_ok=True)
        (CACHE_DIR / ".gitignore").write_text("*\n", encoding="utf-8", newline="\n")
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(run, separators=(",", ":")), encoding="utf-8", newline="\n")
        tmp.replace(path)  # a server killed mid-write leaves no half file behind
    _memo[key] = run
    return run


# Demo loop: how long the last picture stays on /ops before the evening starts again (10 s real at
# speed 60), for a scenario that stops moving early. saturday.json moves until 03:00, so there the
# loop comes at the end of the evening (t = 32400).
LOOP_HOLD_S = 600


def activity_end(run):
    """t of the evening's last change: a zone's count changes, or a balancer boost ends."""
    last, prev = 0, None
    for step in run["steps"]:
        counts = [z["count"] for z in step["zones"]]
        if prev is not None and counts != prev:
            last = step["t"]
        prev = counts
    return max([last] + [b["expires_t"] for b in run["boosts"]])


class SimEvening:
    """Same interface as MockEvening: step(tiers), state(tiers, alerts), new_boosts(), zones, t.

    Two ways to get the steps:
    - live (what the server does): a sim.run.Evening computes each 10 s step when the tick gets
      there, with the sensors' tiers, so the balancer itself never plans a boost to or through a
      zone a camera has in warning (rule 1). Without sensor tiers the steps are exactly the
      precomputed run's (same seed), so the numbers stay those of `python -m sim.run`.
    - replay: the steps of `run` as they are (tests with hand-made runs).
    """

    source = "sim"

    def __init__(self, zones, run, evening_no=1, baseline=None, live=None):
        """run: the evening computed beforehand (load_run). Replayed as is, or with live (a fresh
        sim.run.Evening) only the reference for loop_t and for the zones' order.
        loop_t: with the demo loop on (server.main, MP_LOOP), the evening starts again at this t:
        LOOP_HOLD_S after its last change (a zone's count, or a boost's end), at most at its end."""
        sim_ids = [z["id"] for z in run["steps"][0]["zones"]]
        if sim_ids != [z["id"] for z in zones]:
            raise ValueError(f"sim zones {sim_ids} differ from the scenario's")
        self.zones = zones
        self.run = run
        self.live = live
        self.baseline = baseline  # the run without the balancer, or None if it could not be loaded
        self.dt = run["dt_s"]
        self.end_t = run["steps"][-1]["t"]
        self.loop_t = min(activity_end(run) + LOOP_HOLD_S, self.end_t)
        # A reset plays the same boosts again; new ids, so a phone never mixes an old offer with a
        # new one (as for the test boosts, b_test_NN).
        self.suffix = "" if evening_no == 1 else f"_r{evening_no}"
        self.t = 0
        self._tiers = {}  # the sensors' tiers last given to step(), for the live balancer
        self._next_boost = 0
        # Reward spend so far: running sum of claimed x value_lei, by boost start time.
        self._starts, self._spent = [], [0]
        if live is None:
            self.steps, self.boosts = run["steps"], run["boosts"]
            for b in self.boosts:
                self._account(b)
        else:
            self.steps, self.boosts = [], []
            self._compute_to(0, {})

    def _account(self, boost):
        self._starts.append(boost["starts_t"])
        self._spent.append(self._spent[-1] + boost["claimed"] * boost["reward"]["value_lei"])

    def _compute_to(self, t, tiers):
        """Live: compute the steps up to t, giving the balancer the sensors' tiers."""
        while not self.live.done and (len(self.steps) - 1) * self.dt < t:
            state = self.live.step(sensor_tiers=tiers)
            self.steps.append({"t": state.t, "zones": state.zones, "metrics": state.metrics})
            for b in state.boosts:
                self.boosts.append(b)
                self._account(b)

    def step(self, tiers=None):
        self.t = min(self.t + STEP_T, self.end_t)  # the evening stops at its last State
        self._tiers = dict(tiers or {})
        if self.live is not None:
            self._compute_to(self.t, self._tiers)

    def new_boosts(self):
        """The balancer's boosts that started since the last call and are still running."""
        if self.live is not None:
            self._compute_to(self.t, self._tiers)  # t may have been moved by hand (tests)
        out, boosts = [], self.boosts
        while self._next_boost < len(boosts) and boosts[self._next_boost]["starts_t"] <= self.t:
            b = boosts[self._next_boost]
            self._next_boost += 1
            if b["expires_t"] > self.t:
                # In the sim an accepting agent walks right away and is counted in `claimed`,
                # so its accepted = claimed (contract #4 has both since 12:55).
                out.append(dict(b, id=b["id"] + self.suffix, reward=dict(b["reward"]),
                                from_zones=list(b["from_zones"]), accepted=b.get("accepted", b["claimed"])))
        return out

    def state(self, tiers=None, alerts=None):
        """State (contract #2) at self.t. tiers: zone_id -> tier from the sensors (vision.tiers)."""
        tiers = tiers or {}
        if self.live is not None:
            self._compute_to(self.t, self._tiers)  # t may have been moved by hand (tests)
        i = self.t // self.dt
        step = self.steps[min(i, len(self.steps) - 1)]
        zones = [dict(z, tier=worst_tier(z["tier"], tiers.get(z["id"], "normal"))) for z in step["zones"]]
        without = None
        if self.baseline is not None:
            without = self.baseline["steps"][min(i, len(self.baseline["steps"]) - 1)]["metrics"]["peak_density"]
        metrics = dict(step["metrics"], reward_cost_lei=self._spent[bisect_right(self._starts, self.t)],
                       peak_density_without=without)
        return {"t": self.t, "clock": clock(self.t), "seed": self.run["seed"], "speed": SPEED,
                "zones": zones, "boosts": [], "alerts": list(alerts or []), "metrics": metrics}
