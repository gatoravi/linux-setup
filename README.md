# linux-setup

Small tools and configs for an Ubuntu (GNOME, Wayland) desktop, especially for
people coming from a Mac.

| Component | What it does |
|---|---|
| [`screenshot-dock/`](screenshot-dock) | macOS-style floating thumbnail after each screenshot, in the bottom-right corner. Drag it into any app (chat apps, browsers, terminals) or click to open. |
| [`keyd/`](keyd) | Mac-style Cmd key with [keyd](https://github.com/rvaiya/keyd): Cmd+C/V/X copy/paste/cut everywhere, with terminal-safe overrides so Ctrl+C still stops processes. |
| [`udev/`](udev) | Lets the logged-in user control an ASRock Polychrome RGB controller (for OpenRGB) without root. |
| [`claude-sessions/`](claude-sessions) | Keeps [Claude Code](https://claude.com/claude-code) sessions running in tmux across reboots, and a clickable tmux popup (prefix + S) that lists them with folder, context use, prompt-cache time left, status and cost. |
| [`bluetooth/`](bluetooth) | Dual boot: copies a Bluetooth pairing key from Windows into Linux, so one device works in both OSes without re-pairing. |

## Install

```bash
git clone https://github.com/gatoravi/linux-setup ~/projects/linux-setup
cd ~/projects/linux-setup
./install.sh screenshot-dock keyd udev bluetooth claude-sessions   # pick the ones you want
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

## claude-sessions

- **Save:** a systemd user timer runs `claude-sessions save` every 2 minutes. It records each tmux
  window running claude (session, window index and name, folder, session id) in
  `~/.local/state/claude-sessions/snapshot.json`. It finds sessions through Claude Code's per-process
  registry in `~/.claude/sessions/<pid>.json`, which is internal and could change. A save that finds
  no sessions (e.g. during shutdown) leaves the snapshot alone.
- **Restore:** at login, `~/.config/autostart/claude-sessions.desktop` opens GNOME Terminal and
  recreates the missing windows, each running `claude --resume <id>` in its folder, then attaches.
  `claude-sessions forget` skips the next restore.
- **macOS:** `./install.sh claude-sessions` also works on a Mac (needs `brew install tmux jq`; run
  Claude inside tmux in iTerm). Instead of systemd and GNOME autostart it installs two launchd agents
  in `~/Library/LaunchAgents`: `com.gatoravi.claude-sessions-save` (every 120 s) and
  `com.gatoravi.claude-sessions-restore` (at login it uses `osascript` to open an iTerm window running
  `claude-sessions attach`; macOS asks once to allow controlling iTerm). Logs go to
  `~/Library/Logs/claude-sessions.log`. Undo: `launchctl bootout gui/$(id -u)/<label>` and delete the plist.
  Setting up another Mac, after cloning this repo to `~/projects/linux-setup`:
  1. `./install.sh claude-sessions` (`~/.local/bin` must be on your `PATH`).
  2. Add the `~/.tmux.conf` lines below, then `tmux source-file ~/.tmux.conf`.
  3. `cp claude-sessions/statusline.py ~/.claude/` (merge it if you already have one), and put this in
     `~/.claude/settings.json`:
     `"statusLine": {"type": "command", "command": "/usr/bin/python3 -I ~/.claude/statusline.py"}`
  4. Start Claude inside tmux. At the first restore, allow controlling iTerm.
- **Sessions tab:** tmux window 0, `sessions`, runs `claude-sessions dash`: the table refreshes every
  3 s, waiting sessions in yellow, and clicking a row (or pressing its number) jumps to that window.
  The login restore creates it; `claude-sessions dash-window NAME` adds it by hand, moving other windows right.
  The header row names the columns:

  | Column | Meaning |
  |---|---|
  | TAB | tmux window index and name |
  | FOLDER | the session's working directory |
  | CONTEXT | tokens in use / context window size, and percent used |
  | CACHE | time until the prompt cache expires (`cache cold` once it has) |
  | STATUS | `busy`, `running` (a shell command), `WAITING` (needs you) or `idle` |
  | COST | session cost so far, from the status line script (`$?` without it) |
  | TITLE | the session's name in Claude Code |

- **Pick:** `claude-sessions ls` prints the table; `claude-sessions pick` shows it as a tmux menu.
  Click a row, or press its number, to jump there. Bind it in `~/.tmux.conf`:
  ```
  set -g mouse on
  bind S run-shell -b "$HOME/.local/bin/claude-sessions pick '#{client_name}'"
  # optional: open the dashboard as the first tab of every new tmux session
  set-hook -g session-created "run-shell -b \"sleep 5; $HOME/.local/bin/claude-sessions dash-window '#{hook_session_name}'\""
  ```
  Context and cost come from a few lines added to the Claude Code status line script, which saves
  `session_id`, `cost.total_cost_usd` and the context size to `~/.cache/claude-sessions/status/<id>.json`
  (see `statusline.py`, or the end of `statusline.sh.example`, in `claude-sessions/`). Without it, context comes from the
  transcript and cost shows `$?`. Cache time left assumes a 1-hour prompt-cache lifetime
  (`CACHE_TTL` in the script).

## bluetooth

`sudo sync-bt-key-from-windows [DEVICE_MAC]`. Settings come from `~/.config/sync-bt-key.conf`
(`DEVICE`, `ADAPTER`, `WIN_PART`); see the script header. Needs `ntfs-3g` and `chntpw`.
The Windows partition is mounted read-only.
