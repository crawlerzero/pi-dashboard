"""Smoke tests for collectors against the real OS (no display needed)."""

from __future__ import annotations

from pi_dashboard.collectors.brightness import BrightnessCollector
from pi_dashboard.collectors.cpu import CpuCollector
from pi_dashboard.collectors.memory import MemoryCollector
from pi_dashboard.collectors.storage import StorageCollector
from pi_dashboard.collectors.system import SystemCollector


def test_system_collector():
    data = SystemCollector().collect()
    assert data["hostname"]
    assert data["now"]
    assert data["uptime"]
    assert len(data["load"]) == 3
    assert data["temp_c"] >= 0


def test_cpu_collector_shape():
    data = CpuCollector().collect()
    assert len(data["cores"]) == 4
    assert all(0.0 <= c <= 1.0 for c in data["cores"])


def test_memory_collector_shape():
    data = MemoryCollector().collect()
    assert 0.0 <= data["ram"][0] <= 1.0
    assert data["ram"][1]
    assert 0.0 <= data["swap"][0] <= 1.0


def test_storage_collector_skips_missing_mounts():
    data = StorageCollector(("/", "/definitely/not/a/mount")).collect()
    mounts = data["mounts"]
    assert [m[0] for m in mounts] == ["/"]
    assert 0.0 <= mounts[0][1] <= 1.0


def test_brightness_collector():
    data = BrightnessCollector().collect()
    assert "brightness" in data
    if BrightnessCollector().path is not None:
        assert 0 <= data["brightness"] <= 255
