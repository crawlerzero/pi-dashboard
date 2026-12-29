"""Tests for config loading and persistence."""

from __future__ import annotations

from pi_dashboard.config import Config, load_config, save_brightness, save_settings


def test_defaults_for_missing_file(tmp_path):
    cfg = load_config(tmp_path / "missing.toml")
    assert cfg == Config()
    assert cfg.crt_preset == "subtle"
    assert cfg.brightness is None
    assert cfg.font_path is None
    assert cfg.touch_path is None


def test_roundtrip(tmp_path):
    path = tmp_path / "config.toml"
    assert save_settings(brightness=63, crt_preset="full", path=path)
    cfg = load_config(path)
    assert cfg.brightness == 63
    assert cfg.crt_preset == "full"


def test_repeated_saves_do_not_duplicate_lines(tmp_path):
    path = tmp_path / "config.toml"
    save_settings(brightness=1, path=path)
    save_settings(brightness=2, crt_preset="off", path=path)
    save_settings(brightness=3, crt_preset="full", path=path)
    text = path.read_text()
    assert text.count("brightness =") == 1
    assert text.count("crt_preset =") == 1
    cfg = load_config(path)
    assert cfg.brightness == 3
    assert cfg.crt_preset == "full"


def test_string_values_are_quoted(tmp_path):
    # Regression: unquoted strings are invalid TOML and used to make the
    # whole file fail to parse (silently falling back to defaults).
    path = tmp_path / "config.toml"
    save_settings(crt_preset="subtle", path=path)
    assert 'crt_preset = "subtle"' in path.read_text()
    assert load_config(path).crt_preset == "subtle"


def test_invalid_toml_falls_back_to_defaults(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("crt_preset = subtle\n")  # unquoted: invalid TOML
    cfg = load_config(path)
    assert cfg.crt_preset == "subtle"  # default, not a crash


def test_unknown_keys_ignored(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('crt_preset = "full"\nnotes = "free-form text"\n')
    cfg = load_config(path)
    assert cfg.crt_preset == "full"


def test_save_brightness_wrapper(tmp_path):
    path = tmp_path / "config.toml"
    save_brightness(128, path=path)
    assert load_config(path).brightness == 128


def test_mounts_normalized_to_tuple(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('mounts = ["/", "/mnt/nas"]\n')
    cfg = load_config(path)
    assert cfg.mounts == ("/", "/mnt/nas")


def test_xdg_config_home_is_base_dir(tmp_path, monkeypatch):
    # XDG_CONFIG_HOME is the base dir (like ~/.config); the app dir
    # goes UNDER it. Regression: the system unit once set it to the
    # app dir, doubling the path.
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from pi_dashboard.config import config_path

    assert config_path() == tmp_path / "pi_dashboard" / "config.toml"


def test_pi_dash_config_override(tmp_path, monkeypatch):
    monkeypatch.setenv("PI_DASH_CONFIG", str(tmp_path / "custom.toml"))
    from pi_dashboard.config import config_path

    assert config_path() == tmp_path / "custom.toml"
