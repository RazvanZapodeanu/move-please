"""Fake sensor: synthetic SensorReadings, so server/ and /ops can be integrated before the CV works.

  python -m vision.fake_sensor --zones stage_main,bar_main_1 --spike stage_main@60
  python -m vision.fake_sensor --dry-run --fast --spike stage_main@60     # no server, no waiting

Each zone gets a steady density with noise (seed 42 + zone index); --spike ZONE@SECONDS adds a
wave (+3/m2 over 60 s) that many seconds after the start. A local TierEngine prints every alert,
so you can see the tier change even without the server.
"""
import argparse
import time

from vision import synthetic as syn
from vision.sensor_out import (DEFAULT_OUT, DEFAULT_STATE_URL, DEFAULT_URL, SensorSink,
                               SimClock, make_reading)
from vision.tiers import TIER_LEVEL, TierEngine


def parse_spike(text):
    zone, _, at = text.rpartition("@")
    if not zone:
        raise argparse.ArgumentTypeError(f"expected ZONE@SECONDS, got {text!r}")
    return zone, float(at)


def build_series(zones, duration, every, base, noise, spikes, delta, ramp_s):
    """Elapsed times (s) and {zone: density array}."""
    series = {}
    elapsed = None
    for i, zone in enumerate(zones):
        elapsed, density = syn.flat(duration, dt=every, base=base, noise=noise, seed=42 + i)
        for spike_zone, at in spikes:
            if spike_zone == zone:
                density = syn.add_ramp(elapsed, density, at, ramp_s, delta)
        series[zone] = density
    return elapsed, series


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="python -m vision.fake_sensor", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--zones", default="stage_main,bar_main_1", help="comma-separated zone ids")
    p.add_argument("--every", type=float, default=2.0, help="seconds between readings")
    p.add_argument("--duration", type=float, default=600.0, help="seconds to run")
    p.add_argument("--base", type=float, default=1.5, help="steady density, people/m2")
    p.add_argument("--noise", type=float, default=0.1, help="noise std, people/m2")
    p.add_argument("--spike", type=parse_spike, action="append", default=[],
                   metavar="ZONE@SECONDS", help="add a wave in ZONE, SECONDS after the start")
    p.add_argument("--spike-delta", type=float, default=3.0, help="wave height, people/m2")
    p.add_argument("--spike-ramp", type=float, default=60.0, help="wave rise time, s")
    p.add_argument("--speed-var", type=float, default=0.001, help="velocity variance, m2/s2")
    p.add_argument("--area", type=float, default=1000.0, help="zone area for count, m2")
    p.add_argument("--source", default="cv", help="stands in for the CV module by default")
    p.add_argument("--url", default=DEFAULT_URL)
    p.add_argument("--state-url", default=DEFAULT_STATE_URL, help="ts = State.t when the server is up")
    p.add_argument("--t0", type=float, default=0.0, help="ts of the first reading without a server")
    p.add_argument("--out", default=str(DEFAULT_OUT), help="JSON Lines fallback file")
    p.add_argument("--dry-run", action="store_true", help="never POST; file + local tiers only")
    p.add_argument("--fast", action="store_true", help="do not wait between readings")
    p.add_argument("--quiet", action="store_true", help="do not print readings on stdout")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    zones = [z.strip() for z in args.zones.split(",") if z.strip()]
    elapsed_s, series = build_series(zones, args.duration, args.every, args.base, args.noise,
                                     args.spike, args.spike_delta, args.spike_ramp)
    sink = SensorSink(url=None if args.dry_run else args.url, out_path=args.out, echo=not args.quiet)
    clock = SimClock(state_url=None if args.dry_run else args.state_url, t0=args.t0)
    engine = TierEngine()
    first_warning = {}
    start = time.monotonic()

    for i, elapsed in enumerate(elapsed_s):
        if not args.fast:
            time.sleep(max(0.0, start + elapsed - time.monotonic()))
        ts = clock.ts(elapsed)
        for zone in zones:
            reading = make_reading(zone, ts, series[zone][i], speed_var=args.speed_var,
                                   area_m2=args.area, source=args.source)
            sink.send(reading)
            tier, alert = engine.update(reading, now_real=elapsed)  # planned timeline, also with --fast
            if alert:
                print(f"[{elapsed:5.0f} s] {zone}: {alert['tier'].upper()} ({alert['reason']})", flush=True)
            if TIER_LEVEL[tier] >= TIER_LEVEL["warning"] and zone not in first_warning:
                first_warning[zone] = float(elapsed)

    print(f"done: {sink.posted} posted, {sink.written} written to {args.out}")
    for zone, at in args.spike:
        hit = first_warning.get(zone)
        print(f"  spike {zone}@{at:.0f} s -> " +
              (f"warning after {hit - at:.0f} s" if hit is not None else "no warning"))
    return {"first_warning": first_warning, "posted": sink.posted, "written": sink.written}


if __name__ == "__main__":
    main()
