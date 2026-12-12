"""Live CV sensor: video -> people per m2 in the zone + crowd pressure -> SensorReading every ~2 s.

  python -m vision.run --camera cam_square                       # POST /api/sensor, else stdout + file
  python -m vision.run --camera cam_square --dry-run --inject-spike-at 30
  python -m vision.run --camera cam_square --dry-run --fast --max-readings 20 --show

Demo without the model (the readings were recorded once from the clip, see vision/replays/):
  python -m vision.run --replay vision/replays/cam_square_spike.jsonl          # to the server
  python -m vision.run --replay vision/replays/cam_square_calm.jsonl --loop
Recording them again:
  python -m vision.run --dry-run --fast --max-readings 60 --inject-spike-at 20 \
      --record vision/replays/cam_square_spike.jsonl --out <some temp file>

Privacy: frames live only in memory; nothing is saved, no face detection, nobody is identified.
Only counts and velocity statistics leave this process (and, with --record, into a file).
"""
import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np

from vision.cv import geometry as geo
from vision.cv.flow import crowd_pressure, farneback, ground_velocity, speed_variance, to_gray_small
from vision.sensor_out import (DEFAULT_OUT, DEFAULT_STATE_URL, DEFAULT_URL, MAX_DENSITY,
                               SensorSink, SimClock, make_reading, validate_reading)
from vision.tiers import TIER_LEVEL, TierEngine

CAMERAS = Path(__file__).resolve().parent / "cameras.json"
FLOW_GAP_S = 0.2   # flow between frames 0.2 s apart: at 50-60 fps consecutive frames barely move
# Demo spike: seconds from x1 to x2.5. Measured on cam_square (count_scale 1.34) with the calm recording,
# spike starts 14..32 s: 105 s shows all four tiers for 8 of 10 starts (60 s skips advisory; 120-150 s
# often do too), warning always within 16 s. Spike at 20 s: advisory 30 s, warning 32 s, critical 50 s.
SPIKE_RAMP_S = 105.0


def load_camera(name, path=CAMERAS):
    """Camera config from cameras.json; the video path is resolved relative to that file."""
    path = Path(path)
    cams = json.loads(path.read_text(encoding="utf-8"))
    if name not in cams:
        raise SystemExit(f"unknown camera {name!r}; known: {', '.join(cams)}")
    cam = dict(cams[name], name=name)
    cam["video"] = str((path.parent / cam["video"]).resolve())
    return cam


class VideoLoop:
    """Reads a clip in a loop. grab() skips frames without converting them; nothing is written."""

    def __init__(self, path):
        self.path = str(path)
        self._open()

    def _open(self):
        self.cap = cv2.VideoCapture(self.path)
        if not self.cap.isOpened():
            raise SystemExit(f"cannot open video {self.path}")
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 25.0
        self.n = getattr(self, "n", None) or int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 10**9
        self.pos = 0

    def frame_at(self, index):
        index %= self.n
        if index < self.pos:
            self.cap.release()
            self._open()
        while self.pos < index:
            if not self.cap.grab():
                break
            self.pos += 1
        ok, frame = self.cap.read()
        if not ok:  # the header over-estimated the length: learn the real one and loop
            self.n = max(self.pos, 1)
            self.cap.release()
            self._open()
            ok, frame = self.cap.read()
            if not ok:
                raise SystemExit(f"cannot read frames from {self.path}")
        self.pos += 1
        return frame


