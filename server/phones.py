"""Phones: POST /api/join, WS /ws/attendee/{id}, POST /api/event (shared/contracts.md #4, #5).

Phones get only the boosts registered for them with add_phone_boost(): the test boost from
POST /api/control, and the boosts of the sim's balancer (server/sim_evening.py, handed over by
Hub.tick when their starts_t comes). The mock evening's own boosts stay on /ops for the
simulated crowd: at speed 60 they come every 30 real seconds, and if they went to phones they
would use up the 3 offers of rule 3 in the first minute of the demo.

Demo mode (MP_DEMO_AUTO, Hub sets demo_first): on real phones the demo path comes first, i.e.
the operator's test boost and the automatic demo offers. A balancer offer would take one of the
phone's 3 offers and start rule 3's 30-minute gap, so a test or demo offer a few seconds later
would be held back, and a juror's phone could miss the demo. So in demo mode the balancer's boosts
reach a phone only where no demo offer can go: once the phone is at the demo target (TEST_TO, the
food court), e.g. after claiming a demo offer. The balancer still moves the simulated crowd and
shows on /ops. With MP_DEMO_AUTO=off (a real festival) its boosts reach phones as before.

Every tick, plan() offers each active phone boost to the connected phones that may get it and
tells phones when a boost they hold has ended. Hard rules enforced here (CLAUDE.md):
  1. a phone boost is in the State only while its target zone is below warning: phones then
     get "boost_end" and accepts are refused; a test boost towards such a zone is refused
  2. phone offers + the boost's own targets stay within 20% of the people in its source zones
  3. at most 3 offers per attendee per evening, 30 simulated minutes apart, opted-in only
  4. no alcohol for "<16" and "16-17"; "<16" get no targeted offer at all (no personalization)
  5. the phone sees one neutral template (reward, place, time), never the ops reason or loads

Anti-fraud (vision/fraud.py) checks every accept and claim: its rules refuse a claim, and its
Isolation Forest marks one ("unusual_pattern": still paid, logged for review). The model is
ready from the first claim of every evening: it starts fitted on synthetic honest claims
(fraud_prior), and the hub refits it on those plus the evening's real claims every REFIT_EVERY
claims, off the event loop (server.main, Hub.refit_fraud).
"""
import functools
import heapq
import logging
from collections import Counter
from dataclasses import dataclass, field

from server.evening import clock
from vision.fraud import FraudDetector, honest_claim_rows, synthetic_model
from vision.tiers import TIER_LEVEL

log = logging.getLogger("uvicorn.error")

MAX_OFFERS = 3          # rule 3: per attendee per evening
MIN_GAP_S = 30 * 60     # rule 3: simulated seconds between two offers
MAX_SHARE = 0.2         # rule 2: share of a zone's people a boost may target
MIN_LEFT_S = 10 * 60    # no new offer for a boost ending sooner (10 s real): it would use up one of
                        # the 3 offers of rule 3 for a card that disappears at once
MINORS = {"<16", "16-17"}
REFIT_EVERY = 10        # real claims between two refits of the anti-fraud model

# Test boost (POST /api/control): to the food court (cold in the sim and in the mock), 15
# simulated minutes, for every open phone that is not there already (from_zones = all the other
# zones). Its target is not the camera's zone (stage_east), so a camera alert does not block it.
TEST_TO = "food_court_a"
TEST_LEN_S = 900
TEST_MAX_CLAIMS = 100
TEST_REWARD = {"label": "2 la 1 la limonada", "value_lei": 15, "sponsor_id": "sp_drinks", "alcohol": False}

# Demo mode (MP_DEMO_AUTO, server.main): each open phone that said yes and is 16+ gets its own test
# offer (same target and reward) AUTO_FIRST_S real seconds after its page opens, then one every
# AUTO_EVERY_S while it is eligible. Rules 1, 3 and 4 and "not already at the target" still decide.
AUTO_FIRST_S = 15
AUTO_EVERY_S = 60
AUTO_LEN_S = 45 * 60   # simulated: 45 s real to accept and walk, ended before the next one comes


@functools.lru_cache(maxsize=1)
def fraud_prior():
    """(rows, model) every evening's anti-fraud model starts with: synthetic honest claims and the
    Isolation Forest fitted on them (once per process, ~1 s). Without scikit-learn: (None, None),
    and the rules alone decide."""
    try:
        rows, model = honest_claim_rows(), synthetic_model()
    except ImportError:
        log.warning("anti-fraud: scikit-learn missing, rules only (no Isolation Forest)")
        return None, None
    log.info("anti-fraud: rules + Isolation Forest (fitted on %d synthetic honest claims, refit "
             "every %d real claims)", len(rows), REFIT_EVERY)
    return rows, model


