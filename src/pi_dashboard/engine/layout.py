"""Cell-grid layout primitives: palette, draw context, borders, bars."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageDraw

from pi_dashboard.engine.font import Font


@dataclass(frozen=True)
class Palette:
    """Named colors for one aesthetic theme.

    Hierarchy: bright (titles/header) > primary (values, bar fills) >
    label (measurement identifiers) > dim (structure: borders, hints).
    """

    bg: tuple[int, int, int]
    panel_bg: tuple[int, int, int]
    primary: tuple[int, int, int]
    label: tuple[int, int, int]
    dim: tuple[int, int, int]
    bright: tuple[int, int, int]
    warn: tuple[int, int, int]
    crit: tuple[int, int, int]


#: P1 green-phosphor palette (see PLAN.md section 4).
PHOSPHOR = Palette(
    bg=(0, 0, 0),
    panel_bg=(2, 18, 2),
    primary=(51, 255, 51),
    label=(51, 204, 51),
    dim=(26, 128, 26),
    bright=(170, 255, 170),
    warn=(204, 255, 0),
    crit=(255, 68, 68),
)

_SINGLE = dict(tl="┌", tm="─", tr="┐", ml="│", bl="└", bm="─", br="┘")
_DOUBLE = dict(tl="╔", tm="═", tr="╗", ml="║", bl="╚", bm="═", br="╝")


def _box_rows(w: int, h: int, double: bool) -> list[str]:
    """Return h strings of w box-drawing characters forming a rectangle."""
    c = _DOUBLE if double else _SINGLE
    top = c["tl"] + c["tm"] * (w - 2) + c["tr"]
    mid = c["ml"] + " " * (w - 2) + c["ml"]
    bot = c["bl"] + c["bm"] * (w - 2) + c["br"]
    return [top] + [mid] * (h - 2) + [bot]


def fit(text: str, width: int) -> str:
    """Truncate or pad *text* to exactly *width* cells."""
    if len(text) > width:
        return text[: width - 1] + "…"
    return text.ljust(width)


class Ctx:
    """Draw context binding a PIL image to the character-cell grid."""

    def __init__(self, img: Image.Image, font: Font, palette: Palette) -> None:
        self.img = img
        self.d = ImageDraw.Draw(img)
        self.font = font
        self.pal = palette
        self.cell_w = font.cell_w
        self.cell_h = font.cell_h
        self.cols = img.width // self.cell_w
        self.rows = img.height // self.cell_h

    def _xy(self, col: int, row: int) -> tuple[int, int]:
        return col * self.cell_w, row * self.cell_h

    def text(self, col: int, row: int, s: str, style: str = "primary") -> None:
        """Draw *s* starting at cell (col, row) in the given palette style."""
        x, y = self._xy(col, row)
        self.d.text((x, y), s, font=self.font.pil, fill=getattr(self.pal, style))

    def bar(
        self, col: int, row: int, cells: int, frac: float, style: str = "primary"
    ) -> None:
        """Draw a block-glyph bar of *cells* width filled to *frac*."""
        filled = int(round(cells * max(0.0, min(1.0, frac))))
        self.text(col, row, "█" * filled + "░" * (cells - filled), style)

    def border(self, col: int, row: int, w: int, h: int, double: bool = False) -> None:
        """Draw a box-drawing border at (col, row) spanning w x h cells."""
        for i, line in enumerate(_box_rows(w, h, double)):
            self.text(col, row + i, line, "dim")

    def panel(self, col: int, row: int, w: int, h: int, title: str) -> None:
        """Draw a panel border with a title embedded in the top edge."""
        self.border(col, row, w, h)
        self.text(col + 1, row, f" {title} ", "bright")
