# Pi Dashboard — Plan

A heads-up display (HUD) for the Raspberry Pi 7" touchscreen (800×480).
The display is passive-first: meaningful work happens over SSH; the touch
screen is only for basic interactions (brightness, dismissing alerts).
Full immersive retro green-phosphor aesthetic — real scanlines, glow,
flicker — rendered pixel-accurate at the display's native resolution.

## 1. Goals

- Full 800×480 resolution, native (no scaling, no X server).
- Modern ASCII layout (box-drawing characters, block bar graphs) with a
  **full immersive** retro green-phosphor CRT aesthetic.
- Python 3, PEP 8 compliant.
- Touch: brightness control (primary), minimal other gestures. No
  keyboard attached — none required.
- Storage metrics (per-mount usage with ASCII bars) + CPU, memory,
  network, clock/uptime, status strip.
- Runs unattended as a systemd service; survives reboots.

## 2. System facts (verified by scan, 2026-07-09)

| Item | Value |
|---|---|
| Host | Raspberry Pi 4 Model B Rev 1.5 (reference host) |
| CPU / RAM | 4× Cortex-A72 / 7.6 GiB (plenty of headroom) |
| OS | Debian 13 (trixie) aarch64, kernel 6.18.65+rpi-v8 |
| Display | Official 7" 1st gen, DSI, 800×480 |
| Framebuffer | `/dev/fb0`, 800×480 @ 16bpp (RGB565), rotated 180° in-kernel via `fbcon=rotate:2` (KMS) |
| Touch | `ft5x06` on i2c-22 → `/dev/input/event4`; **full multitouch** (ABS_MT_POSITION_X/Y, ABS_MT_TRACKING_ID, BTN_TOOL_FINGER); also registers as `mouse0` |
| Backlight | `/sys/class/backlight/10-0045/brightness` (0–255), dev node group `video` (operator user is a member → no sudo needed) |
| Boot backlight | `backlight-7inch.service` sets 25/255 (10%) at boot |
| X / Wayland | **not installed** — none needed |
| Python | 3.13.5; no system pip, but `python3 -m venv` + ensurepip works; PyPI reachable |
| Fonts | DejaVu Sans Mono on device (`/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf` + Bold/Oblique) — selected as the dashboard font; nothing to bundle |
| Network | eth0 (wired DHCP); storage on SD card (118 GB) |

## 3. Framework decision: direct framebuffer, no SDL

**Decision: render straight to `/dev/fb0` with Pillow + numpy; read touch
with a minimal raw `input_event` reader. No X, no Wayland, no SDL, no
system packages, no sudo.**

### Why not pygame (revised after M0 investigation)

The original plan assumed pygame + SDL2's `fbcon` video driver. M0
investigation disproved that premise:

- **No SDL2 release has an `fbcon` driver** — it is SDL3-only. Verified
  against the `release-2.32.x` branch of libsdl-org/SDL (driver list:
  x11, wayland, kmsdrm, offscreen, dummy, … — no fbcon).
- The SDL builds inside the pygame / pygame-ce wheels are stripped: only
  `dummy`, `offscreen`, `wayland` video drivers are compiled in
  (verified by `strings` on the bundled `libSDL2-2*.so`). `kmsdrm` and
  `x11` are absent, so the wheels cannot drive this display without an
  X/Wayland stack.
- Building SDL2 from source with `kmsdrm` would need libdrm/libudev dev
  headers, which are not in this machine's apt sources (only the
  raspberrypi repo is configured) — a sudo + repo change for a problem
  that has a cleaner solution.

### The stack

| Layer | Tool | Why |
|---|---|---|
| Scene rendering | **Pillow** | TTF text (DejaVu Sans Mono), box drawing, block bars; `GaussianBlur` gives a real bloom (better than any pygame trick) |
| Pixel conversion + blit | **numpy** + `mmap` | vectorized RGB→RGB565 (fb is 16bpp); 768 KB frame write |
| Touch | **raw `struct input_event` reader** (~40 lines, stdlib `struct`/`os`) | the protocol is a stable 24-byte struct; zero deps. (`pip install evdev` is out: every recent release needs a C build + `Python.h`, which this box lacks) |
| Post-FX | Pillow `ImageChops`/`ImageFilter` + numpy | glow (downscale/blur/upscale + additive), scanlines (channel multiply), flicker (LUT) |