def blocked(tiers, zone_id):
    """Rule 1: no one is routed to a zone in warning or critical."""
    return TIER_LEVEL[tiers.get(zone_id, "normal")] >= TIER_LEVEL["warning"]


def routes(zones):
    """(from, to) -> the zones a walk passes, after `from`, up to `to` included, along the
    shortest walk on the zones' neighbors (Dijkstra). Rule 1 needs the zones walked through."""
    graph = {z["id"]: [(n["to"], n["walk_s"]) for n in z.get("neighbors") or []] for z in zones}
    out = {}
    for start in graph:
        best, prev, todo = {start: 0}, {}, [(0, start)]
        while todo:
            d, zid = heapq.heappop(todo)
            if d > best[zid]:
                continue
            for nxt, walk in graph[zid]:
                if d + walk < best.get(nxt, float("inf")):
                    best[nxt], prev[nxt] = d + walk, zid
                    heapq.heappush(todo, (d + walk, nxt))
        for end in best:
            path, zid = [], end
            while zid != start:
                path.append(zid)
                zid = prev[zid]
            out[(start, end)] = path[::-1]
    return out


@dataclass
class Attendee:
    id: str
    age_band: str
    opt_in: bool
    zone_id: str | None
    offers: dict = field(default_factory=dict)   # boost_id -> t when offered
    accepted: set = field(default_factory=set)
    claimed: set = field(default_factory=set)


def public_view(boost, zone_names):
    """What a phone sees of a Boost. No reason, no loads, no targets (rule 5)."""
    place = zone_names.get(boost["to_zone"], boost["to_zone"])
    reward = boost["reward"]
    return {
        "id": boost["id"], "type": boost["type"],
        "to_zone": boost["to_zone"], "to_zone_name": place,
        "reward": {"label": reward["label"], "value_lei": reward["value_lei"]},
        "expires_t": boost["expires_t"], "expires_clock": clock(boost["expires_t"]),
        "text": f"{reward['label']} la {place}. Valabil pana la {clock(boost['expires_t'])}.",
    }


def ended_message(boost_id):
    return {"type": "boost_end", "boost_id": boost_id, "text": "Oferta s-a incheiat."}


