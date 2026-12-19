"""pi-dash: SSH-side control and inspection for the pi dashboard.

Usage:
    pi-dash brightness [0-255]   get or set the backlight
    pi-dash metrics              print all dashboard metrics as JSON

The running app never caches the backlight level, so a level set here
shows up on the display at the next refresh.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from pi_dashboard.collectors.brightness import BrightnessCollector
from pi_dashboard.collectors.cpu import CpuCollector
from pi_dashboard.collectors.memory import MemoryCollector
from pi_dashboard.collectors.network import NetworkCollector
from pi_dashboard.collectors.storage import StorageCollector
from pi_dashboard.collectors.system import SystemCollector
from pi_dashboard.config import load_config, save_brightness
from pi_dashboard.state import evaluate


def _metrics() -> dict:
    """Collect all metrics; sleep 1 s so rate collectors get two samples."""
    cfg = load_config()
    cpu = CpuCollector()
    net = NetworkCollector()
    data: dict = {}
    for collector in (
        SystemCollector(),
        cpu,
        MemoryCollector(),
        StorageCollector(cfg.mounts),
        net,
        BrightnessCollector(),
    ):
        data.update(collector.collect())
    time.sleep(1.0)
    for collector in (cpu, net):
        data.update(collector.collect())
    data["alerts"] = evaluate(data)
    return data


def main(argv: list[str] | None = None) -> int:
    """Run the pi-dash CLI."""
    parser = argparse.ArgumentParser(
        prog="pi-dash",
        description="SSH-side control for the pi dashboard",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("brightness", help="get or set the backlight (0-255)")
    b.add_argument(
        "level", nargs="?", type=int,
        help="backlight level 0-255 (omit to read)",
    )
    sub.add_parser("metrics", help="print all dashboard metrics as JSON")
    args = parser.parse_args(argv)

    if args.cmd == "brightness":
        collector = BrightnessCollector()
        if args.level is None:
            print(collector.collect()["brightness"])
            return 0
        if not 0 <= args.level <= 255:
            print("level must be 0-255", file=sys.stderr)
            return 2
        if not collector.set(args.level):
            print("failed to write backlight (permissions?)", file=sys.stderr)
            return 1
        save_brightness(args.level)
        print(args.level)
        return 0

    print(json.dumps(_metrics(), indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
