"""M0 spike: direct /dev/fb0 rendering + raw touch events + CRT prototype.

Verifies the no-SDL rendering path for the phosphor dashboard:

1. /dev/fb0 mmap write/read-back (geometry + pixel format probe)
2. Pillow scene rendering (DejaVu Sans Mono, box drawing, block bars)
3. CRT post-FX: glow (downscale/blur/upscale + additive), scanlines
   (channel multiply), subtle flicker (LUT brightness modulation)
4. Raw ``struct input_event`` touch reading (multitouch + BTN_TOUCH
   fallback) from /dev/input/event4

Usage:
    .venv/bin/python spike/m0_fb0_touch.py [run_seconds]   # default 90

Outputs:
    spike/out/00_start.png   framebuffer read-back of first frame
    spike/out/01_touch.png   read-back at first touch (if any)
    spike/out/99_end.png     read-back of final frame
    spike/out/events.jsonl   one JSON object per raw input event
    stdout                   summary JSON on exit

Note: raw /dev/fb0 writes bypass the kernel's fbcon=rotate:2 console
rotation, so the scene is rendered unrotated on purpose — the physical
screen tells us whether the app must pre-rotate 180 degrees.
"""

from __future__ import annotations

import json
import math
import mmap
import os
import signal
import struct
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

# --- constants -------------------------------------------------------------

FB_DEV = "/dev/fb0"
FB_SYS = Path("/sys/class/graphics/fb0")
TOUCH_DEV = "/dev/input/event4"
OUT_DIR = Path(__file__).resolve().parent / "out"
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

WIDTH, HEIGHT = 800, 480

# linux/input.h (input-event-codes.h)
EV_SYN = 0x00
EV_KEY = 0x01
EV_ABS = 0x03
ABS_X = 0x00
ABS_Y = 0x01
ABS_MT_POSITION_X = 0x35
ABS_MT_POSITION_Y = 0x36
ABS_MT_TRACKING_ID = 0x39
BTN_TOUCH = 0x145

# phosphor palette
GREEN = (51, 255, 51)
DIM = (26, 128, 26)
BRIGHT = (170, 255, 170)
BG = (0, 0, 0)

# struct input_event (linux/input.h): struct timeval (8-byte time_t on
# 64-bit Linux) + __u16 type + __u16 code + __s32 value = 24 bytes.
_EVENT_FMT = struct.Struct("<qqHHi")  # sec, usec, type, code, value


# --- framebuffer -----------------------------------------------------------


def read_fb_geometry() -> tuple[int, int, int]:
    """Return (xres, yres, bits_per_pixel) from sysfs."""
    size = FB_SYS.joinpath("virtual_size").read_text().split(",")
    bpp = int(FB_SYS.joinpath("bits_per_pixel").read_text())
    return int(size[0]), int(size[1]), bpp


def probe_format(mm: mmap.mmap, width: int, height: int, bpp: int) -> str:
    """Write candidate 16-bit encodings of pure red, read back, infer format."""
    if bpp != 16:
        return f"unknown-{bpp}bpp"
    x, y = 4, 4
    off = y * width * 2 + x * 2
    for value, name in ((0xF800, "RGB565"), (0x07E0, "BGR565")):
        mm[off : off + 2] = struct.pack("<H", value)
        mm.seek(0)
        back = struct.unpack("<H", mm[off : off + 2])[0]
        if back == value:
            return name
    return "unknown-16bpp"


def blit(img: Image.Image, mm: mmap.mmap, fmt: str) -> None:
    """Convert an RGB image to the framebuffer pixel format and write it."""
    arr = np.asarray(img, dtype=np.uint8)
    if fmt == "RGB565":
        r = arr[:, :, 0].astype(np.uint32) >> 3
        g = arr[:, :, 1].astype(np.uint32) >> 2
        b = arr[:, :, 2].astype(np.uint32) >> 3
        px = (r << 11) | (g << 5) | b
        mm[: WIDTH * HEIGHT * 2] = px.astype("<u2").tobytes()
    else:
        raise ValueError(f"unsupported framebuffer format: {fmt}")


def screenshot(mm: mmap.mmap, path: Path) -> None:
    """Read the framebuffer back and save it as an 8-bit RGB PNG."""
    buf = mm[: WIDTH * HEIGHT * 2]
    px = np.frombuffer(buf, dtype="<u2").reshape(HEIGHT, WIDTH).astype(np.uint32)
    r = ((px >> 11) & 0x1F) << 3
    g = ((px >> 5) & 0x3F) << 2
    b = (px & 0x1F) << 3
    rgb = np.stack((r, g, b), axis=-1).astype(np.uint8)
    Image.fromarray(rgb).save(path)


