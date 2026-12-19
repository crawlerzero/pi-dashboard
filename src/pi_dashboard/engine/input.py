"""Touch input: raw ``struct input_event`` reader (linux/input.h).

The ft5x06 controller on the 7-inch display exposes both the
multitouch protocol (``ABS_MT_*``) and a single-pointer mirror
(``ABS_X``/``ABS_Y`` + ``BTN_TOUCH``); both are handled. On 64-bit
Linux ``struct input_event`` is 24 bytes: ``struct timeval`` (two
8-byte fields) + ``__u16 type`` + ``__u16 code`` + ``__s32 value``.
"""

from __future__ import annotations

import math
import os
import struct
import time
from pathlib import Path

# linux/input.h (input-event-codes.h)
EV_SYN = 0x00
EV_KEY = 0x01
EV_ABS = 0x03
ABS_X = 0x00
ABS_Y = 0x01
ABS_MT_POSITION_X = 0x35
ABS_MT_POSITION_Y = 0x36
ABS_MT_TRACKING_ID = 0x39
BTN_TOUCH = 0x145

_EVENT = struct.Struct("<qqHHi")  # sec, usec, type, code, value

def find_touch_device() -> str | None:
    """Return the first /dev/input/event* node advertising multitouch.

    Uses the kernel's sysfs capability masks (no ioctl needed, so it
    works on any Python build): a node qualifies if it reports
    ``EV_ABS`` and ``ABS_MT_POSITION_X`` (input protocol B, the
    standard for modern touch panels). ``/sys/class/input/inputN``
    maps to ``/dev/input/eventN``.
    """
    for sysdir in sorted(
        Path("/sys/class/input").glob("input*"),
        key=lambda p: int(p.name[5:] or 0),
    ):
        try:
            ev = int((sysdir / "capabilities" / "ev").read_text(), 16)
            abs_caps = int((sysdir / "capabilities" / "abs").read_text(), 16)
        except (OSError, ValueError):
            continue
        if ev & (1 << EV_ABS) and abs_caps & (1 << ABS_MT_POSITION_X):
            return f"/dev/input/event{sysdir.name[5:]}"
    return None


class TouchReader:
    """Non-blocking reader for one /dev/input/eventN node."""

    def __init__(self, path: str) -> None:
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        self.x = 0
        self.y = 0
        self.active = False
        self.events_seen = 0
        self.touches_seen = 0
        self.first_touch_at: float | None = None

    def close(self) -> None:
        """Close the input device node."""
        os.close(self.fd)

    def poll(self) -> list[tuple[int, int, int]]:
        """Read all pending events; return (type, code, value) tuples."""
        try:
            buf = os.read(self.fd, 4096)
        except BlockingIOError:
            return []
        events: list[tuple[int, int, int]] = []
        for _sec, _usec, etype, code, value in _EVENT.iter_unpack(buf):
            events.append((etype, code, value))
            self._handle(etype, code, value)
        return events

    def _handle(self, etype: int, code: int, value: int) -> None:
        self.events_seen += 1
        if etype == EV_ABS:
            if code in (ABS_X, ABS_MT_POSITION_X):
                self.x = value
            elif code in (ABS_Y, ABS_MT_POSITION_Y):
                self.y = value
            elif code == ABS_MT_TRACKING_ID:
                self._set_active(value >= 0)
        elif etype == EV_KEY and code == BTN_TOUCH:
            self._set_active(value != 0)

    def _set_active(self, active: bool) -> None:
        if active and not self.active:
            self.touches_seen += 1
            if self.first_touch_at is None:
                self.first_touch_at = time.monotonic()
        self.active = active


class Gestures:
    """Derive tap / long-press / drag events from :class:`TouchReader`.

    Events are ``(kind, x, y)`` tuples with kind ``"tap"``,
    ``"long_press"`` or ``"drag"``. Call :meth:`TouchReader.poll` first
    each frame, then :meth:`poll` here.
    """

    LONG_PRESS_S = 0.6
    TAP_MAX_S = 0.3
    MOVE_TOLERANCE_PX = 24

    def __init__(self, reader: TouchReader) -> None:
        self._reader = reader
        self._down_at: float | None = None
        self._down_pos: tuple[int, int] = (0, 0)
        self._moved = False
        self._long_fired = False

    def poll(self) -> list[tuple[str, int, int]]:
        """Advance gesture state; return events since the last poll."""
        events: list[tuple[str, int, int]] = []
        now = time.monotonic()
        x, y = self._reader.x, self._reader.y
        if self._reader.active:
            if self._down_at is None:
                self._down_at = now
                self._down_pos = (x, y)
                self._moved = False
                self._long_fired = False
            elif (not self._moved
                  and self._distance(x, y) > self.MOVE_TOLERANCE_PX):
                self._moved = True
            if self._moved:
                events.append(("drag", x, y))
            elif (not self._long_fired
                  and now - self._down_at >= self.LONG_PRESS_S):
                self._long_fired = True
                events.append(("long_press", x, y))
        elif self._down_at is not None:
            held = now - self._down_at
            if not self._moved and not self._long_fired and held <= self.TAP_MAX_S:
                events.append(("tap", self._down_pos[0], self._down_pos[1]))
            self._down_at = None
        return events

    def _distance(self, x: int, y: int) -> float:
        return math.hypot(x - self._down_pos[0], y - self._down_pos[1])
