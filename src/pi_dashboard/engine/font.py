"""Monospace font with measured cell metrics.

The layout grid is derived from the font's actual advance width and
line height so any monospace TTF reflows cleanly at the native
800x480 resolution.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import ImageFont

#: Well-known DejaVu Sans Mono locations (Debian/Ubuntu, Fedora, Arch,
#: NixOS, manual installs).
_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
    "/usr/share/fonts/dejavu-sans-mono-fonts/DejaVuSansMono.ttf",
    "/usr/local/share/fonts/DejaVuSansMono.ttf",
)


def find_font() -> str | None:
    """Locate a monospace TTF: known DejaVu paths, then any *Mono*.ttf."""
    for path in _FONT_CANDIDATES:
        if Path(path).is_file():
            return path
    for path in sorted(Path("/usr/share/fonts").rglob("*Mono*.ttf")):
        if path.is_file():
            return str(path)
    return None


class Font:
    """A TTF font plus its character-cell metrics."""

    def __init__(self, path: str, size: int) -> None:
        self._font = ImageFont.truetype(path, size)
        self.cell_w = int(math.ceil(self._font.getlength("M")))
        ascent, descent = self._font.getmetrics()
        self.cell_h = ascent + descent

    @property
    def pil(self) -> ImageFont.FreeTypeFont:
        """The underlying PIL font object."""
        return self._font
