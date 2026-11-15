#!/usr/bin/env bash
# Deploy the Swope dashboard (NiceGUI + MediaMTX sidecar) to an Ubuntu host
# as systemd services that start at boot.
#
# Usage:
#   bash deploy.sh [host]            # default host: swope-dev
#
# The remote host is expected to have:
#   - SSH access as obs1 (key auth recommended)
#   - sudo (will prompt for password)
#   - apt + systemd
#
# Idempotent: running again upgrades the deployment in-place.

set -euo pipefail

HOST="${1:-swope-dev}"
SSH_USER="obs1"
INSTALL_DIR="/opt/swope-dashboard"
MEDIAMTX_VERSION="v1.9.0"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NICEGUI_SRC="$SCRIPT_DIR/dome_gui_nicegui.py"
MEDIAMTX_YML="$SCRIPT_DIR/mediamtx.yml"

[[ -f "$NICEGUI_SRC" ]]  || { echo "missing: $NICEGUI_SRC"; exit 1; }
[[ -f "$MEDIAMTX_YML" ]] || { echo "missing: $MEDIAMTX_YML"; exit 1; }

echo "==> Pushing files to $SSH_USER@$HOST"
scp -q "$NICEGUI_SRC" "$MEDIAMTX_YML" "$SSH_USER@$HOST:/tmp/"

echo "==> Running remote install (sudo will prompt)"
ssh -t "$SSH_USER@$HOST" \
    "INSTALL_DIR='$INSTALL_DIR' MEDIAMTX_VERSION='$MEDIAMTX_VERSION' bash -s" \
    <<'REMOTE'
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/swope-dashboard}"
MEDIAMTX_VERSION="${MEDIAMTX_VERSION:-v1.9.0}"

echo "--> Installing OS packages (python venv, curl, ffmpeg)"
sudo apt-get update -qq
# ffmpeg: mediamtx.yml transcodes the NVR's H.265 to H.264 for browsers.
sudo apt-get install -y -qq python3-venv python3-pip curl ca-certificates ffmpeg

echo "--> Creating $INSTALL_DIR (owned by $USER)"
sudo mkdir -p "$INSTALL_DIR"
sudo chown "$USER":"$USER" "$INSTALL_DIR"

echo "--> Installing dashboard files"
install -m 644 /tmp/dome_gui_nicegui.py "$INSTALL_DIR/"
install -m 644 /tmp/mediamtx.yml         "$INSTALL_DIR/"

echo "--> Setting up Python venv"
[ -d "$INSTALL_DIR/venv" ] || python3 -m venv "$INSTALL_DIR/venv"
"$INSTALL_DIR/venv/bin/pip" install --quiet --upgrade pip
"$INSTALL_DIR/venv/bin/pip" install --quiet nicegui requests

echo "--> Installing MediaMTX $MEDIAMTX_VERSION"
need_download=1
if [ -x "$INSTALL_DIR/mediamtx" ]; then
    cur=$("$INSTALL_DIR/mediamtx" --version 2>/dev/null || true)
    [[ "$cur" == *"${MEDIAMTX_VERSION#v}"* ]] && need_download=0
fi
if [ "$need_download" = 1 ]; then
    case "$(uname -m)" in
        x86_64)         arch=amd64 ;;
        aarch64|arm64)  arch=arm64v8 ;;
        *) echo "Unsupported arch: $(uname -m)"; exit 1 ;;
    esac
    url="https://github.com/bluenviron/mediamtx/releases/download/${MEDIAMTX_VERSION}/mediamtx_${MEDIAMTX_VERSION}_linux_${arch}.tar.gz"
    curl -fsSL "$url" -o /tmp/mediamtx.tar.gz
    tar -xzf /tmp/mediamtx.tar.gz -C /tmp/ mediamtx
    install -m 755 /tmp/mediamtx "$INSTALL_DIR/mediamtx"
    rm -f /tmp/mediamtx.tar.gz /tmp/mediamtx
fi

echo "--> Writing systemd units"
sudo tee /etc/systemd/system/swope-mediamtx.service >/dev/null <<UNIT
[Unit]
Description=Swope MediaMTX (RTSP -> HLS sidecar for the dashboard)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$INSTALL_DIR
ExecStart=$INSTALL_DIR/mediamtx $INSTALL_DIR/mediamtx.yml
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

sudo tee /etc/systemd/system/swope-dashboard.service >/dev/null <<UNIT
[Unit]
Description=Swope dome status NiceGUI dashboard
After=network-online.target swope-mediamtx.service
Wants=network-online.target swope-mediamtx.service

[Service]
Type=simple
User=$USER
WorkingDirectory=$INSTALL_DIR
Environment=PYTHONUNBUFFERED=1
ExecStart=$INSTALL_DIR/venv/bin/python $INSTALL_DIR/dome_gui_nicegui.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

echo "--> Enabling + (re)starting services"
sudo systemctl daemon-reload
sudo systemctl enable swope-mediamtx.service swope-dashboard.service >/dev/null
sudo systemctl restart swope-mediamtx.service
sudo systemctl restart swope-dashboard.service

# Open the dashboard + HLS ports. Add the rules even while ufw is inactive so
# they are already there if ufw is enabled later. The browser fetches the
# camera streams from :8888 directly, so the page loads without cameras if
# only 8080 is open.
if command -v ufw >/dev/null; then
    sudo ufw allow 8080/tcp comment "Swope dashboard"  >/dev/null
    sudo ufw allow 8888/tcp comment "MediaMTX HLS"     >/dev/null
fi

# Clean up staging files
rm -f /tmp/dome_gui_nicegui.py /tmp/mediamtx.yml

sleep 2
echo
echo "--> swope-mediamtx status:"
systemctl --no-pager --lines=0 status swope-mediamtx.service | sed -n '1,4p'
echo "--> swope-dashboard status:"
systemctl --no-pager --lines=0 status swope-dashboard.service | sed -n '1,4p'

echo
echo "Dashboard:  http://$(hostname -f 2>/dev/null || hostname):8080"
echo "MediaMTX:   http://$(hostname -f 2>/dev/null || hostname):8888"
REMOTE

echo
echo "==> Done. Useful commands on the host:"
echo "    sudo systemctl status swope-dashboard"
echo "    sudo systemctl status swope-mediamtx"
echo "    sudo journalctl -u swope-dashboard -f"
echo "    sudo journalctl -u swope-mediamtx -f"