# --- CRT post-FX -----------------------------------------------------------


def make_scanlines() -> Image.Image:
    """Static L-mode mask: full rows 255, alternate rows dimmed to 160."""
    mask = Image.new("L", (WIDTH, HEIGHT), 255)
    draw = ImageDraw.Draw(mask)
    for y in range(0, HEIGHT, 2):
        draw.line([(0, y), (WIDTH, y)], fill=160)
    return mask


def crt(img: Image.Image, t: float, scanlines: Image.Image) -> Image.Image:
    """Apply glow, scanlines and subtle flicker to a rendered scene."""
    # Glow: cheap bloom via downscale/blur/upscale, added at ~35%.
    small = img.resize((WIDTH // 4, HEIGHT // 4), Image.BILINEAR)
    glow = small.filter(ImageFilter.GaussianBlur(2)).resize(
        (WIDTH, HEIGHT), Image.BILINEAR
    )
    glow = glow.point(lambda p: p * 35 // 255)
    out = ImageChops.add(img, glow)
    # Scanlines: multiply each channel by the static mask.
    r, g, b = out.split()
    out = Image.merge(
        "RGB",
        (
            ImageChops.multiply(r, scanlines),
            ImageChops.multiply(g, scanlines),
            ImageChops.multiply(b, scanlines),
        ),
    )
    # Flicker: +/-2% luminance at ~10 Hz.
    f = 1.0 + 0.02 * math.sin(2.0 * math.pi * 10.0 * t)
    lut = [min(255, int(i * f)) for i in range(256)]
    r, g, b = out.split()
    return Image.merge("RGB", (r.point(lut), g.point(lut), b.point(lut)))


# --- touch -----------------------------------------------------------------


class TouchReader:
    """Minimal reader for ``struct input_event`` (24 bytes each).

    Handles both the multitouch protocol (ABS_MT_*) and the single-pointer
    fallback (ABS_X/ABS_Y + BTN_TOUCH) that the ft5x06 driver exposes.
    """

    def __init__(self, path: str) -> None:
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        self.x = 0
        self.y = 0
        self.active = False
        self.events_seen = 0
        self.touches_seen = 0
        self.first_touch_at: float | None = None

    def close(self) -> None:
        os.close(self.fd)

    def poll(self) -> list[tuple[int, int, int]]:
        """Read all pending events; return (type, code, value) tuples."""
        try:
            buf = os.read(self.fd, 4096)
        except BlockingIOError:
            return []
        events: list[tuple[int, int, int]] = []
        for _sec, _usec, etype, code, value in _EVENT_FMT.iter_unpack(buf):
            events.append((etype, code, value))
            self._handle(etype, code, value)
        return events

    def _handle(self, etype: int, code: int, value: int) -> None:
        self.events_seen += 1
        if etype == EV_ABS:
            if code in (ABS_X, ABS_MT_POSITION_X):
                self.x = value
            elif code in (ABS_Y, ABS_MT_POSITION_Y):
                self.y = value
            elif code == ABS_MT_TRACKING_ID:
                self._set_active(value >= 0)
        elif etype == EV_KEY and code == BTN_TOUCH:
            self._set_active(value != 0)

    def _set_active(self, active: bool) -> None:
        if active and not self.active:
            self.touches_seen += 1
            if self.first_touch_at is None:
                self.first_touch_at = time.monotonic()
        self.active = active


# --- scene -----------------------------------------------------------------


def draw_bar(
    draw: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, frac: float
) -> None:
    draw.rectangle([x, y, x + w, y + h], outline=DIM)
    inner = int((w - 4) * frac)
    if inner > 0:
        draw.rectangle([x + 2, y + 2, x + 2 + inner, y + h - 2], fill=GREEN)


def render_scene(
    t: float,
    touch: TouchReader,
    events_tail: list[str],
    fmt: str,
    fps: float,
) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    d = ImageDraw.Draw(img)
    f_big = ImageFont.truetype(FONT_PATH, 22)
    f_med = ImageFont.truetype(FONT_PATH, 16)
    f_sml = ImageFont.truetype(FONT_PATH, 13)

    # Orientation markers (raw fb writes bypass fbcon=rotate:2).
    d.text((8, 6), "M0 SPIKE - TOP", font=f_med, fill=BRIGHT)
    d.text((WIDTH - 170, HEIGHT - 24), "BOTTOM", font=f_med, fill=BRIGHT)

    d.text((8, 34), "pi_dashboard M0 spike", font=f_big, fill=GREEN)
    d.text((8, 62), f"fb0 {WIDTH}x{HEIGHT} {fmt}  |  t={t:5.1f}s  |  {fps:4.1f} fps",
           font=f_sml, fill=GREEN)
    d.text((8, 80), time.strftime("%Y-%m-%d %H:%M:%S"), font=f_sml, fill=GREEN)

    # Sample panel: border, label, block bar, value line.
    d.rectangle([8, 104, 420, 208], outline=DIM)
    d.text((16, 112), "STORAGE (fake data)", font=f_sml, fill=DIM)
    draw_bar(d, 16, 136, 320, 16, 0.78)
    d.text((16, 162), "/        78%   39G / 118G", font=f_med, fill=GREEN)
    d.text((16, 184), "/boot/firmware  18%   512M / 2.0G", font=f_sml, fill=GREEN)

    # Touch readout.
    d.text((8, 226), "TOUCH: tap / drag anywhere on the panel", font=f_med,
           fill=BRIGHT)
    if touch.active:
        x, y = touch.x, touch.y
        d.ellipse([x - 14, y - 14, x + 14, y + 14], outline=GREEN, width=2)
        d.text((x + 20, y - 8), f"({x},{y})", font=f_sml, fill=GREEN)
    else:
        d.text((8, 250), f"touches so far: {touch.touches_seen}", font=f_sml,
               fill=GREEN)

    # Raw event tail.
    for i, line in enumerate(events_tail[-8:]):
        d.text((8, 280 + i * 16), line, font=f_sml, fill=GREEN)

    d.text((8, HEIGHT - 24), "raw fb writes bypass fbcon rotation - check orientation",
           font=f_sml, fill=DIM)
    return img


# --- main ------------------------------------------------------------------


def main() -> int:
    run_secs = float(sys.argv[1]) if len(sys.argv) > 1 else 90.0
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    width, height, bpp = read_fb_geometry()
    if (width, height) != (WIDTH, HEIGHT):
        print(f"fatal: unexpected fb geometry {width}x{height} (want 800x480)",
              file=sys.stderr)
        return 1

    fd = os.open(FB_DEV, os.O_RDWR)
    mm = mmap.mmap(fd, WIDTH * HEIGHT * 2)
    fmt = probe_format(mm, width, height, bpp)
    print(f"fb0: {width}x{height} {bpp}bpp -> {fmt}", file=sys.stderr)

    scanlines = make_scanlines()
    touch = TouchReader(TOUCH_DEV)
    evlog = open(OUT_DIR / "events.jsonl", "w", encoding="utf-8")
    tail: list[str] = []
    shot_touch = False
    frames = 0
    t0 = time.monotonic()
    deadline = t0 + run_secs
    stopped = False

    def _sigint(_signum: int, _frame: object) -> None:
        nonlocal stopped
        stopped = True

    signal.signal(signal.SIGINT, _sigint)

    try:
        while time.monotonic() < deadline and not stopped:
            t = time.monotonic() - t0
            frame_start = time.monotonic()

            for etype, code, value in touch.poll():
                evlog.write(json.dumps(
                    {"t": round(t, 3), "type": etype, "code": code,
                     "value": value}) + "\n")
                tail.append(f"t={t:6.2f} type={etype} code={code} val={value}")

            img = render_scene(t, touch, tail, fmt, frames / max(t, 1e-6))
            img = crt(img, t, scanlines)
            blit(img, mm, fmt)
            frames += 1

            if touch.active and not shot_touch:
                screenshot(mm, OUT_DIR / "01_touch.png")
                shot_touch = True

            # Frame pacing: aim ~30 fps, do not busy-spin.
            elapsed = time.monotonic() - frame_start
            time.sleep(max(0.0, 1.0 / 30.0 - elapsed))
    finally:
        evlog.close()
        touch.close()

    # Final frame + read-back.
    screenshot(mm, OUT_DIR / "99_end.png")
    mm.close()
    os.close(fd)

    summary = {
        "fb": {"width": width, "height": height, "bpp": bpp, "format": fmt},
        "run_seconds": round(time.monotonic() - t0, 1),
        "frames": frames,
        "avg_fps": round(frames / max(time.monotonic() - t0, 1e-6), 1),
        "touch": {
            "events": touch.events_seen,
            "touches": touch.touches_seen,
            "first_touch_at": (
                round(touch.first_touch_at - t0, 1)
                if touch.first_touch_at is not None else None
            ),
        },
        "screenshots": sorted(p.name for p in OUT_DIR.glob("*.png")),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
