"""Spec for vision/cv/geometry.py and vision/cv/flow.py on synthetic inputs (no model, fast)."""
import cv2
import numpy as np
import pytest

from vision.calibrate import normalize
from vision.cv import geometry as geo
from vision.cv.flow import (crowd_pressure, farneback, ground_velocity, speed_variance,
                            to_gray_small)

# a 200 x 100 px frame whose full extent is a 10 m x 5 m patch of ground (20 px per metre)
W, H = 200, 100
FULL = [[0, 0], [1, 0], [1, 1], [0, 1]]
GROUND = [[0, 0], [10, 0], [10, 5], [0, 5]]


def test_homography_maps_calibration_points():
    Hm = geo.homography(FULL, GROUND, W, H)
    assert np.allclose(geo.to_ground([[0, 0], [200, 0], [200, 100], [0, 100]], Hm), GROUND, atol=1e-4)
    assert np.allclose(geo.to_ground([[100, 50]], Hm), [[5, 2.5]], atol=1e-4)


def test_ground_area_is_resolution_independent():
    for w, h in [(W, H), (W * 4, H * 4)]:
        Hm = geo.homography(FULL, GROUND, w, h)
        assert geo.ground_area_m2(FULL, Hm, w, h) == pytest.approx(50.0)
        assert geo.ground_area_m2([[0, 0], [0.5, 0], [0.5, 1], [0, 1]], Hm, w, h) == pytest.approx(25.0)


def test_ground_area_with_perspective():
    # trapezoid in the image (far edge narrower) that is a 10 x 20 m rectangle on the ground
    img = [[0.1, 1.0], [0.9, 1.0], [0.7, 0.0], [0.3, 0.0]]
    Hm = geo.homography(img, [[0, 0], [10, 0], [10, 20], [0, 20]], W, H)
    assert geo.ground_area_m2(img, Hm, W, H) == pytest.approx(200.0, rel=1e-4)


def test_polygon_weights():
    assert geo.polygon_weights(FULL, (45, 80)).sum() == pytest.approx(45 * 80, rel=0.02)
    left_half = geo.polygon_weights([[0, 0], [0.5, 0], [0.5, 1], [0, 1]], (45, 80))
    assert left_half.sum() == pytest.approx(45 * 40, rel=0.03)
    assert left_half[:, -10:].sum() == 0


def test_ground_velocity_in_metres_per_second():
    Hm = geo.homography(FULL, GROUND, W, H)          # 20 px per metre
    flow = np.zeros((H, W, 2), np.float32)
    flow[..., 0] = 4.0                                # 4 px to the right in 0.2 s
    vx, vy = ground_velocity(flow, Hm, dt=0.2)
    assert np.allclose(vx, 1.0, atol=1e-3) and np.allclose(vy, 0.0, atol=1e-3)   # 0.2 m / 0.2 s


def test_speed_variance_uniform_flow_is_zero():
    ones = np.ones((H, W), np.float32)
    assert speed_variance(np.full((H, W), 1.2, np.float32), np.zeros((H, W), np.float32), ones) \
        == pytest.approx(0.0, abs=1e-6)


def test_speed_variance_turbulence_is_high():
    # narrow streams (8 px) pushed alternately left and right at 1 m/s: turbulence everywhere
    cols = np.arange(W)
    stripes = np.where((cols // 8) % 2 == 0, 1.0, -1.0).astype(np.float32) * np.ones((H, 1), np.float32)
    ones = np.ones((H, W), np.float32)
    turbulent = speed_variance(stripes, np.zeros_like(stripes), ones)
    # two halves in opposite directions: friction only along the one border between them
    halves = np.where(cols < W // 2, 1.0, -1.0).astype(np.float32) * np.ones((H, 1), np.float32)
    one_border = speed_variance(halves, np.zeros_like(halves), ones)
    assert turbulent > 0.5
    assert 0 < one_border < turbulent / 5


def test_speed_variance_ignores_motion_outside_the_zone():
    rng = np.random.default_rng(42)
    vx = rng.normal(0, 2, (H, W)).astype(np.float32)
    vx[:, : W // 2] = 0.5                               # calm inside the zone
    zone = np.zeros((H, W), np.float32)
    zone[:, : W // 2 - 20] = 1.0                        # zone = left part, away from the chaos
    assert speed_variance(vx, np.zeros_like(vx), zone) == pytest.approx(0.0, abs=1e-3)


def test_speed_variance_empty_zone():
    z = np.zeros((H, W), np.float32)
    assert speed_variance(z, z, z) == 0.0


def test_crowd_pressure():
    assert crowd_pressure(1.33, 0.0012) == pytest.approx(0.0016, rel=1e-2)   # contract example


def test_farneback_measures_a_shift():
    rng = np.random.default_rng(42)
    tex = cv2.GaussianBlur((rng.random((120, 160)) * 255).astype(np.uint8), (0, 0), 2)
    shifted = np.roll(tex, 3, axis=1)                   # everything moves 3 px to the right
    flow = farneback(tex, shifted)
    assert np.median(flow[20:-20, 20:-20, 0]) == pytest.approx(3.0, abs=0.3)
    assert abs(np.median(flow[20:-20, 20:-20, 1])) < 0.3


def test_to_gray_small():
    g = to_gray_small(np.zeros((1440, 2562, 3), np.uint8), long_side=480)
    assert g.shape == (270, 480) and g.ndim == 2


def test_calibrate_normalize():
    assert normalize([(640, 360), (0, 720)], 1280, 720) == [[0.5, 0.5], [0.0, 1.0]]
