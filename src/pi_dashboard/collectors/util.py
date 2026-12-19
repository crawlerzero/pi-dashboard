"""Shared formatting helpers for collectors."""

from __future__ import annotations


def human_size(num_bytes: float) -> str:
    """Format a byte count as a human-readable string."""
    value = float(num_bytes)
    for unit in ("B", "K", "M", "G"):
        if value < 1024.0:
            return f"{value:.0f}{unit}"
        value /= 1024.0
    return f"{value:.1f}T"