class Phones:
    """Attendees, their sockets and their offers. Like Hub, only the event loop touches it."""

    def __init__(self, zones):
        self.zones = zones
        self.zone_names = {z["id"]: z["name"] for z in zones}
        self.routes = routes(zones)
        self.attendees = {}      # attendee_id -> Attendee, in join order (offers go in that order)
        self.sockets = {}        # attendee_id -> WebSocket, only while the page is open
        self._test_seq = 0       # never reset, so a test boost id is unique for the whole run
        self._auto_seq = 0       # the same for the demo mode's offers, b_auto_NNN
        self.auto_next = {}      # attendee_id -> real time (s) its next automatic offer is due
        self.demo_first = False  # demo mode: test and demo offers before the balancer's (see top)
        self._new_evening()

    def _new_evening(self):
        """Everything that belongs to one evening; attendees and sockets stay."""
        rows, model = fraud_prior()
        self.fraud = FraudDetector(self.zones, prior_rows=rows, model=model)
        self.fit_at = 0           # real claims the anti-fraud model had seen at its last fit
        self.phone_boosts = {}    # boost_id -> Boost meant for phones (test boost, sim balancer)
        self.from_balancer = set()  # ids of the phone boosts that came from the sim's balancer
        self.boosts = {}          # boost_id -> copy of the Boost as last seen in a State
        self.active = set()       # phone boost ids active in the last State
        self.offered = Counter()  # boost_id -> phones offered
        self.accepts = Counter()  # boost_id -> phones that accepted
        self.claims = Counter()   # boost_id -> verified phone claims
        self.pending = []         # (attendee_id, message) to send with the next tick

    def reset(self):
        """POST /api/control reset: a new evening. Open offers end on the phones, and the offer
        limits and anti-fraud history start again; nobody has to scan the QR again."""
        for att in self.attendees.values():
            for bid in att.offers:
                if bid in self.active and bid not in att.claimed:
                    self.pending.append((att.id, ended_message(bid)))
            att.offers.clear()
            att.accepted.clear()
            att.claimed.clear()
            # Where the phone was (a claim puts it in the boost's zone) belongs to the old evening:
            # unknown again, until a checkin or a join from a QR with ?zone= says where it is.
            att.zone_id = None
        pending = self.pending
        self._new_evening()
        self.pending = pending
        self.auto_next.clear()  # demo mode: first automatic offer again ~15 s after the reset

    def new_loop(self, length):
        """The demo loop started the evening again by itself (server.main, MP_LOOP). Unlike reset,
        these are the same people on the same real evening, so rule 3 keeps counting: each phone
        keeps its offers, moved `length` back in time, as if the evening had simply gone on.
        Open offers end; the old boosts and their counters go with the old loop."""
        for att in self.attendees.values():
            for bid in att.offers:
                if bid in self.active and bid not in att.claimed:
                    self.pending.append((att.id, ended_message(bid)))
            att.offers = {bid: when - length for bid, when in att.offers.items()}
            att.accepted.clear()
            att.claimed.clear()
        pending = self.pending
        self._new_evening()
        self.pending = pending

    # -- boosts for phones ------------------------------------------------------------------
    def add_phone_boost(self, boost, balancer=False):
        """Register a Boost (contract #4) to be offered to phones while it is active.
        balancer: it comes from the sim's balancer (Hub.tick), not from the demo path."""
        self.phone_boosts[boost["id"]] = dict(boost)
        if balancer:
            self.from_balancer.add(boost["id"])

    def _test_boost(self, bid, t, length, reason):
        """To the food court from every other zone, so it reaches anyone not there already."""
        return {"id": bid, "type": "flash",
                "from_zones": [z["id"] for z in self.zones if z["id"] != TEST_TO],
                "to_zone": TEST_TO, "reward": dict(TEST_REWARD),
                "starts_t": t, "expires_t": t + length, "targets": 0,
                "max_claims": TEST_MAX_CLAIMS, "accepted": 0, "claimed": 0, "status": "active",
                "reason": reason}

    def create_test_boost(self, t, tiers):
        """POST /api/control test_boost. Returns (Boost, None) or (None, reason)."""
        if blocked(tiers, TEST_TO):
            return None, "target_blocked"  # rule 1
        self._test_seq += 1
        boost = self._test_boost(f"b_test_{self._test_seq:02d}", t, TEST_LEN_S, "boost de test, pornit din /ops")
        self.add_phone_boost(boost)
        return boost, None

    def auto_offers(self, now, t, tiers):
        """Demo mode, every tick: a personal test offer for each open phone whose turn has come
        (`now` = real seconds). Only phones the offer may go to get one: opted in, 16+, rule 3
        (3 at most, 30 simulated minutes apart), not at the target, no walk through a zone in
        warning; none at all while the target is in warning (rule 1). Returns the new boosts."""
        if blocked(tiers, TEST_TO):
            return []
        made, probe = [], self._test_boost("", t, AUTO_LEN_S, "")
        for att in self.attendees.values():
            if not att.opt_in or att.age_band == "<16":
                self.auto_next.pop(att.id, None)  # saying yes again starts the 15 s again
                continue
            if att.id not in self.sockets:
                continue  # page closed: its turn waits, it is not given to anyone else
            if now < self.auto_next.setdefault(att.id, now + AUTO_FIRST_S):
                continue
            if not self.eligible(att, probe, t, tiers):
                continue  # checked again next tick: e.g. offered by the balancer < 30 s ago
            self._auto_seq += 1
            boost = self._test_boost(f"b_auto_{self._auto_seq:03d}", t, AUTO_LEN_S, "oferta automata (mod demo)")
            boost["for_attendee"] = att.id  # kept out of the State and of the phone's view
            self.add_phone_boost(boost)
            self.auto_next[att.id] = now + AUTO_EVERY_S
            made.append(boost)
        return made

    def state_boosts(self, t, tiers):
        """Phone boosts for the State: active ones whose target zone is below warning (rule 1)."""
        return [{k: v for k, v in b.items() if k != "for_attendee"} for b in self.phone_boosts.values()
                if b["starts_t"] <= t < b["expires_t"] and not blocked(tiers, b["to_zone"])]

    def waiting_phones(self, boost, t, tiers=None):
        """How many open phones would get this boost now (rules 2 and 3 may still hold some back)."""
        return sum(1 for att in self.attendees.values()
                   if att.id in self.sockets and self.eligible(att, boost, t, tiers))

    # -- POST /api/join ---------------------------------------------------------------------
    def join(self, req, t):
        att = self.attendees.get(req["attendee_id"])
        if att is None:
            att = Attendee(req["attendee_id"], req["age_band"], req["opt_in"], req["zone_id"])
            self.attendees[att.id] = att
        else:
            # Reloading the page joins again. The age band stays the first one, so it can never
            # be loosened to get alcohol (rule 4); opting out (or back in) is always allowed.
            att.opt_in = req["opt_in"]
            att.zone_id = req["zone_id"] or att.zone_id
        self.fraud.check({"attendee_id": att.id, "type": "join", "zone_id": att.zone_id, "ts": t})
        return {"ok": True, "attendee_id": att.id, "age_band": att.age_band, "opt_in": att.opt_in,
                "zone_id": att.zone_id, "t": t, "clock": clock(t)}

    # -- WS /ws/attendee/{id} ---------------------------------------------------------------
    def hello(self, attendee_id, t):
        """First message on the socket: the offers still open, so a reloaded page shows them again."""
        att = self.attendees[attendee_id]
        offers = [dict(public_view(self.boosts[bid], self.zone_names), accepted=bid in att.accepted)
                  for bid in att.offers if bid in self.active and bid not in att.claimed]
        return {"type": "hello", "attendee_id": att.id, "t": t, "clock": clock(t), "offers": offers}

    def eligible(self, att, boost, t, tiers=None):
        if not att.opt_in or att.age_band == "<16":                 # rules 3 and 4
            return False
        if boost["reward"].get("alcohol") and att.age_band in MINORS:  # rule 4
            return False
        if boost["id"] in att.offers:
            return False
        if self.demo_first and boost["id"] in self.from_balancer and att.zone_id != TEST_TO:
            return False  # demo mode: this phone's offers are kept for the demo path (see top)
        times = sorted(att.offers.values())
        if len(times) >= MAX_OFFERS or (times and t - times[-1] < MIN_GAP_S):  # rule 3
            return False
        # A phone without a zone (QR on the projector) counts as being in the source zone.
        if att.zone_id is None:
            return True
        if att.zone_id not in boost["from_zones"]:
            return False
        # Rule 1, "through": the walk to the target must not cross a zone in warning. (The target
        # itself: a boost whose target is in warning is not in the State at all.)
        path = self.routes.get((att.zone_id, boost["to_zone"]))
        return path is not None and not any(blocked(tiers or {}, z) for z in path[:-1])

    def still_safe(self, attendee_id, boost_id, tiers):
        """Rule 1 at the moment an offer is sent: its target, and the walk there, below warning."""
        att, b = self.attendees.get(attendee_id), self.boosts.get(boost_id)
        if att is None or b is None or blocked(tiers, b["to_zone"]):
            return False
        if att.zone_id is None:
            return True
        path = self.routes.get((att.zone_id, b["to_zone"]))
        return path is not None and not any(blocked(tiers, z) for z in path[:-1])

    def withdraw(self, attendee_id, boost_id):
        """An offer that was not sent after all: it does not count for rules 2 and 3."""
        att = self.attendees.get(attendee_id)
        if att is not None and att.offers.pop(boost_id, None) is not None:
            self.offered[boost_id] -= 1

    def plan(self, state):
        """Messages for this tick: [(attendee_id, message)]. Records the offers it makes."""
        messages, self.pending = self.pending, []
        current = {b["id"]: b for b in state["boosts"]
                   if b["status"] == "active" and b["id"] in self.phone_boosts}
        for bid, b in current.items():
            if bid not in self.boosts:
                self.fraud.add_boost(dict(b))
            self.boosts[bid] = dict(b)
        for bid in sorted(self.active - set(current)):  # expired, or target zone in warning
            for att in self.attendees.values():
                if bid in att.offers and bid not in att.claimed:
                    messages.append((att.id, ended_message(bid)))
        self.active = set(current)

        people = {z["id"]: z["count"] for z in state["zones"]}
        tiers = {z["id"]: z.get("tier", "normal") for z in state["zones"]}
        for b in current.values():
            room = int(MAX_SHARE * sum(people.get(z, 0) for z in b["from_zones"]))
            room -= b["targets"] + self.offered[b["id"]]                       # rule 2
            only = self.phone_boosts[b["id"]].get("for_attendee")  # demo mode: one phone's offer
            if b["expires_t"] - state["t"] < MIN_LEFT_S:
                continue
            for att in self.attendees.values():
                if room <= 0:
                    break
                if only and att.id != only:
                    continue
                if att.id in self.sockets and self.eligible(att, b, state["t"], tiers):
                    att.offers[b["id"]] = state["t"]
                    self.offered[b["id"]] += 1
                    room -= 1
                    messages.append((att.id, {"type": "boost", "boost": public_view(b, self.zone_names)}))
        return messages

    def overlay(self, state):
        """State for /ops with the phones counted in: targets, accepted, claimed, visit metrics."""
        boosts = [dict(b, targets=b["targets"] + self.offered[b["id"]],
                       accepted=b["accepted"] + self.accepts[b["id"]],
                       claimed=b["claimed"] + self.claims[b["id"]]) for b in state["boosts"]]
        visits = sum(self.claims.values())
        # What the claimed rewards are worth (contract #4 reward.value_lei), not a flat rate per visit.
        spent = sum(n * self.phone_boosts[bid]["reward"]["value_lei"] for bid, n in self.claims.items())
        m = state["metrics"]
        metrics = dict(m, moved_total=m["moved_total"] + visits,
                       sponsor_visits=m["sponsor_visits"] + visits,
                       reward_cost_lei=m["reward_cost_lei"] + spent)
        return dict(state, boosts=boosts, metrics=metrics)

    # -- anti-fraud model refits (server.main, Hub.refit_fraud) -------------------------------
    @property
    def refit_due(self):
        return self.fraud.model_ready and self.fraud.real_claims - self.fit_at >= REFIT_EVERY

    def take_refit(self):
        """(detector, rows) to fit a new model on; the next refit is due REFIT_EVERY claims later."""
        self.fit_at = self.fraud.real_claims
        return self.fraud, self.fraud.training_rows()

    # -- POST /api/event --------------------------------------------------------------------
    def event(self, req, t):
        """accept / decline / claim / checkin / leave. ts is the server's simulated time: a phone
        does not know it, and a ts the client chooses would let a cheater fake walking times."""
        att = self.attendees[req["attendee_id"]]
        kind, bid = req["type"], req["boost_id"]
        e = {"attendee_id": att.id, "type": kind, "boost_id": bid, "zone_id": req["zone_id"],
             "ts": t, "age_band": att.age_band}
        if req.get("code"):
            e["code"] = req["code"]

        if kind in ("checkin", "leave"):
            if not e["zone_id"]:
                return {"ok": False, "reason": "zone_required"}
            flags = self.fraud.check(e)  # farming shows up here; nothing is paid for a checkin
            if kind == "checkin":
                att.zone_id = e["zone_id"]
            elif att.zone_id == e["zone_id"]:
                att.zone_id = None
            return {"ok": True, "flags": flags}

        if not bid:
            return {"ok": False, "reason": "boost_required"}
        if bid not in att.offers:
            return {"ok": False, "reason": "not_offered"}
        if kind == "decline":
            return {"ok": True, "flags": self.fraud.check(e)}
        if bid not in self.active:
            return {"ok": False, "reason": "ended"}  # expired, or its zone went to warning (rule 1)
        boost = self.boosts[bid]

        if kind == "accept":
            e["zone_id"] = e["zone_id"] or att.zone_id  # where the walk starts, for too_fast
            flags = self.fraud.check(e)
            if bid not in att.accepted:
                att.accepted.add(bid)
                self.accepts[bid] += 1
            return {"ok": True, "flags": flags}

        # claim
        if bid not in att.accepted:
            return {"ok": False, "reason": "not_accepted"}
        e["zone_id"] = e["zone_id"] or boost["to_zone"]
        flags = self.fraud.check(e)
        if [f for f in flags if f != "unusual_pattern"]:  # rules refuse; the model only marks
            return {"ok": False, "reason": "not_verified", "flags": flags}
        if flags:
            log.info("anti-fraud: claim by %s on %s marked unusual_pattern by the model (paid, for "
                     "review)", att.id, bid)
        if boost["claimed"] + self.claims[bid] >= boost["max_claims"]:
            return {"ok": False, "reason": "full"}
        att.claimed.add(bid)
        att.zone_id = e["zone_id"]
        self.claims[bid] += 1
        return {"ok": True, "flags": flags}