All four are pure-Python or wheel-only PyPI packages — the project stays
fully reproducible and publishable with no system state beyond the venv.

### Verified on hardware (M0 spike, 2026-12-18) — PASS

- `/dev/fb0` opens as the operator user (`root:video`), 800×480, **16bpp
  RGB565** (confirmed by write/read-back probe).
- Full scene + CRT pipeline rendered **1439 frames @ 16 fps avg** with
  zero errors — comfortable for a 2 s data refresh; touch feedback is
  smooth enough, and dirty-region optimization is available later.
- **Orientation confirmed on the physical panel:** the test frame
  rendered upside-down (raw fb writes bypass `fbcon=rotate:2`, and the
  panel is mounted 180° from native). The app pre-rotates its scene
  180° (one `np.flip` of the final buffer) so the HUD reads correctly.
- **Touch confirmed live:** 1469 events captured over 10 min —
  `ABS_MT_TRACKING_ID` begins/ends (incrementing IDs), `BTN_TOUCH`
  down/up, `ABS_MT_POSITION_X/Y` plus single-pointer `ABS_X/ABS_Y`
  mirror, SYN_REPORT framing; coordinates spanned X 24–734, Y 15–414.
  The 24-byte `<qqHHi` reader (fixed from an initial 16-byte bug) is
  the production reader.

**M0 verdict: GO** for the direct-framebuffer stack.

### What this keeps from the pygame plan

Everything the user-facing design depends on: pixel-accurate 800×480,
full immersive CRT post-FX, native multitouch, no X, systemd service
deployment. Only the rendering plumbing changed.

## 4. Aesthetic spec (full immersive green phosphor)

- Palette (P1 phosphor, on true black). Hierarchy: bright > primary >
  label > dim (values pop, identifiers read, structure recedes):
  - Background: `#000000`; panel background: `#021202`
  - Bright (titles, header): `#aaffaa`
  - Primary (values, bar fills): `#33ff33`
  - Label (measurement identifiers: c0–c3, RAM/Swap, mount names):
    `#33cc33` — added after on-panel review: `dim` was too dark for
    text at the panel's 10% backlight
  - Dim (structure only: borders, separators, hints): `#1a801a`
  - Warning: `#ccff00` (yellow-green) at thresholds
  - Critical: `#ff4444` (used sparingly — disk ≥90%, thermal)
- **CRT post-FX pipeline** (all cheap, precomputed where possible):
  1. Scene rendered in green-on-black to a base surface.
  2. **Glow/bloom:** scene downscaled to ~1/8, upscaled back (smooth
     scale = cheap blur), additively blended (`BLEND_ADD`) at low alpha.
  3. **Scanlines:** static precomputed overlay (every 2nd row dimmed
     ~35%), multiplied over the frame. Zero per-frame cost.
  4. **Flicker:** subtle global luminance modulation (±2–3%, ~10 Hz
     sine + small noise). Configurable; a `crt.flicker = off` setting for
     eye comfort.
  5. **Vignette:** static precomputed radial corner-darkening overlay.
  6. Curvature/barrel distortion: **out of scope** (cost + readability);
     revisit only if still desired after seeing the result.
- Font: DejaVu Sans Mono (on device, no bundling). Measured cell grid:
  **100 × 28 cells** at 8×17 px (font size 13; derived from actual
  advance width / line height, so any monospace TTF reflows cleanly).
- Borders: box-drawing glyphs `─ │ ┌ ┐ └ ┘` (single) / `═ ╦ ╔` (outer).
- Bars: `█▓▒░` block glyphs.
- Motion: on-demand rendering by default — a frame is drawn only when
  data refreshes (2 s) or on touch. CPU cost is ~5% of one core in
  steady state (a continuous 30 fps loop pegged a core at 100% during
  M2 — the dashboard was eating its own tail). `--fps N` opts into
  continuous rendering if ever desired.
- "Flicker" is a slow 0.5 Hz phosphor **breathing** (±1–3% by preset),
  not a 10 Hz mains flicker: a 10 Hz sine aliases to a constant when
  sampled once per 2 s data tick. Breathing is visible, organic, and
  comfortable for 24/7 viewing.

## 5. Architecture

