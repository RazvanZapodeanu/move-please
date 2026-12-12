"""Crowd motion from video: optical flow -> ground velocities -> velocity variance -> pressure.

Helbing et al.: crowd pressure P = density * Var(V), where Var(V) is the local variance of the
velocities. Turbulence (people pushed in different directions) raises it even when the
density does not change, and it rose minutes before the Hajj 2006 disaster.

Why Farneback (dense optical flow, OpenCV): a velocity for every pixel, no tracking of people
(nobody is identified), runs on CPU on a small grey image. The alternative, tracking detected
people, needs a detector that fails in dense crowds, exactly where pressure matters.
"""
import cv2
import numpy as np


def to_gray_small(bgr, long_side=480):
    """Grey image with its long side = long_side px (flow does not need more)."""
    h, w = bgr.shape[:2]
    f = long_side / max(h, w)
    small = cv2.resize(bgr, (int(round(w * f)), int(round(h * f))), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)


def farneback(prev_gray, gray):
    """Dense flow (h, w, 2): pixel displacement of each pixel from prev_gray to gray."""
    return cv2.calcOpticalFlowFarneback(prev_gray, gray, None, pyr_scale=0.5, levels=3,
                                        winsize=15, iterations=3, poly_n=5, poly_sigma=1.2,
                                        flags=0)


def ground_velocity(flow, H, dt):
    """Per-pixel ground velocity in m/s: map p and p + flow through H, divide by dt.

    Exact under the homography, so a step near the camera and a step far away
    both come out in metres.
    """
    h, w = flow.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    p0 = np.stack([xs, ys], axis=-1).reshape(-1, 1, 2)
    p1 = p0 + flow.reshape(-1, 1, 2).astype(np.float32)
    v = (cv2.perspectiveTransform(p1, H) - cv2.perspectiveTransform(p0, H)) / dt
    v = v.reshape(h, w, 2)
    return v[..., 0], v[..., 1]


def speed_variance(vx, vy, weights, sigma_px=6.0):
    """Helbing's Var(V) over the zone, in m2/s2.

    For each pixel: |V - local mean of V|^2, local mean = Gaussian over ~sigma_px, then the
    weighted average over the zone (weights = polygon_weights at this resolution).
    Subtracting the LOCAL mean is the point: a crowd walking together in one direction
    (a procession) has low variance; people pushed in different directions have high variance.
    The local mean ignores pixels outside the zone (normalized convolution).
    """
    weights = weights.astype(np.float32)
    total = float(weights.sum())
    if total <= 0:
        return 0.0
    blur = lambda a: cv2.GaussianBlur(a, (0, 0), sigma_px)  # noqa: E731
    w_local = np.maximum(blur(weights), 1e-6)
    mx = blur(vx * weights) / w_local
    my = blur(vy * weights) / w_local
    residual = (vx - mx) ** 2 + (vy - my) ** 2
    return float((residual * weights).sum() / total)


def crowd_pressure(density, speed_var):
    """Helbing's crowd pressure: density (people/m2) * velocity variance (m2/s2) -> 1/s2."""
    return float(density) * float(speed_var)
