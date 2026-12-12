"""count_scale: per-camera correction of the model's count (fast: no model, no clip).

The counter is replaced by a constant density map and the video by a tiny synthetic clip.
"""
import json

import cv2
import numpy as np
import pytest

from vision import run

CAM = run.load_camera("cam_square")


class ConstantCounter:
    """Stands in for CrowdCounter: the same density map for every frame."""

    def density_map(self, frame):
        return np.full((45, 80), 0.1, dtype=np.float32)


def frames():
    rng = np.random.default_rng(42)
    a = rng.integers(0, 255, (360, 640, 3), dtype=np.uint8)
    return a, np.roll(a, 2, axis=1)   # second frame shifted: some optical flow, like a real pair


def measure(cam):
    a, b = frames()
    return run.CameraSensor(cam, counter=ConstantCounter()).measure(a, b, 0.2)


def test_cam_square_has_the_factor_from_the_manual_count():
    assert CAM["count_scale"] == 1.34


def test_measure_multiplies_count_density_and_pressure_by_count_scale():
    plain = measure({**CAM, "count_scale": 1.0})
    scaled = measure(CAM)
    for key in ("count_in_zone", "density", "pressure"):
        assert scaled[key] == pytest.approx(plain[key] * 1.34)
    assert scaled["speed_var"] == pytest.approx(plain["speed_var"])   # movement is not a count
    assert scaled["area_m2"] == pytest.approx(plain["area_m2"])


def test_a_camera_without_count_scale_is_left_as_the_model_says():
    cam = {k: v for k, v in CAM.items() if k != "count_scale"}
    assert measure(cam)["count_in_zone"] == pytest.approx(measure({**CAM, "count_scale": 1.0})["count_in_zone"])


@pytest.mark.parametrize("bad", [0, -1.34])
def test_a_non_positive_count_scale_is_refused(bad):
    with pytest.raises(ValueError):
        run.CameraSensor({**CAM, "count_scale": bad}, counter=ConstantCounter())


def test_console_reports_people_in_the_zone(tmp_path, capsys):
    video = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (640, 360))
    a, _ = frames()
    for i in range(25):
        writer.write(np.roll(a, 2 * i, axis=1))
    writer.release()
    cameras = tmp_path / "cameras.json"
    cameras.write_text(json.dumps({"cam_test": {**{k: v for k, v in CAM.items() if k not in ("name", "video")},
                                                "video": video.name}}), encoding="utf-8")
    sensor = run.CameraSensor(CAM, counter=ConstantCounter())

    # spike x2.5 from the second reading on: the console count must follow it, like the density
    run.main(["--camera", "cam_test", "--cameras", str(cameras), "--dry-run", "--fast",
              "--max-readings", "2", "--inject-spike-at", "0", "--spike-ramp", "2",
              "--out", str(tmp_path / "r.jsonl")], sensor=sensor)
    live_out = capsys.readouterr().out
    run.main(["--replay", str(tmp_path / "r.jsonl"), "--dry-run", "--fast", "--out", str(tmp_path / "again.jsonl")])
    replay_out = capsys.readouterr().out

    readings = [json.loads(line) for line in (tmp_path / "r.jsonl").read_text(encoding="utf-8").splitlines()]
    expected = measure(CAM)
    assert readings[0]["count"] == round(expected["count_in_zone"])   # zone_area_m2 null: count from the zone
    assert readings[1]["count"] == round(expected["count_in_zone"] * 2.5)
    for out in (live_out, replay_out):
        assert "in cadru" not in out
        for r in readings:                                           # the number printed is the one sent
            assert f": {r['count']} in zona, {r['density']:.2f}/m2" in out
