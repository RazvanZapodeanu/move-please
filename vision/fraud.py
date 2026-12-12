"""Anti-fraud for rewards: rules over AttendeeEvents (contract #5). Pure Python + NumPy.

server/ calls det.check(event) on every POST /api/event, in ts order, and refuses the
claim (no verified visit, no reward) when it returns flags. Rules (docs/playbook.md):

  impossible_travel  two claims/check-ins in different zones, closer in time than half the walk
  too_fast           claim sooner after accept than half the walk from where they accepted
  burst              more claims on one boost in 60 s than max(10, 20% of its targets)
  duplicate          the same attendee claims the same boost twice, or a code is reused
  farming            >= 3 leave -> check-in cycles in the same zone within 30 min

Why rules and not a model first: each flag comes with a reason ops can read and a sponsor
can audit, and they work from the first claim, with no training data.
"""
import heapq
from collections import Counter, defaultdict, deque

TRAVEL_FACTOR = 0.5       # nobody crosses the site at 2x walking speed, least of all in a crowd
BURST_WINDOW_S = 60
BURST_MIN = 10            # small boosts: allow up to 10 claims a minute before calling it a burst
BURST_FRAC = 0.2          # big boosts: 20% of the targets in one minute is not plausible
FARMING_WINDOW_S = 30 * 60
FARMING_CYCLES = 3
LOCATED = {"join", "accept", "decline", "claim", "checkin", "leave"}


def build_graph(zones):
    """Zone dicts (contract #1) -> {zone: {neighbor: walk_s}}. Paths are walkable both ways."""
    graph = defaultdict(dict)
    for zone in zones:
        graph[zone["id"]]  # zones without neighbors still exist
        for n in zone.get("neighbors", []):
            a, b, w = zone["id"], n["to"], float(n["walk_s"])
            graph[a][b] = min(w, graph[a].get(b, w))
            graph[b][a] = min(w, graph[b].get(a, w))
    return dict(graph)


def shortest_walks(graph, source):
    """Dijkstra from source: {zone: seconds of walking}. Unreachable zones are missing."""
    dist = {source: 0.0}
    heap = [(0.0, source)]
    while heap:
        d, zone = heapq.heappop(heap)
        if d > dist.get(zone, float("inf")):
            continue
        for nxt, w in graph.get(zone, {}).items():
            nd = d + w
            if nd < dist.get(nxt, float("inf")):
                dist[nxt] = nd
                heapq.heappush(heap, (nd, nxt))
    return dist


class FraudDetector:
    """Usage (server/): det = FraudDetector(scenario_zones); det.add_boost(boost);
    flags = det.check(event)  # [] = ok."""

    def __init__(self, zones=()):
        self.graph = build_graph(zones)
        self._walk_cache = {}
        self._boosts = {}
        self._last_claim_at = {}                 # attendee -> (ts, zone) of last claim/checkin
        self._accepts = {}                       # (attendee, boost) -> (ts, zone)
        self._claimed = set()                    # (attendee, boost)
        self._codes = set()
        self._claims_by_boost = defaultdict(deque)   # boost -> ts of recent claims
        self._last_event_in_zone = {}            # (attendee, zone) -> last event type there
        self._cycles = defaultdict(deque)        # (attendee, zone) -> ts of leave->checkin cycles
        self._flags = defaultdict(Counter)       # attendee -> Counter(flag)

    # -- inputs --------------------------------------------------------------
    def add_boost(self, boost):
        """Register a Boost (contract #4) so claims know its to_zone and targets."""
        self._boosts[boost["id"]] = boost

    def walk_time(self, a, b):
        """Shortest walk in seconds between zones a and b; None if unknown or unreachable."""
        if a == b:
            return 0.0
        if a not in self._walk_cache:
            self._walk_cache[a] = shortest_walks(self.graph, a)
        return self._walk_cache[a].get(b)

    def flags(self, attendee_id):
        """All flags raised for one attendee so far, e.g. Counter({'too_fast': 2})."""
        return Counter(self._flags.get(attendee_id, {}))

    # -- the check -----------------------------------------------------------
    def check(self, event):
        """Flags for one AttendeeEvent (contract #5); [] if nothing is suspicious."""
        who, kind = event["attendee_id"], event["type"]
        ts, zone, boost_id = float(event["ts"]), event.get("zone_id"), event.get("boost_id")
        flags = []

        if kind == "accept" and boost_id:
            self._accepts[(who, boost_id)] = (ts, zone)

        if kind in ("claim", "checkin") and zone:
            if self._impossible_travel(who, ts, zone):
                flags.append("impossible_travel")
            self._last_claim_at[who] = (ts, zone)

        if kind == "claim":
            if self._duplicate(who, boost_id, event.get("code")):
                flags.append("duplicate")
            if boost_id and self._too_fast(who, boost_id, ts, zone):
                flags.append("too_fast")
            if boost_id and self._burst(boost_id, ts):
                flags.append("burst")

        if kind == "checkin" and zone and self._farming(who, ts, zone):
            flags.append("farming")

        if kind in LOCATED and zone:
            self._last_event_in_zone[(who, zone)] = kind

        self._flags[who].update(flags)
        return flags

    # -- rules ---------------------------------------------------------------
    def _impossible_travel(self, who, ts, zone):
        prev = self._last_claim_at.get(who)
        if not prev or prev[1] == zone:
            return False
        walk = self.walk_time(prev[1], zone)
        return walk is not None and ts - prev[0] < TRAVEL_FACTOR * walk

    def _duplicate(self, who, boost_id, code):
        dup = False
        if boost_id:
            dup = (who, boost_id) in self._claimed
            self._claimed.add((who, boost_id))
        if code:
            dup = dup or code in self._codes
            self._codes.add(code)
        return dup

    def _too_fast(self, who, boost_id, ts, claim_zone):
        accepted = self._accepts.get((who, boost_id))
        if not accepted:
            return False
        accept_ts, accept_zone = accepted
        target = self._boosts.get(boost_id, {}).get("to_zone") or claim_zone
        walk = self.walk_time(accept_zone, target) if accept_zone and target else None
        return walk is not None and ts - accept_ts < TRAVEL_FACTOR * walk

    def _burst(self, boost_id, ts):
        recent = self._claims_by_boost[boost_id]
        recent.append(ts)
        while recent and recent[0] <= ts - BURST_WINDOW_S:
            recent.popleft()
        targets = self._boosts.get(boost_id, {}).get("targets", 0)
        return len(recent) > max(BURST_MIN, BURST_FRAC * targets)

    def _farming(self, who, ts, zone):
        if self._last_event_in_zone.get((who, zone)) != "leave":
            return False
        cycles = self._cycles[(who, zone)]
        cycles.append(ts)
        while cycles and cycles[0] < ts - FARMING_WINDOW_S:
            cycles.popleft()
        return len(cycles) >= FARMING_CYCLES
