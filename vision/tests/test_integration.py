"""Rehearsal for CRITERIA.md #6 before Dev D's server exists.

A stub server does exactly what vision/README.md asks of server/ ("Pentru server (Dev D): tiers"):
POST /api/sensor -> TierEngine.update -> tier + Alert; GET /api/state -> {"t": sim time}.
fake_sensor and the CV runner talk to it over real HTTP, like they will talk to FastAPI.
If these pass and the real server fails, the problem is in the glue, not in vision/.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from vision import fake_sensor
from vision.sensor_out import validate_reading
from vision.tiers import TIER_LEVEL, TierEngine

T0 = 9000.0          # sim time when the sensor starts (any evening time works)
ALERT_KEYS = {"id", "zone_id", "tier", "score", "reason", "ts", "suggested", "needs_ack"}  # contract #6


class StubServer:
    """Minimal stand-in for server/: one TierEngine, sim clock advancing `every` s per GET /api/state."""

    def __init__(self, every=2.0):
        self.engine = TierEngine()
        self.t = T0
        self.every = every
        self.readings, self.alerts, self.tiers, self.rejected = [], [], {}, []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != "/api/state":
                    return self._reply(404, {})
                t, stub.t = stub.t, stub.t + stub.every   # the sim moves on between readings
                self._reply(200, {"t": t, "zones": [], "alerts": stub.alerts})

            def do_POST(self):
                if self.path != "/api/sensor":
                    return self._reply(404, {})
                reading = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                problems = validate_reading(reading)
                if problems:                           # FastAPI + pydantic would answer 422
                    stub.rejected.append((reading, problems))
                    return self._reply(422, {"detail": problems})
                # --- the README snippet, verbatim in spirit ---
                tier, alert = stub.engine.update(reading)
                stub.tiers[reading["zone_id"]] = tier
                if alert:
                    stub.alerts.append(alert)
                stub.readings.append(reading)
                self._reply(200, {"tier": tier})

            def _reply(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        # single-threaded on purpose: TierEngine is not thread-safe (README), like one event loop
        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        base = f"http://127.0.0.1:{self.httpd.server_port}"
        self.sensor_url, self.state_url = f"{base}/api/sensor", f"{base}/api/state"

    def first_alert_at_least(self, zone, tier):
        return next((a for a in self.alerts
                     if a["zone_id"] == zone and TIER_LEVEL[a["tier"]] >= TIER_LEVEL[tier]), None)


@pytest.fixture
def server():
    stub = StubServer()
    thread = threading.Thread(target=stub.httpd.serve_forever, daemon=True)
    thread.start()
    yield stub
    stub.httpd.shutdown()
    stub.httpd.server_close()


def check_alert_contract(alert):
    assert set(alert) == ALERT_KEYS
    assert alert["needs_ack"] is (TIER_LEVEL[alert["tier"]] >= TIER_LEVEL["warning"])
    assert isinstance(alert["suggested"], list) and alert["reason"]


def test_fake_sensor_through_http_gives_server_side_warning(server, tmp_path):
    out = tmp_path / "r.jsonl"
    result = fake_sensor.main(["--zones", "stage_main,bar_main_1", "--spike", "stage_main@60",
                               "--duration", "200", "--fast", "--quiet",
                               "--url", server.sensor_url, "--state-url", server.state_url,
                               "--out", str(out)])

    # every reading reached the server; nothing fell back to the file
    assert result["posted"] == 200 and result["written"] == 0
    assert not out.exists()
    assert server.rejected == [] and len(server.readings) == 200

    # ts comes from State.t, not from the laptop clock, and goes forward per zone
    for zone in ("stage_main", "bar_main_1"):
        ts = [r["ts"] for r in server.readings if r["zone_id"] == zone]
        assert ts[0] == T0 and all(b > a for a, b in zip(ts, ts[1:]))

    # the server's own TierEngine raises the warning within 30 s of the spike (criterion 6)
    alert = server.first_alert_at_least("stage_main", "warning")
    assert alert is not None
    assert 0 <= alert["ts"] - (T0 + 60) <= 30
    for a in server.alerts:
        check_alert_contract(a)
    assert all(a["zone_id"] == "stage_main" for a in server.alerts)   # the calm zone stays quiet

    # what ops sees agrees with the sensor's local view, and the circuit breaker is on
    assert alert["ts"] - T0 == result["first_warning"]["stage_main"]
    assert TIER_LEVEL[server.tiers["stage_main"]] >= TIER_LEVEL["warning"]
    assert server.tiers["bar_main_1"] == "normal"


def test_refused_reading_is_kept_and_does_not_pause_posting(server, tmp_path, monkeypatch, capsys):
    # a reading the server refuses (e.g. a contract mismatch) must not be lost silently,
    # and must not stop the next good readings for retry_s like a dead server would
    import vision.sensor_out as so
    real_validate = so.validate_reading
    monkeypatch.setattr(so, "validate_reading", lambda r: [])     # let a bad one leave the sensor
    out = tmp_path / "r.jsonl"
    sink = so.SensorSink(url=server.sensor_url, out_path=out, echo=False)
    bad = so.make_reading("stage_main", T0, 1.5)
    bad["source"] = "drone"                                       # not in the contract's list
    assert real_validate(bad) != []

    assert sink.send(bad) == "file"
    assert sink.send(so.make_reading("stage_main", T0 + 2, 1.5)) == "posted"
    assert len(server.rejected) == 1 and len(server.readings) == 1
    assert sink.refused == 1 and sink.written == 1 and sink.posted == 1
    assert json.loads(out.read_text(encoding="utf-8")) == bad
    assert "422" in capsys.readouterr().err


def test_replayed_cv_spike_reaches_the_server_and_gives_warning_within_30s(server, tmp_path):
    # the demo path: readings recorded once from the clip, sent again without the model
    from vision import run
    replay = Path(run.__file__).resolve().parent / "replays" / "cam_square_spike.jsonl"
    recorded, meta = run.load_replay(replay)

    summary = run.main(["--replay", str(replay), "--fast", "--quiet",
                        "--url", server.sensor_url, "--state-url", server.state_url,
                        "--out", str(tmp_path / "r.jsonl")])

    assert summary["posted"] == len(recorded) and summary["written"] == 0 and server.rejected == []
    assert [r["ts"] for r in server.readings] == [T0 + 2 * i for i in range(len(recorded))]
    assert [r["density"] for r in server.readings] == [r["density"] for r in recorded]
    alert = server.first_alert_at_least(recorded[0]["zone_id"], "warning")
    assert alert is not None and 0 <= alert["ts"] - (T0 + meta["spike_at"]) <= 30
    check_alert_contract(alert)


# ---------------------------------------------------------------- the real clip (slow)

WEIGHTS = Path("/.lwcc/weights/DM-Count_SHA.pth")


@pytest.mark.slow
@pytest.mark.skipif(not WEIGHTS.exists(), reason="LWCC weights not downloaded")
def test_cv_on_the_clip_through_http_gives_server_side_warning(server, tmp_path):
    from vision import run
    cam = run.load_camera("cam_square")
    if not Path(cam["video"]).exists():
        pytest.skip("test clip not on this laptop")

    summary = run.main(["--fast", "--quiet", "--max-readings", "25", "--inject-spike-at", "24",
                        "--url", server.sensor_url, "--state-url", server.state_url,
                        "--out", str(tmp_path / "r.jsonl")])

    assert summary["posted"] == 25 and summary["written"] == 0 and server.rejected == []
    assert all(r["source"] == "cv" and r["zone_id"] == cam["zone_id"] for r in server.readings)
    alert = server.first_alert_at_least(cam["zone_id"], "warning")
    assert alert is not None and 0 <= alert["ts"] - (T0 + 24) <= 30
    check_alert_contract(alert)
