"""Collector interface: pure OS readers with no side effects."""

from __future__ import annotations

from abc import ABC, abstractmethod


class Collector(ABC):
    """Collects one metric domain from /proc, /sys or statvfs."""

    @abstractmethod
    def collect(self) -> dict:
        """Return the current metric values as a plain dict.

        Implementations must not block for more than a few
        milliseconds and must not raise for transient conditions
        (missing files, busy devices) — return neutral values
        instead.
        """
