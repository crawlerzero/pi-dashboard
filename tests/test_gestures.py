"""Tests for the gesture state machine (with a fake reader)."""

from __future__ import annotations

import time

from pi_dashboard.engine.input import Gestures


class FakeReader:
    """Mimics TouchReader state without an input device."""

    def __init__(self) -> None:
        self.x = 0
        self.y = 0
        self.active = False


def test_tap():
    reader = FakeReader()
    gestures = Gestures(reader)
    assert gestures.poll() == []

    reader.active = True
    reader.x, reader.y = 100, 100
    assert gestures.poll() == []

    reader.active = False
    assert gestures.poll() == [("tap", 100, 100)]


def test_long_press_and_no_tap_after():
    reader = FakeReader()
    gestures = Gestures(reader)

    reader.active = True
    reader.x, reader.y = 50, 50
    gestures.poll()

    time.sleep(Gestures.LONG_PRESS_S + 0.05)
    events = gestures.poll()
    assert ("long_press", 50, 50) in events

    reader.active = False
    assert gestures.poll() == []  # release after long-press is not a tap


def test_drag_and_no_tap_after():
    reader = FakeReader()
    gestures = Gestures(reader)

    reader.active = True
    reader.x, reader.y = 100, 100
    gestures.poll()

    reader.x = 200  # beyond MOVE_TOLERANCE_PX
    events = gestures.poll()
    assert ("drag", 200, 100) in events

    reader.active = False
    assert gestures.poll() == []  # release after drag is not a tap


def test_small_movement_is_not_a_drag():
    reader = FakeReader()
    gestures = Gestures(reader)

    reader.active = True
    reader.x, reader.y = 100, 100
    gestures.poll()

    reader.x = 100 + Gestures.MOVE_TOLERANCE_PX  # within tolerance
    assert gestures.poll() == []

    reader.active = False
    assert gestures.poll() == [("tap", 100, 100)]
