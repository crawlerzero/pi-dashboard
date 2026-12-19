"""Application entry point: render loop for the phosphor HUD.

Touch: long-press opens the control overlay (brightness slider + CRT
preset), tap on the status strip dismisses alerts. Runs as a systemd
service on the kiosk display (see install.sh); logs to the journal.
"""

from __future__ import annotations

import argparse
import dataclasses
import logging
import sys
import time

import numpy as np
from PIL import Image

from pi_dashboard import __version__
from pi_dashboard.collectors.brightness import BrightnessCollector
from pi_dashboard.collectors.cpu import CpuCollector
from pi_dashboard.collectors.memory import MemoryCollector
from pi_dashboard.collectors.network import NetworkCollector
from pi_dashboard.collectors.storage import StorageCollector
from pi_dashboard.collectors.system import SystemCollector
from pi_dashboard.config import Config, load_config, save_settings
from pi_dashboard.engine.console import hide_console_cursor
from pi_dashboard.engine.crt import CrtPipeline
from pi_dashboard.engine.display import Framebuffer
from pi_dashboard.engine.font import Font, find_font
from pi_dashboard.engine.input import Gestures, TouchReader, find_touch_device
from pi_dashboard.engine.layout import PHOSPHOR, Ctx
from pi_dashboard.panels import cpu, header, memory, network, overlay, status, storage
from pi_dashboard.state import FlagFile, evaluate

#: Grid row of the status strip (see _draw_scene).
_STATUS_ROW = 23
_PRESET_ORDER = ("subtle", "full", "off")

#: Logs to stderr, which systemd captures into the journal.
log = logging.getLogger("pi_dashboard")


class DataHub:
    """Runs all collectors on the refresh interval and merges their dicts."""

    def __init__(self, cfg: Config) -> None:
        self._refresh = cfg.refresh_seconds
        self._collectors = [
            SystemCollector(),
            CpuCollector(),
            MemoryCollector(),
            StorageCollector(cfg.mounts),
            NetworkCollector(),
            BrightnessCollector(),
        ]
        self._flag = FlagFile()
        self._next = 0.0
        self._data: dict = {}
        self._last_alerts: list[str] = []

    @property
    def next_tick(self) -> float:
        """Monotonic time of the next collection (for loop pacing)."""
        return self._next

    def update(self, now: float) -> dict:
        """Return the current data, re-collecting on the refresh tick."""
        if now < self._next and self._data:
            return self._data
        self._next = now + self._refresh
        data: dict = {}
        for collector in self._collectors:
            data.update(collector.collect())
        data["alerts"] = evaluate(data)
        self._flag.update(data["alerts"])
        if data["alerts"] != self._last_alerts:
            if data["alerts"]:
                log.warning("alerts: %s", "; ".join(data["alerts"]))
            else:
                log.info("all alerts cleared")
            self._last_alerts = list(data["alerts"])
        self._data = data
        return data


def _draw_scene(ctx: Ctx, data: dict) -> None:
    """Lay out all panels on the cell grid."""
    cols, rows = ctx.cols, ctx.rows
    ctx.border(0, 0, cols, rows, double=True)
    header.draw(ctx, 0, 1, cols, 1, data)
    ctx.text(0, 2, "─" * cols, "dim")
    pw = (cols - 4) // 3
    top, ph = 3, 10
    cpu.draw(ctx, 1, top, pw, ph, data)
    memory.draw(ctx, 1 + pw + 1, top, pw, ph, data)
    network.draw(ctx, 1 + 2 * (pw + 1), top, pw, ph, data)
    ctx.text(0, top + ph, "─" * cols, "dim")
    storage.draw(ctx, 1, top + ph + 1, cols - 2, 8, data)
    ctx.text(0, top + ph + 9, "─" * cols, "dim")
    status.draw(ctx, 0, top + ph + 10, cols, 1, data)


def _cycle_preset(preset: str) -> str:
    return _PRESET_ORDER[(_PRESET_ORDER.index(preset) + 1) % len(_PRESET_ORDER)]