```
pi_dashboard/
├── PLAN.md
├── pyproject.toml
├── src/pi_dashboard/
│   ├── __init__.py
│   ├── __main__.py               # entry: python -m pi_dashboard
│   ├── main.py                   # bootstrap: display, loop, wiring
│   ├── config.py                 # config.toml (tomllib) + defaults
│   ├── state.py                  # app state, thresholds, alert logic,
│   │                             #   monitoring flag file
│   ├── engine/                   # rendering + input (pygame lives here)
│   │   ├── __init__.py
│   │   ├── display.py            # SDL fbcon init, 800x480, frame clock
│   │   ├── crt.py                # post-FX pipeline (glow/scan/flicker/vig)
│   │   ├── font.py               # TTF loading, cell metrics, text cache
│   │   ├── layout.py             # panel grid, borders, bar widgets
│   │   └── input.py              # touch: tap, long-press, drag gestures
│   ├── panels/                   # pure draw functions: draw(ctx, data)
│   │   ├── __init__.py
│   │   ├── header.py             # hostname, clock, uptime, load, temp
│   │   ├── cpu.py                # per-core mini bars
│   │   ├── memory.py             # RAM/swap bars
│   │   ├── storage.py            # per-mount bars (required)
│   │   ├── network.py            # eth0 IP, up/down rates
│   │   └── status.py             # alerts strip + touch hint
│   └── collectors/               # framework-agnostic data layer
│       ├── __init__.py
│       ├── base.py               # Collector ABC: collect() -> dict
│       ├── system.py             # hostname, uptime, clock, loadavg
│       ├── cpu.py                # /proc/stat deltas, /sys/class/thermal
│       ├── memory.py             # /proc/meminfo
│       ├── storage.py            # shutil.disk_usage per mount
│       ├── network.py            # /proc/net/dev deltas
│       └── brightness.py         # backlight sysfs read/write + persist
└── tools/
    └── pi-dash                   # SSH CLI: pi-dash brightness [0-255]
```

Design points:

- **Collectors are pure OS readers** (`/proc`, `/sys`, `statvfs`) with no
  rendering imports — testable, and reusable by the `pi-dash` CLI (JSON
  output for SSH-side scripting).
- **Main loop (single thread, on-demand):** poll touch events
  (non-blocking `os.read` on the input fd) → handle gestures → on 2 s
  tick: run collectors (all reads are sub-millisecond; no worker thread
  needed) → panels draw into a Pillow image (scene cache; re-rendered
  only when data changes) → CRT pipeline (glow precomputed per scene;
  per-frame cost is one add + scanline/breathing scales) → LUT-packed
  RGB565 → mmap write. Scene is pre-rotated 180° to compensate for the
  panel orientation (raw fb writes bypass `fbcon=rotate:2`).
- **Panels are pure functions** `(ctx, data) -> None`: no state, no I/O.
  `ctx` provides font, palette, cell grid, and draw primitives
  (text, bar, border).
- **Layout:** fixed grid for 100×28 (see §6); computed from cell
  metrics so a different font size reflows cleanly.
- **Config:** `~/.config/pi_dashboard/config.toml` — refresh interval,
  mounts, thresholds, CRT effect toggles/intensities, brightness
  default. `tomllib` (stdlib) for parsing.
- **Monitoring flag file:** while any alert is active, the app writes
  `~/.local/state/pi_dashboard/alerts.json` (XDG state dir, user-
  writable): `{"ts": ..., "alerts": [{"metric": "disk:/", "severity":
  "critical", "value": 92, "detail": "..."}]}`. The file is rewritten on
  every state change and removed when all alerts clear. Monitoring
  (cron, external poller) just checks for a non-empty `alerts` array.

## 6. Layout (800×480 = 100×28 cells, 8×17 px)

```
╔══════════════════════════════════════════════════════════════════════════════════════════╗
║ NASTEEGURL · 2026-07-09 14:32:07 · up 14d 06:22 · load 0.42 0.38 0.35 · 47°C · BRT ▓▓▓░░ ║
╠════════════════════════════╦════════════════════════════════════════╦════════════════════╣
║ CPU                        ║ MEMORY                                 ║ NETWORK            ║
║ c0 ████████░░ 78%          ║ RAM  ██████░░░░ 58%   912M / 7.6G      ║ eth0 192.168.x.x   ║
║ c1 ██░░░░░░░░ 18%          ║ Swap ░░░░░░░░░░   0%    0M / 2.0G      ║ ▼ 1.2 MB/s         ║
║ c2 █░░░░░░░░░  8%          ║                                        ║ ▲ 64 KB/s          ║
║ c3 ░░░░░░░░░░  2%          ║                                        ║                    ║
╠════════════════════════════╩════════════════════════════════════════╩════════════════════╣
║ STORAGE                                                                          ║
║ /boot/firmware  ██░░░░░░░░  18%   512M / 2.0G                                    ║
║ /             ████████░░  78%   39G / 118G   ⚠ approaching threshold             ║
╠══════════════════════════════════════════════════════════════════════════════════╣
║ STATUS  all systems nominal · long-press for controls                            ║
╚══════════════════════════════════════════════════════════════════════════════════╝
```

