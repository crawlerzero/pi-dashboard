"""Framebuffer display: direct /dev/fb0 access (16bpp RGB565).

Raw framebuffer writes bypass the kernel's ``fbcon=rotate:2`` console
rotation, so scenes are pre-rotated 180 degrees by default to match the
physically mounted panel orientation (verified in the M0 spike).
"""

from __future__ import annotations

import mmap
import os
from pathlib import Path

import numpy as np
from PIL import Image

_FB_SYS = Path("/sys/class/graphics/fb0")


class Framebuffer:
    """Open /dev/fb0 and blit RGB frames as 16bpp RGB565."""

    def __init__(self, path: str = "/dev/fb0", rotate_180: bool = True) -> None:
        size = _FB_SYS.joinpath("virtual_size").read_text().split(",")
        self.width = int(size[0])
        self.height = int(size[1])
        self.bits_per_pixel = int(_FB_SYS.joinpath("bits_per_pixel").read_text())
        if self.bits_per_pixel != 16:
            raise RuntimeError(
                f"unsupported framebuffer depth {self.bits_per_pixel}bpp (want 16)"
            )
        self.rotate_180 = rotate_180
        self._fd = os.open(path, os.O_RDWR)
        self._mm = mmap.mmap(self._fd, self.width * self.height * 2)
        # Per-channel RGB8 -> RGB565 lookups (fast pack, no temporaries).
        self._lut_r = np.array([(i >> 3) << 11 for i in range(256)], dtype="<u2")
        self._lut_g = np.array([(i >> 2) << 5 for i in range(256)], dtype="<u2")
        self._lut_b = np.array([i >> 3 for i in range(256)], dtype="<u2")

    def present(self, img: Image.Image) -> None:
        """Convert an RGB image to RGB565 and write it to the framebuffer."""
        self.present_arr(np.asarray(img, dtype=np.uint8))

    def present_arr(self, arr: np.ndarray) -> None:
        """Write a uint8 HxWx3 array to the framebuffer as RGB565."""
        if self.rotate_180:
            arr = np.flip(arr, axis=(0, 1))
        px = (
            self._lut_r[arr[:, :, 0]]
            | self._lut_g[arr[:, :, 1]]
            | self._lut_b[arr[:, :, 2]]
        )
        self._mm[: self.width * self.height * 2] = px.tobytes()

    def readback(self) -> Image.Image:
        """Read the framebuffer back as an 8-bit RGB image (for tests)."""
        buf = self._mm[: self.width * self.height * 2]
        px = np.frombuffer(buf, dtype="<u2").reshape(
            self.height, self.width
        ).astype(np.uint32)
        r = ((px >> 11) & 0x1F) << 3
        g = ((px >> 5) & 0x3F) << 2
        b = (px & 0x1F) << 3
        return Image.fromarray(np.stack((r, g, b), axis=-1).astype(np.uint8))

    def close(self) -> None:
        """Unmap the framebuffer and close the device node."""
        self._mm.close()
        os.close(self._fd)