def main(argv: list[str] | None = None) -> int:
    """Run the dashboard render loop."""
    parser = argparse.ArgumentParser(description="pi-dashboard HUD")
    parser.add_argument(
        "--duration", type=float, default=0.0,
        help="stop after N seconds (0 = run forever)",
    )
    parser.add_argument(
        "--crt", default=None, choices=("off", "subtle", "full"),
        help="override the CRT post-FX preset from config",
    )
    parser.add_argument(
        "--no-rotate", action="store_true",
        help="disable the 180-degree pre-rotation",
    )
    parser.add_argument(
        "--fps", type=float, default=0.0,
        help="continuous render rate; 0 (default) renders on demand only "
             "(on each data tick), which keeps CPU near zero",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr
    )

    cfg = load_config()
    if args.crt is not None:
        cfg = dataclasses.replace(cfg, crt_preset=args.crt)
    if args.no_rotate:
        cfg = dataclasses.replace(cfg, rotate_180=False)

    bri = BrightnessCollector()
    if cfg.brightness is not None:
        if bri.set(cfg.brightness):
            log.info("applied persisted brightness %d", cfg.brightness)
        else:
            log.warning("could not apply persisted brightness %d", cfg.brightness)
    if cfg.hide_cursor and not hide_console_cursor():
        log.warning(
            "could not hide tty1 console cursor (needs root; harmless if "
            "getty@tty1 is masked)"
        )

    font_path = cfg.font_path or find_font()
    if font_path is None:
        log.error("no monospace TTF found; set font_path in config.toml")
        return 1
    touch_path = cfg.touch_path or find_touch_device()
    if touch_path is None:
        log.warning("no multitouch device found; running without touch")

    hub = DataHub(cfg)
    fb = Framebuffer(cfg.fb_path, rotate_180=cfg.rotate_180)
    if (fb.width, fb.height) != (cfg.width, cfg.height):
        log.warning(
            "framebuffer is %dx%d, expected %dx%d",
            fb.width, fb.height, cfg.width, cfg.height,
        )
    log.info(
        "pi-dashboard %s: fb %dx%d rotate=%s touch=%s font=%s crt=%s refresh=%.1fs",
        __version__, fb.width, fb.height, cfg.rotate_180, touch_path,
        font_path, cfg.crt_preset, cfg.refresh_seconds,
    )
    font = Font(font_path, cfg.font_size)
    crt_preset = cfg.crt_preset
    crt = CrtPipeline(fb.width, fb.height, crt_preset)
    touch = TouchReader(touch_path) if touch_path else None
    gestures = Gestures(touch) if touch else None

    # Scene cache: text is re-rendered only when the data changes (on
    # each refresh tick); the glow is cached per scene; per-frame cost
    # is one add + scanline/breathing scales + blit.
    scene_arr: np.ndarray | None = None
    scene_data: dict | None = None
    overlay_open = False
    overlay_level = bri.collect()["brightness"]
    suppressed: set[str] = set()

    t0 = time.monotonic()
    deadline = t0 + args.duration if args.duration else None
    try:
        while deadline is None or time.monotonic() < deadline:
            frame_start = time.monotonic()
            t = frame_start - t0
            present = args.fps > 0

            if touch is not None:
                touch.poll()
            for kind, gx, gy in (gestures.poll() if gestures else []):
                # The scene is pre-rotated 180°, but the touch controller
                # reports raw framebuffer coordinates; map into visual
                # space so drags and taps match what is on screen.
                if cfg.rotate_180:
                    gx = fb.width - gx
                    gy = fb.height - gy
                cx, cy = gx // font.cell_w, gy // font.cell_h
                if overlay_open:
                    if kind == "drag":
                        level = int(gx / fb.width * 255)
                        if level != overlay_level and bri.set(level):
                            overlay_level = level
                            present = True
                    elif kind == "tap":
                        ox, oy, ow, oh = overlay.panel_rect(
                            fb.width // font.cell_w, fb.height // font.cell_h
                        )
                        if ox <= cx < ox + ow and oy <= cy < oy + oh:
                            crt_preset = _cycle_preset(crt_preset)
                            crt = CrtPipeline(fb.width, fb.height, crt_preset)
                            if scene_arr is not None:
                                crt.set_scene(scene_arr)
                        else:
                            overlay_open = False
                            save_settings(
                                brightness=overlay_level, crt_preset=crt_preset
                            )
                        present = True
                elif kind == "long_press":
                    overlay_open = True
                    overlay_level = bri.collect()["brightness"]
                    present = True
                elif kind == "tap" and cy == _STATUS_ROW:
                    suppressed.clear()
                    present = True

            data = hub.update(t)
            if data is not scene_data:
                visible = [a for a in data["alerts"] if a not in suppressed]
                render_data = (
                    data if visible == data["alerts"] else {**data, "alerts": visible}
                )
                img = Image.new("RGB", (fb.width, fb.height), PHOSPHOR.bg)
                _draw_scene(Ctx(img, font, PHOSPHOR), render_data)
                scene_arr = np.asarray(img, dtype=np.uint8)
                crt.set_scene(scene_arr)
                scene_data = data
                present = True
                if cfg.hide_cursor:
                    # Re-hide the tty1 cursor: a console redraw (getty
                    # re-prompt) can re-enable it between ticks.
                    hide_console_cursor()

            if present and scene_arr is not None:
                arr = scene_arr
                if overlay_open:
                    dimmed = (scene_arr * 0.35).astype(np.uint8)
                    oimg = Image.fromarray(dimmed)
                    overlay.draw(Ctx(oimg, font, PHOSPHOR), overlay_level, crt_preset)
                    arr = np.asarray(oimg, dtype=np.uint8)
                fb.present_arr(crt.process(arr, t))

            # Poll touch at ~100 Hz so fast gestures (taps, drags) are
            # caught; data collection and rendering stay on-demand.
            if args.fps > 0:
                target = 1.0 / args.fps - (time.monotonic() - frame_start)
                time.sleep(max(0.0, min(0.01, target)))
            else:
                time.sleep(0.01)
    except KeyboardInterrupt:
        pass
    finally:
        if touch is not None:
            touch.close()
        fb.close()
    log.info("stopped after %.0fs", time.monotonic() - t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
