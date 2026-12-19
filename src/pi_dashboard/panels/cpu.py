"""CPU panel: per-core utilisation bars."""

from __future__ import annotations

from pi_dashboard.engine.layout import Ctx


def draw(ctx: Ctx, x: int, y: int, w: int, h: int, data: dict) -> None:
    """Draw the CPU panel at (x, y) spanning w x h cells."""
    ctx.panel(x, y, w, h, "CPU")
    for i, frac in enumerate(data["cores"]):
        row = y + 2 + i * 2
        ctx.text(x + 2, row, f"c{i}", "label")
        ctx.bar(x + 5, row, w - 12, frac)
        ctx.text(x + w - 6, row, f"{frac * 100:3.0f}%", "primary")
