"""Touch diagnostic: log raw input events + reader state + gesture events.

Run:  .venv/bin/python diag_touch.py
Then follow the on-screen prompts. Logs to /tmp/touch_diag.log.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
from pi_dashboard.engine.input import (  # noqa: E402
    ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TRACKING_ID, ABS_X, ABS_Y,
    BTN_TOUCH, EV_ABS, EV_KEY, TouchReader, Gestures,
)

NAMES = {
    (EV_ABS, ABS_X): "ABS_X",
    (EV_ABS, ABS_Y): "ABS_Y",
    (EV_ABS, ABS_MT_POSITION_X): "MT_POS_X",
    (EV_ABS, ABS_MT_POSITION_Y): "MT_POS_Y",
    (EV_ABS, ABS_MT_TRACKING_ID): "MT_TRACK_ID",
    (EV_KEY, BTN_TOUCH): "BTN_TOUCH",
}

LOG = Path("/tmp/touch_diag.log")


def label(etype: int, code: int) -> str:
    return NAMES.get((etype, code), f"t{etype}/c{code:#x}")


def main() -> int:
    reader = TouchReader("/dev/input/event4")
    gestures = Gestures(reader)
    with LOG.open("w") as log:
        def out(msg: str) -> None:
            print(msg, flush=True)
            log.write(msg + "\n")
            log.flush()

        out(f"start {time.time():.2f} device=/dev/input/event4")
        out("STEP 1: press and HOLD for ~1s (long press), then release")
        deadline = time.time() + 45
        while time.time() < deadline:
            raw = reader.poll()
            for etype, code, value in raw:
                out(f"  RAW {label(etype, code)}={value}  "
                    f"(x={reader.x} y={reader.y} active={reader.active})")
            for g in gestures.poll():
                out(f"  GESTURE {g}")
            time.sleep(0.005)
        out(f"end {time.time():.2f} events_seen={reader.events_seen} "
            f"touches_seen={reader.touches_seen}")
    print("done — log at /tmp/touch_diag.log", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
