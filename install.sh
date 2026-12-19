#!/usr/bin/env bash
# Install pi-dashboard as a systemd service.
#
#   ./install.sh             user service (default; no root required)
#   ./install.sh --system    system service in /opt (root; kiosk mode)
#   ./install.sh --stop      remove the installed service(s)
#
# Requires: Python 3.11+ and, for --system, sudo.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE=pi-dashboard
MODE="${1:-}"

case "$MODE" in
--stop)
    systemctl --user disable --now "$SERVICE" 2>/dev/null || true
    rm -f "$HOME/.config/systemd/user/$SERVICE.service"
    systemctl --user daemon-reload 2>/dev/null || true
    if [ -f "/etc/systemd/system/$SERVICE.service" ]; then
        sudo systemctl disable --now "$SERVICE" 2>/dev/null || true
        sudo rm -f "/etc/systemd/system/$SERVICE.service"
        sudo systemctl daemon-reload
    fi
    echo "pi-dashboard service removed (config and /opt/pi-dashboard kept)"
    exit 0
    ;;
--system)
    MODE=system
    ;;
"")
    MODE=user
    ;;
-h|--help)
    sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
*)
    echo "unknown option: $MODE (use --system, --stop, or none)" >&2
    exit 2
    ;;
esac

VENV_PYTHON="$REPO_DIR/.venv/bin/python"
[ -x "$VENV_PYTHON" ] || {
    echo "error: $VENV_PYTHON not found"
    echo "       run: python3 -m venv .venv && .venv/bin/pip install -e ."
    exit 1
}

echo "==> installing dependencies (editable, in $REPO_DIR/.venv)"
"$VENV_PYTHON" -m pip install -e "$REPO_DIR" -q

if [ "$MODE" = user ]; then
    UNIT_DIR="$HOME/.config/systemd/user"
    mkdir -p "$UNIT_DIR"
    sed -e "s|__VENV_PYTHON__|$VENV_PYTHON|g" \
        -e "s|__WORKDIR__|$REPO_DIR|g" \
        "$REPO_DIR/systemd/pi-dashboard-user.service.in" \
        > "$UNIT_DIR/$SERVICE.service"
    systemctl --user daemon-reload
    systemctl --user enable --now "$SERVICE"
    echo
    echo "user service running. Journal: journalctl --user -u $SERVICE -f"
    echo "For headless boot (no login): sudo loginctl enable-linger $USER"
else
    DEST=/opt/pi-dashboard
    echo "==> deploying to $DEST (root-owned, self-contained)"
    sudo mkdir -p "$DEST"
    sudo python3 -m venv "$DEST/.venv"
    sudo "$DEST/.venv/bin/pip" install -q "$REPO_DIR"
    if git -C "$REPO_DIR" rev-parse --short HEAD >/dev/null 2>&1; then
        echo "$(git -C "$REPO_DIR" rev-parse --short HEAD) $(date -Is)" \
            | sudo tee "$DEST/DEPLOYED" >/dev/null
    fi

    sudo mkdir -p /etc/pi_dashboard /var/lib/pi_dashboard
    if [ ! -f /etc/pi_dashboard/config.toml ] \
            && [ -f "$HOME/.config/pi_dashboard/config.toml" ]; then
        echo "==> migrating config to /etc/pi_dashboard/config.toml"
        sudo cp "$HOME/.config/pi_dashboard/config.toml" /etc/pi_dashboard/config.toml
    fi

    sudo sed -e "s|__DEST__|$DEST|g" \
        "$REPO_DIR/systemd/pi-dashboard-system.service.in" \
        | sudo tee "/etc/systemd/system/$SERVICE.service" >/dev/null
    sudo systemctl daemon-reload

    echo "==> masking getty@tty1 (kiosk display; reversible: sudo systemctl unmask getty@tty1)"
    [ "$(sudo systemctl is-enabled getty@tty1 2>/dev/null)" = "masked" ] \
        || sudo systemctl mask getty@tty1

    echo "==> stopping manual instances, starting service"
    sudo pkill -f "python -m pi_dashboard" 2>/dev/null || true
    sleep 1
    sudo systemctl enable "$SERVICE"
    sudo systemctl restart "$SERVICE"
    sleep 2
    sudo systemctl status "$SERVICE" --no-pager | head -12
    echo
    echo "system service running. Journal: journalctl -u $SERVICE -f"
    echo "CLI (matches the service config): sudo $DEST/.venv/bin/pi-dash metrics"
fi
