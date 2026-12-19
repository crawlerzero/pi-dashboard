"""Tests for alert evaluation and the monitoring flag file."""

from __future__ import annotations

import json

from pi_dashboard.state import FlagFile, evaluate


def test_disk_thresholds():
    data = {
        "mounts": [
            ("/", 0.75, "75G / 100G"),   # below the 0.8 warn threshold
            ("/a", 0.85, "85G / 100G"),  # warn
            ("/b", 0.95, "95G / 100G"),  # critical
        ]
    }
    alerts = evaluate(data)
    assert "WARN disk / 75%" not in alerts
    assert "WARN disk /a 85%" in alerts
    assert "CRIT disk /b 95%" in alerts


def test_disk_below_threshold():
    assert evaluate({"mounts": [("/", 0.5, "50G / 100G")]}) == []


def test_temp_thresholds():
    assert evaluate({"temp_c": 70}) == ["WARN temp 70C"]
    assert evaluate({"temp_c": 80}) == ["CRIT temp 80C"]
    assert evaluate({"temp_c": 69}) == []


def test_xdg_state_home_is_base_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    from pi_dashboard.state import flag_path

    assert flag_path() == tmp_path / "pi_dashboard" / "alerts.json"


def test_flag_file_lifecycle(tmp_path):
    path = tmp_path / "alerts.json"
    flag = FlagFile(path)

    flag.update(["CRIT disk / 95%"])
    payload = json.loads(path.read_text())
    assert payload["alerts"] == ["CRIT disk / 95%"]
    assert "ts" in payload

    # Same alerts again: no rewrite (mtime unchanged).
    first = path.stat().st_mtime_ns
    flag.update(["CRIT disk / 95%"])
    assert path.stat().st_mtime_ns == first

    flag.update([])
    assert not path.exists()

    # Clearing again is a no-op, not an error.
    flag.update([])
    assert not path.exists()
