"""CRT post-FX: phosphor glow, scanlines, and subtle flicker.

Presets (``Config.crt_preset``):
    off    -- no post-processing
    subtle -- default; gentle glow, light scanlines, 1% breathing
    full   -- immersive; strong glow, deep scanlines, 3% breathing

The pipeline is numpy-based and operates on uint8 RGB arrays. The glow
is expensive, so it is computed once per scene via :meth:`set_scene`
(scenes change only on data refresh); per-frame cost is one add plus
the scanline/flicker scales.

Flicker is a slow 0.5 Hz "phosphor breathing" by default: a 10 Hz mains
flicker would alias to a constant in on-demand render mode (one frame
per data tick) and is only meaningful in continuous ``--fps`` mode.
"""

from __future__ import annotations

import math

import numpy as np

_PRESETS: dict[str, dict[str, float]] = {
    "off": {"glow": 0.0, "scan": 255, "flicker": 0.0},
    "subtle": {"glow": 0.35, "scan": 200, "flicker": 0.01},
    "full": {"glow": 0.55, "scan": 160, "flicker": 0.03},
}
_BREATHE_HZ = 0.5


class CrtPipeline:
    """Apply phosphor-CRT effects to a rendered scene each frame."""

    def __init__(self, width: int, height: int, preset: str = "subtle") -> None:
        if preset not in _PRESETS:
            raise ValueError(f"unknown CRT preset: {preset!r}")
        self._fx = _PRESETS[preset]
        self._scan_factor = self._fx["scan"] / 255.0
        # Nearest-neighbour 4x upscale indices for the glow path.
        self._idx_w = np.repeat(np.arange(width // 4), 4)
        self._idx_h = np.repeat(np.arange(height // 4), 4)
        self._glow: np.ndarray | None = None

    def set_scene(self, arr: np.ndarray) -> None:
        """Cache the glow for a new scene; call whenever the scene changes."""
        if self._fx["glow"]:
            self._glow = self._glow_of(arr) * self._fx["glow"]
        else:
            self._glow = None

    def process(self, arr: np.ndarray, t: float) -> np.ndarray:
        """Return *arr* (uint8 HxWx3) with glow, scanlines, breathing."""
        if self._glow is None and self._scan_factor == 1.0:
            return arr
        a = arr.astype(np.float32)
        if self._glow is not None:
            a += self._glow
        if self._scan_factor != 1.0:
            a[0::2] *= self._scan_factor
        depth = self._fx["flicker"]
        if depth:
            a *= 1.0 + depth * math.sin(2.0 * math.pi * _BREATHE_HZ * t)
        np.clip(a, 0, 255, out=a)
        return a.astype(np.uint8)

    def _glow_of(self, a: np.ndarray) -> np.ndarray:
        """Cheap bloom: 1/4 downscale, 3x3 box blur, nearest 4x upscale."""
        small = np.pad(a[::4, ::4], ((1, 1), (1, 1), (0, 0)), mode="edge")
        blur = (
            small[:-2, :-2] + small[:-2, 1:-1] + small[:-2, 2:]
            + small[1:-1, :-2] + small[1:-1, 1:-1] + small[1:-1, 2:]
            + small[2:, :-2] + small[2:, 1:-1] + small[2:, 2:]
        ) / 9.0
        return blur[self._idx_h][:, self._idx_w].astype(np.float32)
