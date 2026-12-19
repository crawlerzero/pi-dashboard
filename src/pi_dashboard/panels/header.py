"""Header strip: hostname, clock, uptime, load, temperature, brightness."""

from __future__ import annotations

from pi_dashboard.engine.layout import Ctx, fit


def draw(ctx: Ctx, x: int, y: int, w: int, _h: int, data: dict) -> None:
    """Draw the single-row header at (x, y)."""
    load = data["load"]
    parts = [
        fit(data["hostname"], 12),
        data["now"],
        f'up {data["uptime"]}',
        f'load {load[0]:.2f} {load[1]:.2f} {load[2]:.2f}',
        f'{data["temp_c"]}C',
    ]
    line = "  |  ".join(parts)
    ctx.text(x + 1, y, fit(line, w - 16), "bright")
    level = max(0, min(8, round(data["brightness"] / 255 * 8)))
    ctx.text(x + w - 13, y, "BRT" + "█" * level + "░" * (8 - level), "dim")
