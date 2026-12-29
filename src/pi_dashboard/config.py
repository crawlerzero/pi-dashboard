"""Configuration for pi_dashboard.

Built-in defaults are overridden by a TOML config file (parsed with
stdlib ``tomllib``), located at:

    $PI_DASH_CONFIG                                  if set
    $XDG_CONFIG_HOME/pi_dashboard/config.toml        (default: ~/.config)

Machine-specific settings live in that file, which is outside this
repository; future secrets belong in a gitignored ``.env`` (see
``.env.example``).
"""

from __future__ import annotations

import dataclasses
import os
import re
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path


def config_path() -> Path:
    """Location of config.toml (PI_DASH_CONFIG > XDG_CONFIG_HOME > ~/.config)."""
    env = os.environ.get("PI_DASH_CONFIG")
    if env:
        return Path(env)
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "pi_dashboard" / "config.toml"


@dataclass(frozen=True)
class Config:
    """Runtime configuration.

    Defaults target a Raspberry Pi 4 with the official 7-inch display;
    override via config.toml. ``None`` for a path means auto-detect.
    """

    width: int = 800
    height: int = 480
    rotate_180: bool = True
    refresh_seconds: float = 2.0
    mounts: tuple[str, ...] = ("/", "/boot/firmware")
    #: Monospace TTF; None = auto-detect (DejaVu, then any *Mono*.ttf).
    font_path: str | None = None
    font_size: int = 13
    fb_path: str = "/dev/fb0"
    #: Touch device node; None = auto-detect (first multitouch event*).
    touch_path: str | None = None
    crt_preset: str = "subtle"
    #: Backlight level applied at startup; None leaves the boot value.
    brightness: int | None = None
    #: Hide the tty1 console cursor (it blinks over our frames).
    hide_cursor: bool = True


def load_config(path: Path | None = None) -> Config:
    """Load config.toml over the built-in defaults.

    A missing or invalid file yields the defaults; unknown keys are
    ignored so the file can carry notes.
    """
    cfg = Config()
    path = path or config_path()
    try:
        raw = tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return cfg
    known = {f.name for f in dataclasses.fields(Config)}
    updates = {k: v for k, v in raw.items() if k in known}
    if "mounts" in updates:  # TOML arrays parse as lists; keep the tuple type
        updates["mounts"] = tuple(updates["mounts"])
    return replace(cfg, **updates)


def save_settings(
    brightness: int | None = None,
    crt_preset: str | None = None,
    path: Path | None = None,
) -> bool:
    """Persist runtime settings in config.toml (line-replace or append).

    String values are quoted (TOML requires it); ints are written bare.
    """
    updates: list[tuple[str, object]] = []
    if brightness is not None:
        updates.append(("brightness", brightness))
    if crt_preset is not None:
        updates.append(("crt_preset", crt_preset))
    try:
        path = path or config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text() if path.exists() else ""
        for key, value in updates:
            if isinstance(value, str):
                line = f'{key} = "{value}"'
            else:
                line = f"{key} = {value}"
            if re.search(rf"^{key}\s*=", text, flags=re.M):
                text = re.sub(rf"^{key}\s*=.*$", line, text, flags=re.M)
            else:
                if text and not text.endswith("\n"):
                    text += "\n"
                text += line + "\n"
        path.write_text(text)
        return True
    except OSError:
        return False


def save_brightness(level: int, path: Path | None = None) -> bool:
    """Persist a brightness level in config.toml."""
    return save_settings(brightness=level, path=path)
