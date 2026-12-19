"""Memory collector: RAM and swap usage from /proc/meminfo."""

from __future__ import annotations

from pathlib import Path

from pi_dashboard.collectors.base import Collector
from pi_dashboard.collectors.util import human_size


class MemoryCollector(Collector):
    """Reports RAM/swap as (fraction, 'used / total') pairs."""

    def collect(self) -> dict:
        info: dict[str, int] = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, rest = line.partition(":")
            parts = rest.strip().split()
            if parts:
                info[key.strip()] = int(parts[0])  # values are in kB
        mt = info.get("MemTotal", 0)
        ma = info.get("MemAvailable", 0)
        st = info.get("SwapTotal", 0)
        sf = info.get("SwapFree", 0)
        ram = (mt - ma) / mt if mt else 0.0
        swap = (st - sf) / st if st else 0.0
        # meminfo values are in kB; human_size expects bytes.
        return {
            "ram": (ram, f"{human_size((mt - ma) * 1024)} / {human_size(mt * 1024)}"),
            "swap": (swap, f"{human_size((st - sf) * 1024)} / {human_size(st * 1024)}"),
        }
