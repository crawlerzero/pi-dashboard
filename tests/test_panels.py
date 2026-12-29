"""Panel rendering smoke tests (no display needed)."""

from __future__ import annotations

import pytest
from PIL import Image

from pi_dashboard.engine.font import Font, find_font
from pi_dashboard.engine.layout import PHOSPHOR, Ctx
from pi_dashboard.panels import storage


@pytest.fixture()
def ctx():
    path = find_font()
    if path is None:
        pytest.skip("no monospace font available")
    img = Image.new("RGB", (800, 480))
    return Ctx(img, Font(path, 13), PHOSPHOR)


def test_storage_panel_offline_row(ctx):
    data = {
        "mounts": [
            ("/", 0.5, "5G / 10G"),
            ("/boot/firmware", 0.15, "75M / 504M"),
            ("/mnt/nas", None, ""),
        ]
    }
    storage.draw(ctx, 1, 14, 98, 8, data)  # must not raise


def test_storage_panel_caps_rows_to_border(ctx):
    """More mounts than rows must not paint over the bottom border."""
    empty_img = Image.new("RGB", (800, 480))
    empty_ctx = Ctx(empty_img, ctx.font, PHOSPHOR)
    storage.draw(empty_ctx, 1, 14, 98, 8, {"mounts": []})
    row_y = 21 * ctx.cell_h  # bottom border row (y=14, h=8)
    border_empty = [empty_img.getpixel((x, row_y)) for x in range(8, 792)]

    data = {"mounts": [(f"/m{i}", 0.5, "1G / 2G") for i in range(10)]}
    storage.draw(ctx, 1, 14, 98, 8, data)
    border_full = [ctx.img.getpixel((x, row_y)) for x in range(8, 792)]
    assert border_full == border_empty
