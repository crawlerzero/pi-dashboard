"""Brightness collector: panel backlight level via sysfs.

The backlight path is auto-detected so the code survives driver
renames. Writes come from the touch slider and the ``pi-dash`` CLI;
the running app never caches the level, so external writes (SSH) show
up on the next read.
"""

from __future__ import annotations

from pathlib import Path

from pi_dashboard.collectors.base import Collector


class BrightnessCollector(Collector):
    """Reads the current backlight level (0-255)."""

    def __init__(self) -> None:
        self.path: Path | None = self._detect()

    @staticmethod
    def _detect() -> Path | None:
        for path in sorted(Path("/sys/class/backlight").glob("*/brightness")):
            if path.exists():
                return path
        return None

    def collect(self) -> dict:
        if self.path is None:
            return {"brightness": 0}
        try:
            return {"brightness": int(self.path.read_text().strip())}
        except (OSError, ValueError):
            return {"brightness": 0}

    def set(self, level: int) -> bool:
        """Write a backlight level (0-255); True on success."""
        if self.path is None or not 0 <= level <= 255:
            return False
        try:
            self.path.write_text(f"{level}\n")
            return True
        except OSError:
            return False
