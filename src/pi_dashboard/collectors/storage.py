"""Storage collector: per-mount usage via statvfs (shutil.disk_usage)."""

from __future__ import annotations

import shutil

from pi_dashboard.collectors.base import Collector
from pi_dashboard.collectors.util import human_size


class StorageCollector(Collector):
    """Reports each configured mount as (name, fraction, 'used / total')."""

    def __init__(self, mounts: tuple[str, ...] = ("/", "/boot/firmware")) -> None:
        self._mounts = mounts

    def collect(self) -> dict:
        mounts: list[tuple[str, float, str]] = []
        for mount in self._mounts:
            try:
                usage = shutil.disk_usage(mount)
            except OSError:
                continue
            frac = usage.used / usage.total if usage.total else 0.0
            detail = f"{human_size(usage.used)} / {human_size(usage.total)}"
            mounts.append((mount, frac, detail))
        return {"mounts": mounts}
