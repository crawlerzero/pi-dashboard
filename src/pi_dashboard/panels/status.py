"""Status strip: alerts and touch hint."""

from __future__ import annotations

from pi_dashboard.engine.layout import Ctx, fit

_HINT = "long-press for controls"


def draw(ctx: Ctx, x: int, y: int, w: int, _h: int, data: dict) -> None:
    """Draw the single-row status strip at (x, y)."""
    if data["alerts"]:
        ctx.text(x + 1, y, fit("  ".join(data["alerts"]), w - 2), "crit")
    else:
        ctx.text(x + 1, y, "STATUS  all systems nominal", "primary")
        ctx.text(x + w - len(_HINT) - 1, y, _HINT, "dim")
