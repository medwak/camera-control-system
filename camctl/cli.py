from __future__ import annotations

import argparse
import json
import sys
import time

from .drivers.base import CameraError
from .manager import CameraManager
from .motion import MotionDetector
from .patrol import Patrol, PatrolStep
from .recorder import Recorder, snapshot
from .server import serve

DEFAULT_CONFIG = "cameras.json"


def _mgr(args) -> CameraManager:
    return CameraManager.from_config(args.config, args.presets)


def cmd_list(args):
    for c in _mgr(args).list():
        print(f"{c['id']:<12} {c['driver']:<10} {c['width']}x{c['height']}@{c['fps']:.0f}fps  PTZ={'yes' if c['has_ptz'] else 'no'}  {c['name']}")


def cmd_status(args):
    m = _mgr(args)
    cam = m.get(args.camera)
    print(json.dumps({"info": cam.info().to_dict(), "settings": cam.settings.to_dict(),
                      "ptz": cam.get_position().to_dict()}, indent=2))


def cmd_snapshot(args):
    print(snapshot(_mgr(args).get(args.camera), args.out))


def cmd_record(args):
    print(Recorder(_mgr(args).get(args.camera), args.out).record(args.seconds))


def cmd_ptz(args):
    m = _mgr(args)
    if args.home:
        pos = m.home(args.camera)
    elif args.relative:
        pos = m.move_relative(args.camera, args.pan or 0, args.tilt or 0, args.zoom or 0)
    else:
        pos = m.move_to(args.camera, args.pan, args.tilt, args.zoom)
    print(json.dumps(pos.to_dict()))


def cmd_set(args):
    changes = {}
    for kv in args.values:
        k, _, v = kv.partition("=")
        changes[k] = (v.lower() == "true") if v.lower() in ("true", "false") else float(v)
    print(json.dumps(_mgr(args).set_settings(args.camera, **changes).to_dict(), indent=2))


def cmd_preset(args):
    m = _mgr(args)
    if args.action == "save":
        m.save_preset(args.camera, args.name)
    elif args.action == "goto":
        print(json.dumps(m.goto_preset(args.camera, args.name).to_dict()))
    elif args.action == "delete":
        m.presets.delete(args.camera, args.name)
    else:
        print("\n".join(m.presets.list(args.camera)) or "(no presets)")


def cmd_patrol(args):
    m = _mgr(args)
    steps = [PatrolStep(n, args.dwell) for n in args.presets_list]
    p = Patrol(m.get(args.camera), m.presets, steps, loops=args.loops,
               on_arrive=lambda s, i: print(f"loop {i + 1}: at '{s.preset}'"))
    p.run()


def cmd_monitor(args):
    m = _mgr(args)
    cam, det = m.get(args.camera), MotionDetector()
    rec_dir = args.out
    end = time.time() + args.seconds if args.seconds else None
    print("monitoring for motion (Ctrl+C to stop)")
    try:
        while end is None or time.time() < end:
            frame = cam.grab()
            res = det.update(frame)
            if res.detected:
                from .recorder import snapshot as snap
                print(f"motion score={res.score:.3f} bbox={res.bbox} -> {snap(cam, rec_dir)}")
                time.sleep(args.cooldown)
            elif not cam.fps() or cam.name != "simulated":
                time.sleep(1.0 / (cam.fps() or 15))
    except KeyboardInterrupt:
        pass


def cmd_serve(args):
    serve(_mgr(args), args.host, args.port)


def cmd_init(args):
    cfg = {"cameras": [
        {"id": "sim0", "driver": "simulated", "options": {"display_name": "Simulated PTZ", "realtime": False}},
        {"id": "usb0", "driver": "opencv", "options": {"source": 0, "display_name": "USB webcam"}, "_disabled": True},
    ]}
    cfg["cameras"] = [c for c in cfg["cameras"] if not c.pop("_disabled", False)]
    with open(args.config, "w") as f:
        json.dump(cfg, f, indent=2)
    print(f"wrote {args.config}")


def build_parser():
    p = argparse.ArgumentParser(prog="camctl", description="Camera control system")
    p.add_argument("-c", "--config", default=DEFAULT_CONFIG)
    p.add_argument("--presets", default="presets.json")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="write a sample config").set_defaults(fn=cmd_init)
    sub.add_parser("list", help="list cameras").set_defaults(fn=cmd_list)

    s = sub.add_parser("status"); s.add_argument("camera"); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("snapshot"); s.add_argument("camera"); s.add_argument("-o", "--out", default="captures"); s.set_defaults(fn=cmd_snapshot)
    s = sub.add_parser("record"); s.add_argument("camera"); s.add_argument("seconds", type=float); s.add_argument("-o", "--out", default="recordings"); s.set_defaults(fn=cmd_record)

    s = sub.add_parser("ptz", help="pan/tilt/zoom")
    s.add_argument("camera"); s.add_argument("--pan", type=float); s.add_argument("--tilt", type=float)
    s.add_argument("--zoom", type=float); s.add_argument("--relative", action="store_true"); s.add_argument("--home", action="store_true")
    s.set_defaults(fn=cmd_ptz)

    s = sub.add_parser("set", help="image settings, e.g. brightness=0.6 gain=10 autofocus=false")
    s.add_argument("camera"); s.add_argument("values", nargs="+"); s.set_defaults(fn=cmd_set)

    s = sub.add_parser("preset"); s.add_argument("camera"); s.add_argument("action", choices=["save", "goto", "delete", "list"])
    s.add_argument("name", nargs="?"); s.set_defaults(fn=cmd_preset)

    s = sub.add_parser("patrol"); s.add_argument("camera"); s.add_argument("presets_list", nargs="+", metavar="preset")
    s.add_argument("--dwell", type=float, default=5.0); s.add_argument("--loops", type=int, default=1); s.set_defaults(fn=cmd_patrol)

    s = sub.add_parser("monitor", help="motion detection; saves snapshots on motion")
    s.add_argument("camera"); s.add_argument("--seconds", type=float, default=0); s.add_argument("--cooldown", type=float, default=2.0)
    s.add_argument("-o", "--out", default="motion"); s.set_defaults(fn=cmd_monitor)

    s = sub.add_parser("serve", help="REST API + web control page")
    s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8080); s.set_defaults(fn=cmd_serve)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        args.fn(args)
    except (CameraError, KeyError, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
