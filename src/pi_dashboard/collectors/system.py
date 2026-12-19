"""System collector: hostname, clock, uptime, load average, CPU temp."""

from __future__ import annotations

import socket
import time
from pathlib import Path

from pi_dashboard.collectors.base import Collector


class SystemCollector(Collector):
    """Reads /proc/uptime, /proc/loadavg and the thermal zone."""

    def collect(self) -> dict:
        uptime = float(Path("/proc/uptime").read_text().split()[0])
        days, rem = divmod(int(uptime), 86400)
        hours, rem = divmod(rem, 3600)
        minutes, seconds = divmod(rem, 60)
        load = tuple(
            float(x) for x in Path("/proc/loadavg").read_text().split()[:3]
        )
        return {
            "hostname": socket.gethostname(),
            "now": time.strftime("%Y-%m-%d %H:%M:%S"),
            "uptime": f"{days}d {hours:02d}:{minutes:02d}:{seconds:02d}",
            "load": load,
            "temp_c": self._temp_c(),
        }

    @staticmethod
    def _temp_c() -> int:
        """Read the first available thermal zone in whole degrees C."""
        for path in sorted(Path("/sys/class/thermal").glob("thermal_zone*/temp")):
            try:
                return int(path.read_text().strip()) // 1000
            except (OSError, ValueError):
                continue
        return 0
