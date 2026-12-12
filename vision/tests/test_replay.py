"""--record / --replay: the demo plays CV readings recorded once from the clip (fast: no model).

A replay must send the very readings the CV produced (only ts is new), must not load the model or
the video, and the recordings committed in vision/replays/ must tell the demo story.
"""
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from vision import run
from vision.sensor_out import validate_reading
from vision.tiers import TIER_LEVEL, TierEngine

CAM = run.load_camera("cam_square")
REPLAYS = Path(run.__file__).resolve().parent / "replays"


class WobblyCounter:
    """Stands in for CrowdCounter: ~2.4 people/m2 on cam_square, with a little wobble like the CV."""

    def __init__(self):
        self.n = 0

    def density_map(self, frame):
        self.n += 1
        return np.full((45, 80), 0.2 + 0.004 * (self.n % 5), dtype=np.float32)


def tiny_clip(tmp_path):
    """A 3-second synthetic clip and a cameras.json pointing to it (cam_square's geometry)."""
    video = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (320, 180))
    base = np.random.default_rng(42).integers(0, 255, (180, 320, 3), dtype=np.uint8)
    for i in range(30):
        writer.write(np.roll(base, 2 * i, axis=1))
    writer.release()
    cameras = tmp_path / "cameras.json"
    cam = {k: v for k, v in CAM.items() if k not in ("name", "video")}
    cameras.write_text(json.dumps({"cam_test": dict(cam, video=video.name)}), encoding="utf-8")
    return cameras


def lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def tiers_of(readings):
    engine = TierEngine()
    return [engine.update(r, now_real=r["ts"])[0] for r in readings]


@pytest.fixture
def recording(tmp_path):
    cameras = tiny_clip(tmp_path)
    rec = tmp_path / "rec" / "spike.jsonl"
    live = run.main(["--camera", "cam_test", "--cameras", str(cameras), "--dry-run", "--fast", "--quiet",
                     "--max-readings", "30", "--inject-spike-at", "20", "--spike-ramp", "30",
                     "--record", str(rec), "--out", str(tmp_path / "live.jsonl")],
                    sensor=run.CameraSensor(CAM, counter=WobblyCounter()))
    return rec, live, tmp_path


def test_record_saves_what_was_sent_with_clip_seconds_and_the_spike_settings(recording):
    rec, live, tmp = recording
    readings = lines(rec)
    assert len(readings) == 30 and all(validate_reading(r) == [] for r in readings)
    assert [r["ts"] for r in readings] == [2.0 * i for i in range(30)]
    assert readings == lines(tmp / "live.jsonl")        # dry run: ts = t0 + elapsed = clip second
    meta = json.loads(run.meta_path(rec).read_text(encoding="utf-8"))
    assert meta == {"camera": "cam_test", "zone_id": CAM["zone_id"], "video": "clip.avi", "every": 2.0,
                    "count_scale": 1.34, "spike_at": 20.0, "spike_factor": 2.5, "spike_ramp": 30.0}
    assert live["first_warning"] is not None             # the fake crowd does escalate


def test_replay_sends_the_same_readings_without_the_model_or_the_video(recording, monkeypatch):
    rec, live, tmp = recording

    def forbidden(*args, **kwargs):
        raise AssertionError("a replay must not load the model or open the video")
    monkeypatch.setattr(run, "CameraSensor", forbidden)
    monkeypatch.setattr(run, "VideoLoop", forbidden)

    out = tmp / "replayed.jsonl"
    summary = run.main(["--replay", str(rec), "--dry-run", "--fast", "--quiet", "--out", str(out)])

    assert lines(out) == lines(rec)
    assert summary["readings"] == 30 and summary["first_warning"] == live["first_warning"]


def test_replay_gets_a_fresh_ts_and_keeps_everything_else(recording):
    rec, _, tmp = recording
    out = tmp / "replayed.jsonl"
    run.main(["--replay", str(rec), "--dry-run", "--fast", "--quiet", "--t0", "5000", "--out", str(out)])
    for sent, recorded in zip(lines(out), lines(rec)):
        assert sent["ts"] == 5000 + recorded["ts"]
        assert {k: v for k, v in sent.items() if k != "ts"} == {k: v for k, v in recorded.items() if k != "ts"}


def test_loop_starts_the_file_again_while_time_goes_on(recording):
    rec, _, tmp = recording
    out = tmp / "looped.jsonl"
    run.main(["--replay", str(rec), "--loop", "--dry-run", "--fast", "--quiet", "--max-readings", "45",
              "--out", str(out)])
    sent, recorded = lines(out), lines(rec)
    assert len(sent) == 45
    assert [r["ts"] for r in sent] == [2.0 * i for i in range(45)]      # one lap = 60 s, no gap, no repeat
    assert sent[30]["density"] == recorded[0]["density"]


def test_replay_refuses_what_it_cannot_honour(recording, tmp_path):
    rec, _, _ = recording
    with pytest.raises(SystemExit):
        run.main(["--replay", str(rec), "--inject-spike-at", "10", "--dry-run"])   # spike is in the file
    with pytest.raises(SystemExit):
        run.main(["--loop", "--dry-run"])                                          # loop needs --replay
    with pytest.raises(SystemExit, match="no replay file"):
        run.main(["--replay", str(tmp_path / "missing.jsonl"), "--dry-run"])
    bad = tmp_path / "bad.jsonl"
    bad.write_text(json.dumps({"zone_id": "exit_e1", "ts": 0, "source": "drone"}) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="not a valid SensorReading"):
        run.main(["--replay", str(bad), "--dry-run"])


# ---------------------------------------------------------------- the committed recordings

def test_calm_recording_is_one_lap_of_the_clip_and_stays_normal():
    readings, meta = run.load_replay(REPLAYS / "cam_square_calm.jsonl")
    assert meta["spike_at"] is None and meta["camera"] == "cam_square" and meta["count_scale"] == 1.34
    assert len(readings) == 37 and readings[-1]["ts"] == 72     # 74 s clip at 2 s: --loop has no seam
    assert set(tiers_of(readings)) == {"normal"}


def test_spike_recording_climbs_through_all_four_tiers_in_order():
    readings, meta = run.load_replay(REPLAYS / "cam_square_spike.jsonl")
    assert meta["spike_at"] == 20 and meta["spike_ramp"] == run.SPIKE_RAMP_S
    tiers = tiers_of(readings)
    first = {t: next(r["ts"] for r, tier in zip(readings, tiers) if tier == t) for t in set(tiers)}
    assert set(first) == {"normal", "advisory", "warning", "critical"}
    assert first["normal"] < first["advisory"] < first["warning"] < first["critical"]
    assert first["warning"] - meta["spike_at"] <= 30                       # criterion 6
    levels = [TIER_LEVEL[t] for t in tiers]
    assert levels == sorted(levels)                                        # a rising wave never steps back
