# The current wallpaper as a banner, with the time and the session buttons laid over it.
import os
import time
from pathlib import Path

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from cards import Card, Cover, icon, label


FADE = ((0, 0.8), (0.4, 0.7), (1, 0))


class Backdrop(Gtk.Stack):
    """A cover, or the wallpaper without one, blurred over the whole panel."""
    SIZE = 24

    def __init__(self, wallpaper: str) -> None:
        super().__init__(css_classes=["backdrop"], overflow=Gtk.Overflow.HIDDEN, transition_duration=400,
                         transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.wallpaper = wallpaper
        self.pictures = [Gtk.Picture(can_shrink=True) for _ in range(2)]
        for picture in self.pictures:
            self.add_child(picture)
        self.shown: object = None

    def show(self, cover: Gdk.Texture | None) -> None:
        source = cover or os.path.realpath(self.wallpaper)
        if source == self.shown:
            return
        self.shown = source
        try:
            pixels = (Gdk.pixbuf_get_from_texture(cover) if cover else
                      GdkPixbuf.Pixbuf.new_from_file_at_scale(source, self.SIZE * 4, -1, True))
        except GLib.Error:
            return
        # Shrunk to a few pixels and stretched again, which blurs once instead of on every frame.
        for size in (self.SIZE // 3, self.SIZE, self.SIZE * 4):
            pixels = pixels.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR)
        self.pictures.reverse()
        self.pictures[0].set_paintable(Cover(Gdk.Texture.new_for_pixbuf(pixels)))
        self.set_visible_child(self.pictures[0])


class Hero(Card):
    name = "hero"

    def build(self) -> None:
        self.widget.set_overflow(Gtk.Overflow.HIDDEN)
        self.picture = Gtk.Picture(can_shrink=True)
        self.picture.set_size_request(-1, self.ctx.px(11))
        overlay = Gtk.Overlay(child=self.picture)
        buttons = Gtk.Box(spacing=2, halign=Gtk.Align.END, valign=Gtk.Align.START, css_classes=["hero-buttons"])
        for glyph, action, tip in (("lock", "session.lock", "Lock"), ("settings", "menu.settings", "Settings"),
                                   ("shutdown", "powermenu.open", "Power")):
            buttons.append(self.button(self.ctx.i(glyph), lambda a=action: self.open(a), "hero-button", tooltip=tip))

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.END, css_classes=["hero-text"])
        self.time = label("", "hero-time")
        text.append(self.time)
        # One row, so the date and the weather share a baseline.
        line = Gtk.Box(spacing=self.ctx.px(0.4))
        self.date = label("", "hero-line")
        self.glyph = icon("", "hero-sky")
        self.weather = label("", "hero-line", ellipsize=False)
        for widget in (self.date, self.glyph, self.weather):
            line.append(widget)
        text.append(line)
        overlay.add_overlay(text)
        overlay.add_overlay(buttons)
        self.box.append(overlay)
        self.shown = None

    def open(self, action: str) -> None:
        self.ctx.close()
        if self.services:
            self.services.actions.run(action)

    def load(self) -> None:
        path = os.path.realpath(self.ctx.wallpaper) if self.ctx.wallpaper else ""
        if path == self.shown:
            return
        self.shown = path
        try:
            # Scaled on load: a 4K wallpaper decoded whole would hold up the first frame.
            pixels = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, self.ctx.px(80), -1, True)
            self.picture.set_paintable(Cover(Gdk.Texture.new_for_pixbuf(pixels), FADE))
        except GLib.Error:
            self.picture.set_paintable(None)

    def update(self, state: dict) -> None:
        self.load()
        now = state.get("now") or time.localtime()
        self.time.set_label(time.strftime("%H:%M", now))
        self.date.set_label(time.strftime("%A, %-d %B", now))
        data = state.get("weather")
        self.glyph.set_label(self.ctx.i(f"weather_{data['kind']}") if data else "")
        self.weather.set_label(data["temp"] if data else "")
