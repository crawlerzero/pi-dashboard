"""Network panel: interface, address, up/down rates."""

from __future__ import annotations

from pi_dashboard.engine.layout import Ctx


def _rate(bps: float) -> str:
    """Format a byte rate as a human-readable string."""
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if bps < 1024.0:
            return f"{bps:6.1f} {unit}"
        bps /= 1024.0
    return f"{bps:6.1f} TB/s"


def draw(ctx: Ctx, x: int, y: int, w: int, h: int, data: dict) -> None:
    """Draw the network panel at (x, y) spanning w x h cells."""
    ctx.panel(x, y, w, h, "NETWORK")
    iface, addr = data["iface"]
    ctx.text(x + 2, y + 2, f"{iface}  {addr}", "primary")
    down, up = data["net"]
    ctx.text(x + 2, y + 5, "▼ " + _rate(down), "primary")
    ctx.text(x + 2, y + 7, "▲ " + _rate(up), "primary")
