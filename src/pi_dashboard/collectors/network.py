"""Network collector: interface address and up/down rates.

Rates come from /proc/net/dev byte counters between samples; the
address is read with the SIOCGIFADDR ioctl (no subprocess).
"""

from __future__ import annotations

import fcntl
import socket
import struct
import time
from pathlib import Path

from pi_dashboard.collectors.base import Collector

_SIOCGIFADDR = 0x8915


class NetworkCollector(Collector):
    """Tracks the first active non-loopback interface."""

    def __init__(self) -> None:
        self._prev: dict[str, tuple[int, int, float]] | None = None

    def collect(self) -> dict:
        cur = self._read()
        iface = self._pick(cur)
        down = up = 0.0
        if self._prev is not None and iface in self._prev:
            prx, ptx, pt = self._prev[iface]
            rx, tx = cur[iface]
            dt = time.monotonic() - pt
            if dt > 0:
                down = max(0.0, (rx - prx) / dt)
                up = max(0.0, (tx - ptx) / dt)
        now = time.monotonic()
        self._prev = {name: (rx, tx, now) for name, (rx, tx) in cur.items()}
        return {"iface": (iface, self._local_ip(iface)), "net": (down, up)}

    @staticmethod
    def _read() -> dict[str, tuple[int, int]]:
        samples: dict[str, tuple[int, int]] = {}
        for line in Path("/proc/net/dev").read_text().splitlines()[2:]:
            name, _, rest = line.partition(":")
            if not _:
                continue
            fields = rest.split()
            if len(fields) >= 9:
                samples[name.strip()] = (int(fields[0]), int(fields[8]))
        return samples

    @staticmethod
    def _pick(cur: dict[str, tuple[int, int]]) -> str:
        for name in cur:
            if name != "lo" and cur[name][0] > 0:
                return name
        for name in cur:
            if name != "lo":
                return name
        return "lo"

    @staticmethod
    def _local_ip(iface: str) -> str:
        """Get the IPv4 address of *iface* via ioctl; '?' if unavailable."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            packed = fcntl.ioctl(
                sock.fileno(), _SIOCGIFADDR, struct.pack("256s", iface.encode())
            )
            return socket.inet_ntoa(packed[20:24])
        except OSError:
            return "?"
        finally:
            sock.close()
