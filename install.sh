#!/usr/bin/env bash
# Install components from this repo. User-level parts are symlinked, so editing the
# repo changes the live setup; /etc files are copied (they need root).
# Usage: ./install.sh [screenshot-dock] [keyd] [udev] [bluetooth]   (no args = list)
set -euo pipefail
R=$(cd "$(dirname "$0")" && pwd)

screenshot_dock() {
  mkdir -p ~/.local/bin ~/.config/systemd/user
  ln -sfn "$R/screenshot-dock/screenshot-dock.py" ~/.local/bin/screenshot-dock
  ln -sfn "$R/screenshot-dock/screenshot-dock.service" ~/.config/systemd/user/screenshot-dock.service
  systemctl --user daemon-reload
  systemctl --user enable --now screenshot-dock.service
  systemctl --user restart screenshot-dock.service
  echo "screenshot-dock: running ($(systemctl --user is-active screenshot-dock))"
}

keyd() {
  command -v keyd >/dev/null || { echo "keyd not installed (sudo apt install keyd)" >&2; return 1; }
  sudo install -m 644 "$R/keyd/default.conf" /etc/keyd/default.conf
  sudo keyd reload
  mkdir -p ~/.config/keyd
  ln -sfn "$R/keyd/app.conf" ~/.config/keyd/app.conf
  echo "keyd: loaded. Per-app overrides need keyd-application-mapper running in your session."
}

udev() {
  sudo install -m 644 "$R/udev/60-asrock-rgb.rules" /etc/udev/rules.d/60-asrock-rgb.rules
  sudo udevadm control --reload && sudo udevadm trigger
  echo "udev: rules installed"
}

bluetooth() {
  mkdir -p ~/.local/bin
  ln -sfn "$R/bluetooth/sync-bt-key-from-windows.sh" ~/.local/bin/sync-bt-key-from-windows
  [ -f ~/.config/sync-bt-key.conf ] || echo "bluetooth: create ~/.config/sync-bt-key.conf (see the script header)"
  echo "bluetooth: run with  sudo ~/.local/bin/sync-bt-key-from-windows"
}

[ $# -gt 0 ] || { echo "Usage: $0 screenshot-dock|keyd|udev|bluetooth ..."; exit 0; }
for c in "$@"; do
  case $c in
    screenshot-dock) screenshot_dock ;;
    keyd) keyd ;;
    udev) udev ;;
    bluetooth) bluetooth ;;
    *) echo "unknown component: $c" >&2; exit 1 ;;
  esac
done