class CameraSensor:
    """One fixed camera watching one zone: measure(frame, frame 0.2 s later) -> numbers."""

    def __init__(self, cam, counter=None):
        self.cam = cam
        # per-camera correction of the model's count, from a manual count on this camera's view
        # (cam_square: DM-Count SHA at 640 px counts ~25% low, see the note in cameras.json)
        self.count_scale = float(cam.get("count_scale", 1.0))
        if self.count_scale <= 0:
            raise ValueError(f"count_scale must be > 0, got {self.count_scale}")
        if counter is None:
            from vision.cv.counter import CrowdCounter
            counter = CrowdCounter(cam.get("model", "DM-Count"), cam.get("weights", "SHA"),
                                   cam.get("long_side", 640))
        self.counter = counter
        self._weights = {}

    def _zone_weights(self, shape):
        if shape not in self._weights:
            self._weights[shape] = geo.polygon_weights(self.cam["polygon"], shape)
        return self._weights[shape]

    def _homography(self, width, height):
        return geo.homography(self.cam["ground_img"], self.cam["ground_m"], width, height)

    def measure(self, frame_a, frame_b, dt):
        h, w = frame_a.shape[:2]
        area_m2 = geo.ground_area_m2(self.cam["polygon"], self._homography(w, h), w, h)

        dmap = self.counter.density_map(frame_a)
        count = float((dmap * self._zone_weights(dmap.shape)).sum()) * self.count_scale
        density = count / area_m2

        g0, g1 = to_gray_small(frame_a), to_gray_small(frame_b)
        vx, vy = ground_velocity(farneback(g0, g1), self._homography(g0.shape[1], g0.shape[0]), dt)
        var = speed_variance(vx, vy, self._zone_weights(g0.shape))
        return {"count_in_zone": count, "area_m2": area_m2, "density": density,
                "speed_var": var, "pressure": crowd_pressure(density, var)}


def spike_factor(elapsed, at, factor, ramp_s):
    """Demo injection: density x1 before `at`, rising linearly to x`factor` over ramp_s."""
    if at is None:
        return 1.0
    return 1.0 + (factor - 1.0) * float(np.clip((elapsed - at) / max(ramp_s, 1e-9), 0.0, 1.0))


def draw(frame, cam, text):
    """Preview for --show only (never saved)."""
    h, w = frame.shape[:2]
    f = 960 / max(h, w)
    view = cv2.resize(frame, (int(w * f), int(h * f)))
    pts = np.int32(geo.to_pixels(cam["polygon"], view.shape[1], view.shape[0]))
    cv2.polylines(view, [pts], True, (0, 255, 255), 2)
    cv2.rectangle(view, (0, 0), (view.shape[1], 28), (0, 0, 0), -1)
    cv2.putText(view, text, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    return view


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="python -m vision.run", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--camera", default="cam_square")
    p.add_argument("--cameras", default=str(CAMERAS), help="camera config file")
    p.add_argument("--video", help="override the camera's video file")
    p.add_argument("--every", type=float, default=2.0, help="seconds between readings")
    p.add_argument("--max-readings", type=int, default=0, help="stop after N readings (0 = never)")
    p.add_argument("--inject-spike-at", type=float, help="demo: density wave after this many seconds")
    p.add_argument("--spike-factor", type=float, default=2.5, help="demo: density multiplier at the top")
    p.add_argument("--spike-ramp", type=float, default=SPIKE_RAMP_S, help="demo: seconds to reach the top")
    p.add_argument("--url", default=DEFAULT_URL)
    p.add_argument("--state-url", default=DEFAULT_STATE_URL, help="ts = State.t when the server is up")
    p.add_argument("--t0", type=float, default=0.0, help="ts of the first reading without a server")
    p.add_argument("--out", default=str(DEFAULT_OUT), help="JSON Lines fallback file")
    p.add_argument("--dry-run", action="store_true", help="never POST; file + local tiers only")
    p.add_argument("--fast", action="store_true", help="do not wait: process the clip as fast as possible")
    p.add_argument("--quiet", action="store_true", help="print only alerts and the summary")
    p.add_argument("--show", action="store_true", help="preview window with the zone (q = quit)")
    p.add_argument("--record", help="also save every reading to this JSON Lines file (overwritten), "
                                    "plus <name>.meta.json with the spike settings: input for --replay")
    p.add_argument("--replay", help="send the readings of a --record file instead of running the CV: "
                                    "no model, no video, the same numbers on every demo run")
    p.add_argument("--loop", action="store_true", help="with --replay: start the file again at its end")
    args = p.parse_args(argv)
    if args.replay and args.inject_spike_at is not None:
        p.error("--replay plays the spike that was recorded; --inject-spike-at is for live runs")
    if args.replay and (args.record or args.show):
        p.error("--replay cannot be combined with --record or --show")
    if args.loop and not args.replay:
        p.error("--loop only makes sense with --replay")
    return args


def meta_path(path):
    """cam_square_spike.jsonl -> cam_square_spike.meta.json"""
    path = Path(path)
    return path.with_name(path.stem + ".meta.json")


class Recorder:
    """--record: each reading as built, with ts = second of the clip (the server's clock is not kept:
    a replay asks the server for a fresh one), plus the settings that produced the file."""

    def __init__(self, path, meta):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        meta_path(self.path).write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8", newline="\n")
        self._file = self.path.open("w", encoding="utf-8", newline="\n")

    def write(self, reading, t_clip):
        self._file.write(json.dumps(dict(reading, ts=t_clip)) + "\n")
        self._file.flush()

    def close(self):
        self._file.close()


def load_replay(path):
    """Readings of a --record file (each one checked against the contract) and its meta, if any."""
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"no replay file {path}")
    readings = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not readings:
        raise SystemExit(f"no readings in {path}")
    for n, r in enumerate(readings, 1):
        problems = validate_reading(r)
        if problems:
            raise SystemExit(f"{path} line {n} is not a valid SensorReading: {problems}")
    ts = [r["ts"] for r in readings]
    if any(b <= a for a, b in zip(ts, ts[1:])):
        raise SystemExit(f"{path}: ts must go up from one line to the next")
    meta = meta_path(path)
    return readings, (json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {})


