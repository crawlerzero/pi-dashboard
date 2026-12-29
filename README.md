# pi-dashboard

Green-phosphor heads-up display for the Raspberry Pi 7-inch touchscreen
(800×480). Renders directly to `/dev/fb0` — no X, no Wayland, no SDL.
Steady-state CPU cost is ~5% of one core (on-demand rendering).

See [PLAN.md](PLAN.md) for the full design.

## Install

```bash
git clone <this repo> pi_dashboard && cd pi_dashboard
python3 -m venv .venv
.venv/bin/pip install -e .
```

Run it:

```bash
.venv/bin/python -m pi_dashboard              # run forever
.venv/bin/python -m pi_dashboard --duration 30 --crt full
```

Or install it as a systemd service (see [Service](#service) below).

## Requirements

- Raspberry Pi (or any Linux box) with a framebuffer display; tested
  on the official 7-inch touchscreen (800×480, 16bpp, ft5x06 touch)
- Python 3.11+
- The user running it needs read/write access to the framebuffer
  (usually the `video` group), the backlight sysfs node, and the touch
  device (usually the `input` group)

## Configuration

`~/.config/pi_dashboard/config.toml` (or `$XDG_CONFIG_HOME/pi_dashboard/
config.toml`, or `$PI_DASH_CONFIG`). Missing file → built-in defaults.
Unknown keys are ignored, so the file can carry notes.

| Key | Default | Meaning |
|---|---|---|
| `width` / `height` | `800` / `480` | Expected framebuffer size (warning only) |
| `rotate_180` | `true` | Pre-rotate the scene (panel mounted upside-down) |
| `refresh_seconds` | `2.0` | Data refresh interval |
| `mounts` | `["/", "/boot/firmware"]` | Filesystems to monitor; configured mounts that are not mounted show as `OFFLINE` (e.g. a periodically powered-on external drive) |
| `font_path` | auto | Monospace TTF; auto = DejaVu, then any `*Mono*.ttf` |
| `font_size` | `13` | Font pixel size (grid reflows from measured metrics) |
| `fb_path` | `/dev/fb0` | Framebuffer device |
| `touch_path` | auto | Touch node; auto = first `event*` with multitouch |
| `crt_preset` | `"subtle"` | `off` / `subtle` / `full` phosphor post-FX |
| `brightness` | unset | Backlight level applied at startup |
| `hide_cursor` | `true` | Hide the tty1 console cursor (needs root) |

## Touch controls

- **Long-press anywhere** (~0.6 s) — open the control overlay
- **Drag left/right** (overlay open) — set backlight brightness; saved
  to config on close and applied at startup
- **Tap inside the panel** — cycle CRT preset (subtle → full → off);
  also persisted
- **Tap outside the panel** — close the overlay
- **Tap the status strip** (bottom row) — dismiss active alerts
  (display only; the monitoring flag file always reflects reality)

## pi-dash (SSH-side CLI)

```bash
pi-dash brightness          # read the backlight level
pi-dash brightness 128      # set it (also persisted to config)
pi-dash metrics             # all dashboard metrics as JSON
```

## Monitoring

While any alert is active, the app writes
`~/.local/state/pi_dashboard/alerts.json` (or
`$XDG_STATE_HOME/pi_dashboard/alerts.json`):

```json
{"ts": 1797638171.06, "alerts": ["CRIT disk / 95%"]}
```

The file is rewritten only when the alert set changes and removed when
all alerts clear. Monitoring just checks for a non-empty `alerts`
array.

## Service

Two deployment modes, both installed by `./install.sh`:

- **User service (default, no root):** `./install.sh` installs
  `~/.config/systemd/user/pi-dashboard.service`, running from the
  repository's venv. For headless boot without a login:
  `sudo loginctl enable-linger $USER`.
- **System service (root, kiosk):** `./install.sh --system` deploys a
  self-contained copy to `/opt/pi-dashboard` (root-owned, outside any
  user directory), with config in `/etc/pi_dashboard/config.toml` and
  state in `/var/lib/pi_dashboard/` (FHS layout via XDG variables).
  It also masks `getty@tty1` so the console cursor never blinks over
  the HUD (reversible: `sudo systemctl unmask getty@tty1`).

```bash
./install.sh --stop         # remove the installed service(s)
journalctl -u pi-dashboard -f        # system service logs
journalctl --user -u pi-dashboard -f # user service logs
```

With the system service, the matching CLI is
`sudo /opt/pi-dashboard/.venv/bin/pi-dash …` (it reads the same
`/etc/pi_dashboard/config.toml`).

## Kiosk note: console cursor

A getty on the display's VT draws a blinking cursor over the HUD, and
it re-enables itself on every re-prompt (escape-sequence hides don't
stick). On a dedicated kiosk display, mask it:

```bash
sudo systemctl mask getty@tty1
```

## Development

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/ruff check src tests
.venv/bin/pytest
```

`diag_touch.py` is a field diagnostic: it logs raw input events and
derived gestures to `/tmp/touch_diag.log` while you touch the panel.

## Secrets

None required. Machine-specific settings live in the config file
(outside this repository); future secrets belong in a gitignored
`.env` (see `.env.example`).
