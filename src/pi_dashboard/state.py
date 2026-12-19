"""App state: thresholds, alert evaluation, monitoring flag file."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path


def flag_path() -> Path:
    """Flag file location ($XDG_STATE_HOME > ~/.local/state)."""
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "state"
    return base / "pi_dashboard" / "alerts.json"


#: Flag file polled by external monitoring (see PLAN.md section 5).
FLAG_PATH = flag_path()


@dataclass(frozen=True)
class Thresholds:
    """Metric thresholds that raise alerts (M4: config-overridable)."""

    disk_warn: float = 0.8
    disk_crit: float = 0.9
    temp_warn: int = 70
    temp_crit: int = 80


def evaluate(data: dict, th: Thresholds | None = None) -> list[str]:
    """Return active alert strings for the given collected data."""
    th = th or Thresholds()
    alerts: list[str] = []
    for mount, frac, _detail in data.get("mounts", ()):
        if frac >= th.disk_crit:
            alerts.append(f"CRIT disk {mount} {frac * 100:.0f}%")
        elif frac >= th.disk_warn:
            alerts.append(f"WARN disk {mount} {frac * 100:.0f}%")
    temp = data.get("temp_c", 0)
    if temp >= th.temp_crit:
        alerts.append(f"CRIT temp {temp}C")
    elif temp >= th.temp_warn:
        alerts.append(f"WARN temp {temp}C")
    return alerts


class FlagFile:
    """Writes active alerts to a JSON file monitoring can poll.

    The file is rewritten only when the alert set changes and removed
    entirely when all alerts clear, so a non-empty ``alerts`` array is
    the monitoring contract.
    """

    def __init__(self, path: Path = FLAG_PATH) -> None:
        self._path = path
        self._last: list[str] | None = None

    def update(self, alerts: list[str]) -> None:
        """Sync the flag file with the current alert list."""
        if alerts == self._last:
            return
        self._last = alerts
        if alerts:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"ts": time.time(), "alerts": alerts}, indent=2))
            tmp.replace(self._path)
        elif self._path.exists():
            self._path.unlink()
