#!/usr/bin/env python3
"""screenshot-dock: macOS-style floating thumbnail for new screenshots.

Watches a folder (default ~/Desktop/Screenshots). Each new PNG pops up a small
thumbnail in the bottom-right corner that you can drag into other apps (it is a
text/uri-list drag source: file managers, Claude desktop, browsers, terminals).
Click opens the image; the x closes it; it hides after TIMEOUT seconds unless the
pointer is over it. Several screenshots stack upward.

GNOME on Wayland doesn't let native Wayland clients position their windows,
so this runs on XWayland (GDK_BACKEND=x11) with GTK 3, where move() works.
Mutter passes drags from XWayland windows to Wayland clients.

Usage: screenshot-dock.py [--dir DIR] [--timeout SECONDS] [--test FILE]
"""
import argparse
import os
import sys
import time

os.environ.setdefault("GDK_BACKEND", "x11")

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

THUMB_W, THUMB_H = 240, 160
MARGIN, GAP = 16, 10
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")

CSS = b"""
.shot { background: #2b2b2b; border: 1px solid #555; border-radius: 8px; padding: 6px; }
.shot label { color: #ddd; font-size: 9pt; }
.close { min-width: 20px; min-height: 20px; padding: 0; border-radius: 10px;
         background: rgba(0,0,0,0.65); color: white; border: none; }
"""


VERBOSE = False

# Bytes a complete file ends with, per format (webp has no trailer: waits for changes-done).
TRAILERS = {".png": b"IEND\xaeB`\x82", ".jpg": b"\xff\xd9", ".jpeg": b"\xff\xd9"}


def is_complete(path):
    trailer = TRAILERS.get(os.path.splitext(path)[1].lower())
    if trailer is None:
        return False
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            if fh.tell() < 64:
                return False
            fh.seek(-len(trailer), os.SEEK_END)
            return fh.read() == trailer
    except OSError:
        return False


def log(msg):
    if VERBOSE:
        print(f"{time.strftime('%H:%M:%S')}.{int(time.time() * 1000) % 1000:03d} {msg}", flush=True)


