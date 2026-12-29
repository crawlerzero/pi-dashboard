"""Storage collector: per-mount usage via statvfs (shutil.disk_usage)."""

from __future__ import annotations

import os
import shutil

from pi_dashboard.collectors.base import Collector
from pi_dashboard.collectors.util import human_size


class StorageCollector(Collector):
    """Reports each configured mount as (name, fraction, 'used / total').

    A configured mount that is not currently mounted (e.g. a
    periodically powered-on external drive) is reported with
    ``fraction=None`` so the panel can show it as OFFLINE instead of
    dropping the row.
    """

    def __init__(self, mounts: tuple[str, ...] = ("/", "/boot/firmware")) -> None:
        self._mounts = mounts

    def collect(self) -> dict:
        mounts: list[tuple[str, float | None, str]] = []
        for mount in self._mounts:
            usage = self._usage(mount)
            if usage is None:
                mounts.append((mount, None, ""))
                continue
            frac = usage.used / usage.total if usage.total else 0.0
            detail = f"{human_size(usage.used)} / {human_size(usage.total)}"
            mounts.append((mount, frac, detail))
        return {"mounts": mounts}

    @staticmethod
    def _usage(mount: str) -> os.statvfs_result | None:
        """disk_usage of *mount* if it is a live mount point, else None.

        statvfs on an unmounted directory would silently report the
        underlying filesystem, so check ismount() first.
        """
        if not os.path.ismount(mount):
            return None
        try:
            return shutil.disk_usage(mount)
        except OSError:
            return None
