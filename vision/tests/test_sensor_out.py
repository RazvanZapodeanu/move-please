"""Spec for vision/sensor_out.py and vision/fake_sensor.py."""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from vision import fake_sensor
from vision.sensor_out import SensorSink, make_reading, validate_reading


def good():
    return make_reading("stage_main", 8455, 1.33, speed_var=0.0012, count=39800, confidence=0.8)


# ---------------------------------------------------------------- build + validate

def test_make_reading_matches_contract_example():
    assert good() == {"zone_id": "stage_main", "ts": 8455, "source": "cv", "count": 39800,
                      "density": 1.33, "speed_var": 0.0012, "pressure": 0.0016, "confidence": 0.8}
    assert validate_reading(good()) == []


def test_make_reading_count_from_area():
    assert make_reading("z", 0, 2.0, area_m2=500)["count"] == 1000


@pytest.mark.parametrize("change, problem", [
    ({"source": "camera"}, "source"),
    ({"density": -0.1}, "density"),
    ({"density": 30.0}, "not physical"),
    ({"confidence": 1.5}, "confidence"),
    ({"count": True}, "count"),
    ({"count": 12.5}, "count"),
    ({"zone_id": ""}, "zone_id"),
    ({"extra": 1}, "unexpected extra"),
])
def test_validate_reading_rejects(change, problem):
    r = {**good(), **change}
    assert any(problem in e for e in validate_reading(r))


def test_validate_reading_missing_field():
    r = good()
    del r["pressure"]
    assert validate_reading(r) == ["missing pressure"]


# ---------------------------------------------------------------- sink

def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_sink_falls_back_to_stdout_and_file_when_server_is_down(tmp_path, capsys):
    out = tmp_path / "readings.jsonl"
    sink = SensorSink(url=f"http://127.0.0.1:{_free_port()}/api/sensor", out_path=out)
    assert sink.send(good()) == "file"
    assert sink.send(good()) == "file"
    lines = out.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line) for line in lines] == [good(), good()]
    assert json.loads(capsys.readouterr().out.splitlines()[0]) == good()


def test_sink_does_not_hammer_a_dead_server(tmp_path, monkeypatch):
    import vision.sensor_out as so
    calls = []

    def dead_post(*a, **k):
        calls.append(1)
        raise so.requests.ConnectionError("down")

    monkeypatch.setattr(so.requests, "post", dead_post)
    sink = SensorSink(url="http://x/api/sensor", out_path=tmp_path / "r.jsonl", echo=False)
    for _ in range(5):
        sink.send(good())
    assert len(calls) == 1          # retried only after retry_s
    assert sink.written == 5


def test_sink_posts_to_server(tmp_path):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append((self.path, json.loads(body)))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"tier": "normal"}')

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/api/sensor"
        sink = SensorSink(url=url, out_path=tmp_path / "r.jsonl")
        assert sink.send(good()) == "posted"
    finally:
        server.shutdown()
    assert received == [("/api/sensor", good())]
    assert not (tmp_path / "r.jsonl").exists()


def test_sim_clock_falls_back_and_does_not_hammer(monkeypatch):
    import vision.sensor_out as so
    calls = []
    monkeypatch.setattr(so, "fetch_sim_time", lambda url: calls.append(url))  # returns None
    clock = so.SimClock(state_url="http://x/api/state", t0=1000.0)
    assert [clock.ts(e) for e in (0, 2, 4)] == [1000.0, 1002.0, 1004.0]
    assert len(calls) == 1


def test_sim_clock_uses_server_time(monkeypatch):
    import vision.sensor_out as so
    monkeypatch.setattr(so, "fetch_sim_time", lambda url: 8455.0)
    assert so.SimClock(t0=0.0).ts(2) == 8455.0


def test_sink_refuses_invalid_reading(tmp_path):
    with pytest.raises(ValueError):
        SensorSink(url=None, out_path=tmp_path / "r.jsonl").send({**good(), "density": -1})


# ---------------------------------------------------------------- fake sensor

def test_fake_sensor_spike_gives_warning_within_30s(tmp_path):
    out = tmp_path / "r.jsonl"
    result = fake_sensor.main(["--zones", "stage_main,bar_main_1", "--spike", "stage_main@60",
                               "--duration", "200", "--dry-run", "--fast", "--quiet",
                               "--out", str(out)])
    assert 0 <= result["first_warning"]["stage_main"] - 60 <= 30
    assert "bar_main_1" not in result["first_warning"]
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 * 100                      # 2 zones x 200 s / 2 s
    assert all(validate_reading(json.loads(line)) == [] for line in lines)
