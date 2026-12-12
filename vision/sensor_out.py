"""SensorReading output (shared/contracts.md #3): build, validate, send.

SensorSink POSTs to /api/sensor. When the server is not up (or answers with an error),
the reading goes to stdout and to a JSON Lines file instead (one reading per line, so the
file can be appended to and replayed later).
"""
import json
import sys
import time
from pathlib import Path

import requests

# 127.0.0.1, not localhost: on Windows "localhost" tries IPv6 (::1) first, uvicorn listens on
# IPv4 only, and every request waited ~2 s for the fallback (measured: 2.04 s vs 0.006 s).
DEFAULT_URL = "http://127.0.0.1:8000/api/sensor"
DEFAULT_STATE_URL = "http://127.0.0.1:8000/api/state"
DEFAULT_OUT = Path(__file__).resolve().parent / "out" / "readings.jsonl"
SOURCES = {"cv", "wristband", "pos", "app", "sim"}
FIELDS = ("zone_id", "ts", "source", "count", "density", "speed_var", "pressure", "confidence")
MAX_DENSITY = 12.0  # people/m2; above ~10 is physically impossible, so it is a sensor bug


def make_reading(zone_id, ts, density, *, speed_var=0.0, count=None, area_m2=None,
                 source="cv", confidence=1.0):
    """One SensorReading. count = given count, else density * area_m2.
    pressure = density * speed_var (Helbing's crowd pressure)."""
    if count is None:
        count = density * area_m2 if area_m2 else 0
    return {
        "zone_id": zone_id,
        "ts": int(round(ts)),
        "source": source,
        "count": int(round(count)),
        "density": round(float(density), 3),
        "speed_var": round(float(speed_var), 5),
        "pressure": round(float(density) * float(speed_var), 5),
        "confidence": round(float(confidence), 2),
    }


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def validate_reading(r):
    """List of problems with a SensorReading dict; [] means valid."""
    if not isinstance(r, dict):
        return ["not a dict"]
    errors = [f"missing {k}" for k in FIELDS if k not in r]
    errors += [f"unexpected {k}" for k in r if k not in FIELDS]
    if errors:
        return errors
    if not isinstance(r["zone_id"], str) or not r["zone_id"]:
        errors.append("zone_id must be a non-empty string")
    if r["source"] not in SOURCES:
        errors.append(f"source must be one of {sorted(SOURCES)}")
    if not isinstance(r["count"], int) or isinstance(r["count"], bool) or r["count"] < 0:
        errors.append("count must be an int >= 0")
    for k in ("ts", "density", "speed_var", "pressure", "confidence"):
        if not _is_number(r[k]) or r[k] < 0:
            errors.append(f"{k} must be a number >= 0")
    if not errors:
        if r["density"] > MAX_DENSITY:
            errors.append(f"density over {MAX_DENSITY}/m2 is not physical")
        if r["confidence"] > 1:
            errors.append("confidence must be <= 1")
    return errors


class SensorSink:
    """send(reading) -> "posted" | "file".

    url=None never posts (dry run). When the server is down (or answers 5xx) it is not retried
    for retry_s seconds, so a dead server costs one timeout, not one per reading. A 4xx means
    the server is up but refused that one reading: it goes to the file, the reason to stderr.
    """

    def __init__(self, url=DEFAULT_URL, out_path=DEFAULT_OUT, timeout=1.0, retry_s=10.0, echo=True):
        self.url = url
        self.out_path = Path(out_path)
        self.timeout = timeout
        self.retry_s = retry_s
        self.echo = echo
        self._skip_until = 0.0
        self.posted = 0
        self.written = 0
        self.refused = 0      # 4xx answers (also counted in written)

    def send(self, reading):
        errors = validate_reading(reading)
        if errors:
            raise ValueError(f"invalid SensorReading: {errors}")
        if self.url and time.monotonic() >= self._skip_until:
            try:
                resp = requests.post(self.url, json=reading, timeout=self.timeout)
                if resp.ok:
                    self.posted += 1
                    return "posted"
                if resp.status_code < 500:
                    # 4xx: the server is up but refused this reading (e.g. its model does not
                    # match the contract). Keep the reading, say why, and do NOT back off:
                    # the next readings may be fine.
                    self.refused += 1
                    print(f"[sensor] server refused the reading: {resp.status_code} {resp.text[:300]}",
                          file=sys.stderr, flush=True)
                    self._fallback(reading)
                    return "file"
            except requests.RequestException:
                pass
            self._skip_until = time.monotonic() + self.retry_s   # down or 5xx: wait before retrying
        self._fallback(reading)
        return "file"

    def _fallback(self, reading):
        line = json.dumps(reading, ensure_ascii=False)
        if self.echo:
            print(line, flush=True)
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        with self.out_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        self.written += 1


def fetch_sim_time(state_url=DEFAULT_STATE_URL, timeout=0.5):
    """Current simulated time t from GET /api/state, or None if the server is not up."""
    try:
        resp = requests.get(state_url, timeout=timeout)
        if resp.ok:
            return float(resp.json()["t"])
    except (requests.RequestException, ValueError, KeyError, TypeError):
        pass
    return None


class SimClock:
    """ts for readings (contract: seconds of the simulated evening).

    Uses State.t from the server when it answers; otherwise t0 + elapsed real seconds.
    Like SensorSink, a dead server is asked again only every retry_s seconds.
    """

    def __init__(self, state_url=DEFAULT_STATE_URL, t0=0.0, retry_s=10.0):
        self.state_url = state_url
        self.t0 = t0
        self.retry_s = retry_s
        self._skip_until = 0.0

    def ts(self, elapsed):
        if self.state_url and time.monotonic() >= self._skip_until:
            t = fetch_sim_time(self.state_url)
            if t is not None:
                return t
            self._skip_until = time.monotonic() + self.retry_s
        return self.t0 + elapsed
