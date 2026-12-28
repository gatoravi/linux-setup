#!/usr/bin/env bash
# Copy a Bluetooth pairing key from Windows into Linux so a device works in both OSes.
# Pair the device in Linux first, then in Windows, then boot Linux and run:
#   sudo sync-bt-key-from-windows.sh [DEVICE_MAC]
#
# Settings (any can be set in the environment or in the config file):
#   DEVICE    MAC of the Bluetooth device (or pass it as the first argument)
#   ADAPTER   MAC of this machine's Bluetooth adapter (auto-detected if there is only one)
#   WIN_PART  Windows C: partition, best as /dev/disk/by-uuid/... (NVMe names can swap between boots)
# Config file: $SYNC_BT_CONF, default ~/.config/sync-bt-key.conf of the user who ran sudo,
# as shell VAR="value" lines.
# Needs: ntfs-3g, chntpw (for reged).
set -euo pipefail

user_home=$(getent passwd "${SUDO_USER:-$USER}" | cut -d: -f6)
CONF="${SYNC_BT_CONF:-$user_home/.config/sync-bt-key.conf}"
# shellcheck source=/dev/null
[ -f "$CONF" ] && . "$CONF"

DEVICE="${1:-${DEVICE:-}}"
[ -n "$DEVICE" ] || { echo "Usage: $0 DEVICE_MAC (or set DEVICE in $CONF)" >&2; exit 1; }
if [ -z "${ADAPTER:-}" ]; then
  mapfile -t adapters < <(ls /var/lib/bluetooth 2>/dev/null | grep -E '^([0-9A-F]{2}:){5}[0-9A-F]{2}$' || true)
  [ ${#adapters[@]} -eq 1 ] || { echo "Set ADAPTER (found ${#adapters[@]} adapters in /var/lib/bluetooth)." >&2; exit 1; }
  ADAPTER=${adapters[0]}
fi
[ -n "${WIN_PART:-}" ] || { echo "Set WIN_PART to the Windows partition, e.g. /dev/disk/by-uuid/XXXX (see lsblk -f)." >&2; exit 1; }
MNT="$(mktemp -d)"

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo." >&2; exit 1; }

INFO="/var/lib/bluetooth/$ADAPTER/$DEVICE/info"
[ -f "$INFO" ] || { echo "No Linux pairing for $DEVICE. Pair it in Linux first." >&2; exit 1; }

cleanup() { umount "$MNT" 2>/dev/null || true; rmdir "$MNT"; }
trap cleanup EXIT

# Read-only, so a hibernated/Fast Startup Windows is never touched
mount -t ntfs-3g -o ro "$WIN_PART" "$MNT"
HIVE="$MNT/Windows/System32/config/SYSTEM"

a=$(echo "$ADAPTER" | tr -d : | tr A-F a-f)
d=$(echo "$DEVICE" | tr -d : | tr A-F a-f)
REG="$(mktemp)"
reged -x "$HIVE" 'HKEY_LOCAL_MACHINE\SYSTEM' "\\ControlSet001\\Services\\BTHPORT\\Parameters\\Keys\\$a" "$REG" >/dev/null

# Join continuation lines, find "<device>"=hex:..., strip to bare uppercase hex
KEY=$(sed -e ':a;/\\$/{N;s/\\\n *//;ba}' "$REG" | grep -i "^\"$d\"=hex:" | cut -d: -f2- | tr -d ', \r' | tr a-f A-F || true)
rm -f "$REG"

[ ${#KEY} -eq 32 ] || { echo "No Windows key found for $DEVICE. Did you pair it in Windows?" >&2; exit 1; }

cp "$INFO" "$INFO.bak"
sed -i "/^\[LinkKey\]/,/^\[/ s/^Key=.*/Key=$KEY/" "$INFO"
systemctl restart bluetooth

echo "Done: Linux now uses the Windows key for $DEVICE (backup at $INFO.bak)."