## 7. Touch interaction (no keyboard on the Pi)

- **Long-press (≥600 ms) anywhere** → control overlay:
  - Brightness slider (vertical, drag; writes sysfs live, persists on
    release).
  - CRT effects toggle (full / subtle / off) — quick comfort control.
  - "Close" tap target (or tap outside overlay).
- **Tap on STATUS strip** → dismisses the current alert (if any).
- Mouse events (from the same touch device via `mouse0`) are handled
  identically to finger events — one gesture layer, both sources.
- No scrolling, no menus, no text entry. If a need appears later, it
  gets an SSH-side solution instead.

## 8. Brightness control

- **Mechanism:** `/sys/class/backlight/10-0045/brightness` (0–255).
  Path auto-detected at startup (glob `/sys/class/backlight/*/brightness`)
  so it survives driver renames; write access via `video` group (no
  sudo).
- **Touch (primary):** slider in the long-press overlay (§7).
- **SSH (secondary):** `pi-dash brightness 180` / `pi-dash brightness`
  (get). The running app never caches the value — it reads sysfs, so
  external changes appear immediately.
- **Persistence:** last value stored in `config.toml`; applied at app
  start. `backlight-7inch.service` (boot=25/10%) stays as the fallback
  for the window before the app starts; the app raises it to the saved
  level. No change to the existing service needed.
- **Failure mode:** if the sysfs write fails (permissions, node absent),
  the slider shows the requested value dimmed and the STATUS strip logs
  the error to the journal.

## 9. Storage metrics (required)

- Mounts: `/` and `/boot/firmware` by default; configurable list.
- Per mount: used/total/available (human-readable), percentage, 10-cell
  block bar.
- Thresholds: warning ≥80% (yellow-green), critical ≥90% (red) — bar,
  value, and STATUS strip all reflect it; alert is sticky until tapped
  away or the metric recovers.
- Source: `shutil.disk_usage` (`statvfs`) — no subprocesses.
- Active disk alerts feed the STATUS strip and the monitoring flag file
  (§5).

## 10. Deployment

- **`install.sh`** with two modes (see README):
  - *user service (default, no root):* unit in
    `~/.config/systemd/user/`, runs from the repository's venv;
    `loginctl enable-linger` for headless boot.
  - *system service (root, kiosk):* self-contained deploy to
    `/opt/pi-dashboard` (root-owned, outside any user directory),
    FHS config/state via XDG base dirs (`/etc/pi_dashboard/`,
    `/var/lib/pi_dashboard/`), masks `getty@tty1` so the console
    cursor never blinks over the HUD.
- No X, no autologin, no screensaver config — the app owns the
  framebuffer directly. `fbcon=rotate:2` in cmdline.txt stays as-is
  (the app pre-rotates instead, since raw fb writes bypass fbcon).
- Crash safety: `Restart=always`; if the app dies, the display shows
  the last frame until systemd restarts it (2 s) — acceptable.

## 11. Code style

- PEP 8 (line length 88); enforced with `ruff` (CI).
- Type hints on all public functions; Google-style docstrings.
- Rendering imports (Pillow/numpy) confined to `engine/` and
  `panels/`; collectors and state are rendering-free → unit-testable
  without a display.
- Palette defined once in `engine/layout.py` (`PHOSPHOR`); no magic
  colors in panels.

## 12. Milestones

1. **M0 — Spike (half day, go/no-go):** venv + deps; render to `/dev/fb0`
   directly; verify (a) 16bpp RGB565 write/read-back, (b) touch events
   arrive via raw `input_event`, (c) glow+scanline prototype looks right
   on the real panel, (d) orientation vs physical panel. **Status: PASS
   (all four verified 2026-12-18).**
2. **M1 — Skeleton: DONE (2026-12-18).** Project scaffold, font/cell
   grid (DejaVu Sans Mono 13 → 8×17 cells, 100×28), layout engine, CRT
   pipeline, panels. Label palette tier added after on-panel review.
