# linux-setup

Small tools and configs for an Ubuntu (GNOME, Wayland) desktop, especially for
people coming from a Mac.

| Component | What it does |
|---|---|
| [`screenshot-dock/`](screenshot-dock) | macOS-style floating thumbnail after each screenshot, in the bottom-right corner. Drag it into any app (chat apps, browsers, terminals) or click to open. |
| [`keyd/`](keyd) | Mac-style Cmd key with [keyd](https://github.com/rvaiya/keyd): Cmd+C/V/X copy/paste/cut everywhere, with terminal-safe overrides so Ctrl+C still stops processes. |
| [`udev/`](udev) | Lets the logged-in user control an ASRock Polychrome RGB controller (for OpenRGB) without root. |
| [`bluetooth/`](bluetooth) | Dual boot: copies a Bluetooth pairing key from Windows into Linux, so one device works in both OSes without re-pairing. |

## Install

```bash
git clone https://github.com/gatoravi/linux-setup ~/projects/linux-setup
cd ~/projects/linux-setup
./install.sh screenshot-dock keyd udev bluetooth   # pick the ones you want
```

User-level files are symlinked, so `git pull` updates them. Files in `/etc` (keyd, udev) are
copied with `sudo`, so re-run `./install.sh keyd` after changing them.

## screenshot-dock

Watches `~/Desktop/Screenshots` (change with `--dir`). A new PNG/JPEG shows a thumbnail as soon
as the file is complete. It checks for the format's end marker instead of waiting for GLib's
`changes-done-hint`, which arrives about 2 s late for files that gnome-shell writes. It hides after 8 s
(`--timeout`, 0 = never) unless the pointer is over it.

It runs on XWayland with GTK 3 (`GDK_BACKEND=x11`) because GNOME doesn't let native Wayland
windows choose where they appear. Drags still reach Wayland apps.

Needs `python3-gi` and `gir1.2-gtk-3.0` (installed by default on Ubuntu).

```bash
systemctl --user restart screenshot-dock     # after editing
journalctl --user -u screenshot-dock         # logs (add -v to ExecStart for event timing)
screenshot-dock --test some.png              # try it by hand
```

## bluetooth

`sudo sync-bt-key-from-windows [DEVICE_MAC]`. Settings come from `~/.config/sync-bt-key.conf`
(`DEVICE`, `ADAPTER`, `WIN_PART`); see the script header. Needs `ntfs-3g` and `chntpw`.
The Windows partition is mounted read-only.
