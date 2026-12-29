#!/usr/bin/env bash
# Install components from this repo. User-level parts are symlinked, so editing the
# repo changes the live setup; /etc files are copied (they need root).
# Usage: ./install.sh [screenshot-dock] [keyd] [udev] [bluetooth] [claude-sessions]   (no args = list)
# On macOS only claude-sessions applies (launchd + iTerm).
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

claude_sessions_macos() {
  # launchd instead of systemd + GNOME autostart. Undo:
  #   for j in save restore; do launchctl bootout gui/$(id -u)/com.gatoravi.claude-sessions-$j; \
  #     rm ~/Library/LaunchAgents/com.gatoravi.claude-sessions-$j.plist; done
  command -v tmux >/dev/null || { echo "tmux not installed (brew install tmux)" >&2; return 1; }
  mkdir -p ~/.local/bin ~/Library/LaunchAgents ~/Library/Logs
  ln -sfn "$R/claude-sessions/claude-sessions" ~/.local/bin/claude-sessions
  for j in save restore; do
    local label=com.gatoravi.claude-sessions-$j dst=~/Library/LaunchAgents/com.gatoravi.claude-sessions-$j.plist
    sed "s|HOME_DIR|$HOME|g" "$R/claude-sessions/$label.plist" > "$dst"
    launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
    # bootstrap runs the restore job once now (RunAtLoad); it does nothing if no session is missing
    launchctl bootstrap "gui/$(id -u)" "$dst"
  done
  ~/.local/bin/claude-sessions save
  echo "claude-sessions: saving every 2 min (launchd); restores in iTerm at login"
}

claude_sessions() {
  [ "$(uname)" = Darwin ] && { claude_sessions_macos; return; }
  mkdir -p ~/.local/bin ~/.config/systemd/user ~/.config/autostart
  ln -sfn "$R/claude-sessions/claude-sessions" ~/.local/bin/claude-sessions
  ln -sfn "$R/claude-sessions/claude-sessions-save.service" ~/.config/systemd/user/claude-sessions-save.service
  ln -sfn "$R/claude-sessions/claude-sessions-save.timer" ~/.config/systemd/user/claude-sessions-save.timer
  cp "$R/claude-sessions/claude-sessions.desktop" ~/.config/autostart/claude-sessions.desktop
  systemctl --user daemon-reload
  systemctl --user enable --now claude-sessions-save.timer
  ~/.local/bin/claude-sessions save
  echo "claude-sessions: saving every 2 min; restores at login"
}

[ $# -gt 0 ] || { echo "Usage: $0 screenshot-dock|keyd|udev|bluetooth|claude-sessions ..."; exit 0; }
for c in "$@"; do
  case $c in
    screenshot-dock) screenshot_dock ;;
    keyd) keyd ;;
    udev) udev ;;
    bluetooth) bluetooth ;;
    claude-sessions) claude_sessions ;;
    *) echo "unknown component: $c" >&2; exit 1 ;;
  esac
done
