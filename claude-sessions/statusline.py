import json, sys

def k(n):
    return f"{n/1e6:.1f}M" if n >= 1e6 else f"{n/1000:.0f}k"

try:
    d = json.load(sys.stdin)
except ValueError:
    sys.exit(0)

cw = d.get("context_window") or {}
u = cw.get("current_usage") or {}
used = sum(u.get(f) or 0 for f in
           ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
size = cw.get("context_window_size") or 0
pct = cw.get("used_percentage")
if pct is None:
    pct = 100 * used / size if size else 0
cost = (d.get("cost") or {}).get("total_cost_usd") or 0
model = (d.get("model") or {}).get("display_name") or ""

import os
folder = (d.get("workspace") or {}).get("current_dir") or d.get("cwd") or ""
home = os.path.expanduser("~")
if folder == home or folder.startswith(home + "/"):
    folder = "~" + folder[len(home):]

parts = [folder] if folder else []
if model:
    parts.append(model)
parts.append(f"context {k(used)}/{k(size)} ({pct:.0f}%)" if size else "context --")
parts.append(f"${cost:.2f}")
print(" | ".join(parts))

# Per-session snapshot for `claude-sessions` (context and cost as Claude Code reports them).
# Never let a problem here break the status line.
sid = d.get("session_id")
if sid:
    try:
        import time
        sdir = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(home, ".cache"),
                            "claude-sessions", "status")
        os.makedirs(sdir, exist_ok=True)
        tmp = os.path.join(sdir, f"{sid}.{os.getpid()}.tmp")
        with open(tmp, "w") as fh:
            json.dump({"session_id": sid, "model": model or None,
                       "cost": (d.get("cost") or {}).get("total_cost_usd"),
                       "ctx": used or None, "size": size or None, "at": time.time()}, fh)
        os.replace(tmp, os.path.join(sdir, f"{sid}.json"))
    except OSError:
        pass