3. **M2 — Live data: DONE (2026-12-18).** All collectors (system, cpu,
   memory, storage, network, brightness), 2 s refresh via DataHub,
   thresholds/alerts, monitoring flag file.
4. **M3 — Touch + brightness: DONE (2026-12-18).** Gesture layer
   (tap / long-press / drag), long-press control overlay (brightness
   slider + CRT preset cycle), brightness persistence to
   config.toml, `pi-dash` CLI (brightness get/set, metrics JSON),
   config.toml loading. Two on-panel bugs found and fixed:
   (a) the console cursor on tty1 blinks over the HUD — fixed by
   masking `getty@tty1` (kiosk display; SSH stays the console);
   (b) on-demand loop polled touch only ~1 s apart, so taps/drags
   completed between polls — loop now polls touch at ~100 Hz while
   data/render stay on-demand (CPU still ~5% of one core).
5. **M4 — Packaging & polish: DONE (2026-12-18).** Journal logging,
   `install.sh` (user service default; `--system` deploys a
   root-owned self-contained copy to `/opt/pi-dashboard` with FHS
   config/state via XDG vars), portability (touch + font
   auto-detection, XDG-aware config/state paths, `PI_DASH_CONFIG`),
   MIT `LICENSE`, pytest suite (21 tests) + GitHub Actions CI,
   README rewrite. CRT preset is now persisted on overlay close and
   tuned live via the overlay toggle.

## 12a. Portability & packaging (M4)

Target: shareable on GitHub, works on other users' Pis. Practices
applied:

- **PEP 621 / PyPA packaging** — `pyproject.toml` metadata, `src/`
  layout, console entry points (`pi-dashboard`, `pi-dash`),
  `[dev]` extras (pytest, ruff), MIT `LICENSE`.
- **12-factor config** — no baked-in machine state: touch and font
  auto-detected; every machine-specific value overridable via
  config.toml; `PI_DASH_CONFIG` env override.
- **XDG Base Directory spec** — config honors `XDG_CONFIG_HOME`
  (default `~/.config`), state honors `XDG_STATE_HOME` (default
  `~/.local/state`).
- **FHS** — the root/kiosk deployment lives in `/opt/pi-dashboard`
  (code), `/etc/pi_dashboard` (config), `/var/lib/pi_dashboard`
  (state) — root-owned, outside any user directory.
- **Input auto-detection** — `/sys/class/input/inputN/capabilities`
  masks (EV_ABS + ABS_MT_POSITION_X) select the multitouch node; no
  ioctl (works on any Python build).
- **Tests + CI** — pytest for pure logic (config round-trip, alert
  evaluation, flag file, gestures via fake reader, collectors);
  GitHub Actions runs ruff + pytest on a 3.11/3.13 matrix.
- **systemd** — user unit (default, no root) and system unit (root,
  kiosk) templates; installer substitutes paths.

## 13. Risks

| Risk | Mitigation |
|---|---|
| No SDL2 framebuffer driver exists (fbcon is SDL3-only; wheels strip kmsdrm/x11) | **Resolved:** direct `/dev/fb0` via mmap — no SDL at all (M0) |
| `pip install evdev` fails (C extension needs `Python.h`) | **Resolved:** hand-rolled 24-byte `input_event` reader, zero deps (M0) |
| Raw fb writes bypass `fbcon=rotate:2` → upside-down HUD | **Resolved:** app pre-rotates scene 180° (one `np.flip`); upside-down confirmed on the physical panel during M0 |
| Touch device silent (driver quirk, panel unconnected) | **Resolved:** 1469 live events captured (M0); `/dev/input/mice` remains as fallback |
| Flicker/scanlines cause eye strain | Intensities configurable; `crt = "off"` mode; defaults kept subtle |
| SD card wear (2 s refresh writes nothing; only journal + config) | No periodic writes except alerts/config saves — negligible |

## 14. Decisions (resolved 2026-07-09)

1. **Font:** DejaVu Sans Mono — already on device; no bundling.
2. **CRT default intensity:** medium, with full/subtle/off toggle in the
   long-press overlay.
3. **`pi-dash` CLI:** kept for SSH-side brightness get/set and JSON
   metric export.
4. **Alerts:** visual (STATUS strip) + journal + monitoring flag file at
   `~/.local/state/pi_dashboard/alerts.json` (§5).