class Reporter:
    """Console line per reading, alerts, and the summary; the same for live runs and replays."""

    def __init__(self, args, spike_at):
        self.args, self.spike_at = args, spike_at
        self.first_warning, self.last, self.count = None, None, 0

    def reading(self, elapsed, reading, tier, alert, k, status, seconds):
        # the count is the one sent to the server, spike included, so it moves with the density
        line = (f"[{elapsed:5.0f} s] {reading['zone_id']}: {reading['count']} in zona, "
                f"{reading['density']:.2f}/m2, var {reading['speed_var']:.4f}, P {reading['pressure']:.4f}, "
                f"{tier}{f' (spike x{k:.2f})' if k > 1 else ''} -> {status}, {seconds:.1f} s")
        if not self.args.quiet:
            print(line, flush=True)
        if alert:
            print(f"[{elapsed:5.0f} s] ALERTA {alert['tier'].upper()} {reading['zone_id']}: {alert['reason']}",
                  flush=True)
        if TIER_LEVEL[tier] >= TIER_LEVEL["warning"] and self.first_warning is None:
            self.first_warning = elapsed
        self.last = reading
        self.count += 1
        return line

    def summary(self, sink, what="readings"):
        msg = f"done: {self.count} {what}, {sink.posted} posted, {sink.written} written to {self.args.out}"
        if self.spike_at is not None:
            msg += (f"; spike @{self.spike_at:.0f} s -> " +
                    (f"warning after {self.first_warning - self.spike_at:.0f} s"
                     if self.first_warning is not None else "no warning"))
        print(msg)
        return {"readings": self.count, "first_warning": self.first_warning, "posted": sink.posted,
                "written": sink.written, "last": self.last}


def make_sink_and_clock(args):
    sink = SensorSink(url=None if args.dry_run else args.url, out_path=args.out, echo=not args.quiet)
    clock = SimClock(state_url=None if args.dry_run else args.state_url, t0=args.t0)
    return sink, clock


def wait_until(start, elapsed, fast):
    if not fast:
        time.sleep(max(0.0, start + elapsed - time.monotonic()))