class Thumb(Gtk.Window):
    def __init__(self, dock, path):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.dock, self.path = dock, path
        self.uri = Gio.File.new_for_path(path).get_uri()
        self.hovered = self.dragging = self.pressed = False
        self.timer = 0

        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.stick()

        pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, THUMB_W, THUMB_H, True)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.get_style_context().add_class("shot")
        box.pack_start(Gtk.Image.new_from_pixbuf(pix), False, False, 0)
        name = Gtk.Label(label=os.path.basename(path), xalign=0)
        name.set_ellipsize(3)  # Pango.EllipsizeMode.END
        name.set_max_width_chars(30)
        box.pack_start(name, False, False, 0)

        ev = Gtk.EventBox()
        ev.add(box)
        ev.set_tooltip_text("Drag into an app · click to open")

        # Drag source: file URI (apps attach the file); plain text gives the path.
        ev.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [], Gdk.DragAction.COPY)
        ev.drag_source_add_uri_targets()
        ev.drag_source_add_text_targets()
        ev.drag_source_set_icon_pixbuf(
            pix.scale_simple(max(1, pix.get_width() // 2), max(1, pix.get_height() // 2),
                             GdkPixbuf.InterpType.BILINEAR))
        ev.connect("drag-data-get", self.on_drag_data_get)
        ev.connect("drag-begin", self.on_drag_begin)
        ev.connect("drag-end", self.on_drag_end)
        ev.connect("button-press-event", self.on_press)
        ev.connect("button-release-event", self.on_release)

        close = Gtk.Button(label="×")
        close.get_style_context().add_class("close")
        close.set_halign(Gtk.Align.END)
        close.set_valign(Gtk.Align.START)
        close.set_margin_top(10)
        close.set_margin_end(10)
        close.connect("clicked", lambda *_: self.dismiss())

        overlay = Gtk.Overlay()
        overlay.add(ev)
        overlay.add_overlay(close)
        self.add(overlay)

        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("enter-notify-event", self.on_enter)
        self.connect("leave-notify-event", self.on_leave)
        self.arm_timer()

    # --- timing -----------------------------------------------------------
    def arm_timer(self):
        self.cancel_timer()
        if self.dock.timeout > 0:
            self.timer = GLib.timeout_add(int(self.dock.timeout * 1000), self.on_timeout)

    def cancel_timer(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def on_timeout(self):
        self.timer = 0
        if self.hovered or self.dragging:
            self.arm_timer()
        else:
            self.dismiss()
        return False

    def on_enter(self, _w, ev):
        if ev.detail != Gdk.NotifyType.INFERIOR:
            self.hovered = True
            self.cancel_timer()

    def on_leave(self, _w, ev):
        if ev.detail != Gdk.NotifyType.INFERIOR:
            self.hovered = False
            if not self.dragging:
                self.arm_timer()

    # --- drag and click ---------------------------------------------------
    def on_drag_data_get(self, _w, _ctx, sel, _info, _time):
        if sel.get_target().name() in ("text/uri-list",):
            sel.set_uris([self.uri])
        else:
            sel.set_text(self.path, -1)

    def on_drag_begin(self, *_):
        self.dragging = True
        self.cancel_timer()

    def on_drag_end(self, *_):
        self.dragging = False
        self.arm_timer()

    def on_press(self, _w, ev):
        self.pressed = ev.button == 1

    def on_release(self, _w, ev):
        if self.pressed and ev.button == 1 and not self.dragging:
            Gio.AppInfo.launch_default_for_uri(self.uri, None)
            self.dismiss()
        self.pressed = False

    def dismiss(self):
        self.cancel_timer()
        self.dock.remove(self)
        self.destroy()


class Dock:
    def __init__(self, folder, timeout):
        self.folder, self.timeout = folder, timeout
        self.thumbs = []
        self.seen = set()
        self.pending = {}  # path -> monotonic time polling started

        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        os.makedirs(folder, exist_ok=True)
        self.monitor = Gio.File.new_for_path(folder).monitor_directory(
            Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.monitor.connect("changed", self.on_changed)

    def on_changed(self, _mon, f, other, event):
        E = Gio.FileMonitorEvent
        log(f"event {event.value_nick} {f.get_basename() if f else ''} -> {other.get_basename() if other else ''}")
        if event in (E.CREATED, E.CHANGED, E.CHANGES_DONE_HINT):
            target = f
        elif event in (E.MOVED_IN, E.RENAMED):
            target = other if (event == E.RENAMED and other) else f
        else:
            return
        path = target.get_path() if target else None
        if not path or not path.lower().endswith(IMAGE_EXTS) or os.path.basename(path).startswith("."):
            return
        if path in self.seen or path in self.pending:
            return
        if event == E.CHANGES_DONE_HINT or event in (E.MOVED_IN, E.RENAMED):
            # Writer is done (or the file arrived whole): show now.
            GLib.timeout_add(50, self.show, path)
            return
        # gnome-shell's write gives no CLOSE_WRITE, so GLib's changes-done-hint
        # only comes ~2 s late. Poll until the image's end marker is on disk.
        self.pending[path] = time.monotonic()
        GLib.timeout_add(50, self.poll_complete, path)

    def poll_complete(self, path):
        started = self.pending.get(path)
        if started is None or path in self.seen:
            self.pending.pop(path, None)
            return False
        if is_complete(path):
            self.pending.pop(path, None)
            self.show(path)
            return False
        if time.monotonic() - started > 10:
            self.pending.pop(path, None)  # give up; changes-done-hint will still show it
            return False
        return True  # poll again in 50 ms

    def show(self, path):
        if path in self.seen or not os.path.isfile(path):
            return False
        self.seen.add(path)
        try:
            t = Thumb(self, path)
        except GLib.Error as e:
            print(f"screenshot-dock: can't load {path}: {e.message}", file=sys.stderr)
            return False
        self.thumbs.append(t)
        t.show_all()
        self.layout()
        log(f"shown {os.path.basename(path)} (file mtime {time.time() - os.path.getmtime(path):.2f}s ago)")
        return False

    def remove(self, t):
        if t in self.thumbs:
            self.thumbs.remove(t)
            self.layout()

    def layout(self):
        """Stack thumbnails upward from the bottom-right of the work area."""
        display = Gdk.Display.get_default()
        mon = display.get_primary_monitor() or display.get_monitor(0)
        wa = mon.get_workarea()
        y = wa.y + wa.height - MARGIN
        for t in reversed(self.thumbs):  # newest at the bottom
            w, h = t.get_size()
            y -= h
            t.move(wa.x + wa.width - w - MARGIN, y)
            y -= GAP


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", default=os.path.expanduser("~/Desktop/Screenshots"))
    ap.add_argument("--timeout", type=float, default=8.0, help="seconds; 0 = stay until dismissed")
    ap.add_argument("--test", metavar="FILE", help="show FILE once at startup, to try it out")
    ap.add_argument("-v", "--verbose", action="store_true", help="log folder events with timestamps")
    args = ap.parse_args()
    global VERBOSE
    VERBOSE = args.verbose

    dock = Dock(args.dir, args.timeout)
    if args.test:
        GLib.idle_add(dock.show, os.path.abspath(args.test))
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 15, Gtk.main_quit)  # SIGTERM
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 2, Gtk.main_quit)   # SIGINT
    Gtk.main()


if __name__ == "__main__":
    main()
