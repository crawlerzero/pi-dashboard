"""Memory panel: RAM and swap usage."""

from __future__ import annotations

from pi_dashboard.engine.layout import Ctx


def draw(ctx: Ctx, x: int, y: int, w: int, h: int, data: dict) -> None:
    """Draw the memory panel at (x, y) spanning w x h cells."""
    ctx.panel(x, y, w, h, "MEMORY")
    for i, (label, (frac, detail)) in enumerate(
        (("RAM", data["ram"]), ("Swap", data["swap"]))
    ):
        row = y + 2 + i * 3
        ctx.text(x + 2, row, label, "label")
        ctx.bar(x + 7, row, w - 16, frac)
        ctx.text(x + 2, row + 1, detail, "primary")
