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


def test_storage_collector_offline_mount():
    """A configured mount that is not mounted is reported, not skipped."""
    data = StorageCollector(("/", "/definitely/not/a/mount")).collect()
    mounts = data["mounts"]
    assert [m[0] for m in mounts] == ["/", "/definitely/not/a/mount"]
    assert 0.0 <= mounts[0][1] <= 1.0
    assert mounts[1][1] is None
    assert mounts[1][2] == ""


def test_storage_collector_mounted(monkeypatch):
    class _Usage:
        used = 50
        total = 100

    monkeypatch.setattr(
        "pi_dashboard.collectors.storage.os.path.ismount", lambda p: True
    )
    monkeypatch.setattr(
        "pi_dashboard.collectors.storage.shutil.disk_usage", lambda p: _Usage()
    )
    data = StorageCollector(("/x",)).collect()
    assert data["mounts"] == [("/x", 0.5, "50B / 100B")]


def test_storage_collector_unmounted_dir_not_reported_as_root(monkeypatch):
    """statvfs on an unmounted dir reports the underlying fs; ismount()
    must gate it so the row shows OFFLINE, not root's usage."""
    monkeypatch.setattr(
        "pi_dashboard.collectors.storage.os.path.ismount", lambda p: p == "/"
    )
    data = StorageCollector(("/definitely/not/a/mount",)).collect()
    assert data["mounts"] == [("/definitely/not/a/mount", None, "")]


def test_brightness_collector():
    data = BrightnessCollector().collect()
    assert "brightness" in data
    if BrightnessCollector().path is not None:
        assert 0 <= data["brightness"] <= 255
