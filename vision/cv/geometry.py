"""Image <-> ground geometry for one fixed camera.

Points in cameras.json are normalized to the frame (x / width, y / height, both 0..1), so one
calibration works at any resolution: full video frame, density map (1/8) or optical-flow image.

Why a homography: the ground is (roughly) a plane, and 4 image points with known positions on
it fix the mapping pixel -> metres, perspective included (Drishti does the same per camera).
The alternative, one "pixels per metre" factor for the whole frame, is wrong by 2x between the
near and the far edge of an oblique view.
"""
import cv2
import numpy as np


def to_pixels(points_norm, width, height):
    """Normalized (x, y) points -> pixel coordinates at this resolution, float32 (N, 2)."""
    return np.float32(points_norm) * np.float32([width, height])


def homography(img_points_norm, ground_m, width, height):
    """3x3 matrix mapping pixels (at width x height) to ground metres, from 4 point pairs."""
    return cv2.getPerspectiveTransform(to_pixels(img_points_norm, width, height),
                                       np.float32(ground_m))


def to_ground(points_px, H):
    """Pixel points (N, 2) -> ground points in metres (N, 2)."""
    pts = np.asarray(points_px, dtype=np.float32).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(pts, H).reshape(-1, 2)


def polygon_area(points):
    """Shoelace formula; points (N, 2) in any unit -> area in that unit squared."""
    p = np.asarray(points, dtype=np.float64)
    x, y = p[:, 0], p[:, 1]
    return float(0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))))


def ground_area_m2(polygon_norm, H, width, height):
    """Real area of an image polygon, in m2, through the homography."""
    return polygon_area(to_ground(to_pixels(polygon_norm, width, height), H))


def polygon_weights(polygon_norm, shape_hw, supersample=4):
    """Fraction of each cell of a (h, w) grid that lies inside the polygon (float32, 0..1).

    Used to sum the density map only inside the zone. Partial cells count partially, which
    matters on a coarse grid like the 1/8 density map (80 x 45 cells for a 640 px frame).
    """
    h, w = shape_hw
    big = np.zeros((h * supersample, w * supersample), dtype=np.uint8)
    pts = np.int32(np.round(to_pixels(polygon_norm, w * supersample, h * supersample)))
    cv2.fillPoly(big, [pts], 1)
    return cv2.resize(big.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA)
