"""CV end to end with the real model and clip (slow: ~1 s per reading on CPU).

    ..\\.venv\\Scripts\\python.exe -m pytest vision/ -m slow -v
Skipped when the LWCC weights or the clip (Pexels 15544657, cam_square) are not on this laptop.
"""
import json
from pathlib import Path

import pytest

from vision.run import load_camera
from vision.sensor_out import validate_reading

pytestmark = pytest.mark.slow

WEIGHTS = Path("/.lwcc/weights/DM-Count_SHA.pth")   # lwcc keeps them at the drive root
CAM = load_camera("cam_square")

needs_weights = pytest.mark.skipif(not WEIGHTS.exists(), reason="LWCC weights not downloaded")
needs_clip = pytest.mark.skipif(not Path(CAM["video"]).exists(), reason="test clip not on this laptop")


@needs_weights
@needs_clip
def test_counter_counts_people_on_a_frame_of_the_clip():
    # The first frame of the Pexels clip (its source is in vision/README.md); it replaced a test
    # image whose source was not written down anywhere.
    import cv2
    from vision.cv.counter import CrowdCounter
    ok, frame = cv2.VideoCapture(CAM["video"]).read()
    assert ok
    dmap = CrowdCounter().density_map(frame)
    assert dmap.ndim == 2 and dmap.min() >= 0
    assert 300 < dmap.sum() < 3000          # DM-Count (SHA) counts ~590 on this frame


@needs_weights
@needs_clip
def test_run_writes_valid_readings(tmp_path):
    from vision import run
    out = tmp_path / "r.jsonl"
    summary = run.main(["--dry-run", "--fast", "--quiet", "--max-readings", "3", "--out", str(out)])
    readings = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert summary["readings"] == 3 and len(readings) == 3
    assert all(validate_reading(r) == [] for r in readings)
    assert [r["ts"] for r in readings] == [0, 2, 4]
    for r in readings:
        assert r["source"] == "cv" and r["zone_id"] == CAM["zone_id"]
        assert 0.5 < r["density"] < 4 and r["speed_var"] > 0


@needs_weights
@needs_clip
def test_injected_spike_on_the_clip_gives_warning_within_30s(tmp_path):
    # CRITERIA.md #6, on the real clip: 12 calm readings for the baseline, then the wave
    from vision import run
    summary = run.main(["--dry-run", "--fast", "--quiet", "--max-readings", "25",
                        "--inject-spike-at", "24", "--out", str(tmp_path / "r.jsonl")])
    assert summary["first_warning"] is not None
    assert 0 <= summary["first_warning"] - 24 <= 30