def run_live(args, sensor=None):
    cam = load_camera(args.camera, args.cameras)
    video = VideoLoop(args.video or cam["video"])
    sensor = sensor or CameraSensor(cam)
    sink, clock = make_sink_and_clock(args)
    engine = TierEngine()
    report = Reporter(args, args.inject_spike_at)
    recorder = None
    if args.record:
        recorder = Recorder(args.record, {
            "camera": cam["name"], "zone_id": cam["zone_id"], "video": Path(video.path).name,
            "every": args.every, "count_scale": cam.get("count_scale", 1.0),
            "spike_at": args.inject_spike_at, "spike_factor": args.spike_factor,
            "spike_ramp": args.spike_ramp})

    gap = max(1, round(FLOW_GAP_S * video.fps))
    dt = gap / video.fps
    i, start = 0, time.monotonic()
    try:
        while not args.max_readings or i < args.max_readings:
            elapsed = i * args.every
            wait_until(start, elapsed, args.fast)
            t_work = time.monotonic()

            idx = round(elapsed * video.fps) % video.n
            if idx + gap >= video.n:            # keep both frames of the pair inside the clip
                idx = max(0, video.n - 1 - gap)
            frame_a = video.frame_at(idx)
            frame_b = video.frame_at(idx + gap)
            m = sensor.measure(frame_a, frame_b, dt)

            k = spike_factor(elapsed, args.inject_spike_at, args.spike_factor, args.spike_ramp)
            density = min(m["density"] * k, MAX_DENSITY - 0.01)
            zone_area = cam.get("zone_area_m2")
            count = density * zone_area if zone_area else m["count_in_zone"] * k
            reading = make_reading(cam["zone_id"], clock.ts(elapsed), density, speed_var=m["speed_var"],
                                   count=count, source="cv", confidence=cam.get("confidence", 0.8))
            status = sink.send(reading)
            tier, alert = engine.update(reading, now_real=elapsed)  # planned timeline, also with --fast
            if recorder:
                recorder.write(reading, elapsed)
            line = report.reading(elapsed, reading, tier, alert, k, status, time.monotonic() - t_work)
            if args.show:
                cv2.imshow("vision", draw(frame_a, cam, line))
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
            i += 1
    finally:
        if recorder:
            recorder.close()
        if args.show:
            cv2.destroyAllWindows()
    return report.summary(sink)


def run_replay(args):
    """The readings of a --record file, at their recorded pace, to the server (or the file).

    No model and no video: a busy or hot laptop cannot slow the demo down, and every run sends the
    same numbers. Only ts changes: State.t when the server is up, so the server sees a fresh evening.
    """
    readings, meta = load_replay(args.replay)
    sink, clock = make_sink_and_clock(args)
    engine = TierEngine()
    report = Reporter(args, meta.get("spike_at"))
    every = float(meta.get("every", args.every))
    t_first = readings[0]["ts"]
    period = readings[-1]["ts"] - t_first + every     # one pass through the file, in seconds

    i, start = 0, time.monotonic()
    while not args.max_readings or i < args.max_readings:
        lap, j = divmod(i, len(readings))
        if lap and not args.loop:
            break
        t_clip = readings[j]["ts"] - t_first
        elapsed = lap * period + t_clip
        wait_until(start, elapsed, args.fast)
        reading = dict(readings[j], ts=clock.ts(elapsed))
        status = sink.send(reading)
        tier, alert = engine.update(reading, now_real=elapsed)
        k = spike_factor(t_clip, meta.get("spike_at"), meta.get("spike_factor", 1.0), meta.get("spike_ramp", 1.0))
        report.reading(elapsed, reading, tier, alert, k, status, 0.0)
        i += 1
    return report.summary(sink, "replayed readings")


def main(argv=None, sensor=None):
    args = parse_args(argv)
    return run_replay(args) if args.replay else run_live(args, sensor)


if __name__ == "__main__":
    main()
