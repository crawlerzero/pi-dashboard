"""Storage panel: per-mount usage bars with thresholds."""

from __future__ import annotations

from pi_dashboard.engine.layout import Ctx, fit


def _style(frac: float) -> str:
    if frac >= 0.9:
        return "crit"
    if frac >= 0.8:
        return "warn"
    return "primary"


def draw(ctx: Ctx, x: int, y: int, w: int, h: int, data: dict) -> None:
    """Draw the storage panel at (x, y) spanning w x h cells.

    Each mount gets a row (label, bar, percent, used/total). A mount
    with ``frac=None`` is configured but not mounted and is drawn as a
    dim OFFLINE placeholder so the layout stays stable.
    """
    ctx.panel(x, y, w, h, "STORAGE")
    # Mount rows sit at y+2, y+4, ... and must stay above the bottom
    # border (y+h-1): at most (h - 4) // 2 + 1 rows fit.
    max_rows = (h - 4) // 2 + 1
    for i, (mount, frac, detail) in enumerate(data["mounts"][:max_rows]):
        row = y + 2 + i * 2
        ctx.text(x + 2, row, fit(mount, 16), "label")
        if frac is None:
            ctx.text(x + 20, row, "OFFLINE", "dim")
            continue
        style = _style(frac)
        ctx.bar(x + 20, row, 12, frac, style)
        ctx.text(x + 34, row, f"{frac * 100:3.0f}%", style)
        ctx.text(x + 42, row, fit(detail, w - 44), "primary")
