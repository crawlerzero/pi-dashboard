"""CPU collector: per-core utilisation from /proc/stat deltas."""

from __future__ import annotations

from pathlib import Path

from pi_dashboard.collectors.base import Collector

# /proc/stat fields after the name: user nice system idle iowait irq
# softirq steal (guest time is already included in user/system).
_FIELDS = 8


class CpuCollector(Collector):
    """Computes busy fraction per core between successive samples."""

    def __init__(self) -> None:
        self._prev: dict[str, tuple[int, ...]] | None = None

    def collect(self) -> dict:
        cur = self._read()
        names = [n for n in sorted(cur) if n != "cpu"]
        cores: list[float] = []
        if self._prev is not None:
            for name in names:
                prev = self._prev.get(name)
                if prev is None:
                    cores.append(0.0)
                    continue
                idle = (cur[name][3] + cur[name][4]) - (prev[3] + prev[4])
                total = sum(cur[name]) - sum(prev)
                cores.append(
                    max(0.0, min(1.0, 1.0 - idle / total)) if total > 0 else 0.0
                )
        else:
            cores = [0.0] * len(names)
        self._prev = cur
        return {"cores": tuple(cores)}

    @staticmethod
    def _read() -> dict[str, tuple[int, ...]]:
        samples: dict[str, tuple[int, ...]] = {}
        for line in Path("/proc/stat").read_text().splitlines():
            if not line.startswith("cpu"):
                continue
            fields = line.split()
            samples[fields[0]] = tuple(int(v) for v in fields[1 : 1 + _FIELDS])
        return samples
