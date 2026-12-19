"""Tests for formatting helpers."""

from __future__ import annotations

from pi_dashboard.collectors.util import human_size


def test_human_size():
    assert human_size(0) == "0B"
    assert human_size(512) == "512B"
    assert human_size(1024) == "1K"
    assert human_size(10 * 1024**2) == "10M"
    assert human_size(5 * 1024**3) == "5G"
    assert human_size(int(1.5 * 1024**4)) == "1.5T"
