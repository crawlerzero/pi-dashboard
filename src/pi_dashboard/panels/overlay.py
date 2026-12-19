"""Control overlay: brightness slider + CRT preset (long-press to open).

Interactions (see PLAN.md section 7):
    drag anywhere      -> set brightness from the x coordinate
    tap inside panel   -> cycle the CRT preset (subtle -> full -> off)
    tap outside panel  -> close (persists the brightness level)
"""

from __future__ import annotations

from pi_dashboard.engine.layout import Ctx, fit

HINT = "drag: brightness   tap inside: CRT   tap outside: close"


def panel_rect(cols: int, rows: int) -> tuple[int, int, int, int]:
    """Centered overlay panel (x, y, w, h) in cells."""
    w, h = 62, 14
    return (cols - w) // 2, (rows - h) // 2, w, h


def draw(ctx: Ctx, level: int, crt_preset: str) -> None:
    """Draw the overlay on top of a dimmed scene."""
    x, y, w, _h = panel_rect(ctx.cols, ctx.rows)
    ctx.panel(x, y, w, _h, "CONTROLS")
    ctx.text(x + 3, y + 2, "BRIGHTNESS", "label")
    cells = 20
    ctx.bar(x + 3, y + 3, cells, level / 255, "bright")
    ctx.text(x + 3 + cells + 2, y + 3, f"{level}/255", "bright")
    ctx.text(x + 3, y + 5, f"CRT: {crt_preset}", "label")
    ctx.text(x + 3, y + 7, fit(HINT, w - 6), "dim")
