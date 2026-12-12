"""Click points on a video frame and get them normalized, ready for cameras.json.

  python -m vision.calibrate --video ..\\crowd_vids\\clip.mp4 [--at 2] [--camera cam_square]

Left click = add a point, z = undo, Enter = print the points and quit, Esc = quit.
Use it twice: once for the zone "polygon", once for the 4 "ground_img" points (a rectangle on
the ground, in order, whose size in metres you know or estimate -> "ground_m").
--camera draws that camera's current polygon (yellow) and ground points (magenta) for reference.
The frame is only shown, never saved.
"""
import argparse
import json

import cv2
import numpy as np

from vision.cv.geometry import to_pixels

MAX_W = 1280


def normalize(points_px, width, height):
    return [[round(x / width, 3), round(y / height, 3)] for x, y in points_px]


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m vision.calibrate", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--video", help="video file (default: the camera's)")
    p.add_argument("--at", type=float, default=2.0, help="second of the clip to show")
    p.add_argument("--camera", help="draw this camera's current calibration")
    args = p.parse_args(argv)

    cam = None
    if args.camera:
        from vision.run import load_camera
        cam = load_camera(args.camera)
    video = args.video or (cam and cam["video"])
    if not video:
        raise SystemExit("give --video or --camera")

    cap = cv2.VideoCapture(video)
    cap.set(cv2.CAP_PROP_POS_MSEC, args.at * 1000)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise SystemExit(f"cannot read {video}")
    f = min(1.0, MAX_W / frame.shape[1])
    base = cv2.resize(frame, None, fx=f, fy=f)
    h, w = base.shape[:2]
    if cam:
        cv2.polylines(base, [np.int32(to_pixels(cam["polygon"], w, h))], True, (0, 255, 255), 2)
        cv2.polylines(base, [np.int32(to_pixels(cam["ground_img"], w, h))], True, (255, 0, 255), 2)

    points = []

    def on_mouse(event, x, y, *_):
        if event == cv2.EVENT_LBUTTONDOWN:
            points.append((x, y))

    cv2.namedWindow("calibrate")
    cv2.setMouseCallback("calibrate", on_mouse)
    while True:
        view = base.copy()
        for q in points:
            cv2.circle(view, q, 4, (0, 255, 0), -1)
        if len(points) > 1:
            cv2.polylines(view, [np.int32(points)], True, (0, 255, 0), 1)
        cv2.imshow("calibrate", view)
        key = cv2.waitKey(30) & 0xFF
        if key == ord("z") and points:
            points.pop()
        elif key in (13, 10):
            print(json.dumps(normalize(points, w, h)))
            break
        elif key == 27:
            break
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
