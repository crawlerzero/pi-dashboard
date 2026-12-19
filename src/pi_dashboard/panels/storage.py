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
    """Draw the storage panel at (x, y) spanning w x h cells."""
    ctx.panel(x, y, w, h, "STORAGE")
    for i, (mount, frac, detail) in enumerate(data["mounts"]):
        row = y + 2 + i * 2
        style = _style(frac)
        ctx.text(x + 2, row, fit(mount, 16), "label")
        ctx.bar(x + 20, row, 12, frac, style)
        ctx.text(x + 34, row, f"{frac * 100:3.0f}%", style)
        ctx.text(x + 42, row, fit(detail, w - 44), "primary")
