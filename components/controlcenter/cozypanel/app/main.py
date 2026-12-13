#!/usr/bin/env python3
# cozyland control center: a resident layer-shell panel. SIGUSR1 toggles it, so opening costs no process start.
# usage: main.py <build dir> [--preview out.png]
import json
import os
import signal
import sys
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gtk

try:
    gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import Gtk4LayerShell as LayerShell
except (ValueError, ImportError):
    LayerShell = None

try:
    gi.require_version("GLibUnix", "2.0")
    from gi.repository import GLibUnix

    signal_add = GLibUnix.signal_add
except (ValueError, ImportError):
    signal_add = GLib.unix_signal_add

from cards import CARDS, Context

# Until the main loop installs its handlers, a toggle sent during startup must not kill the process.
signal.signal(signal.SIGUSR1, signal.SIG_IGN)
signal.signal(signal.SIGUSR2, signal.SIG_IGN)
unit = Path(sys.argv[1])
preview = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--preview" else None
config = json.loads((unit / "config.json").read_text())
layout = json.loads((unit / "layout.json").read_text())
EDGES = {"top": ("TOP", "RIGHT"), "bottom": ("BOTTOM", "RIGHT"), "left": ("LEFT", "TOP"), "right": ("RIGHT", "TOP")}
# Fixed made-up values, so previews shipped in the repo never show the machine they were taken on.
DEMO = {
    "user": "Cozy", "uptime": "up 2h 41m", "avatar": None, "wifi": (True, "Home"), "bluetooth": True, "dnd": False,
    "mic": (35, False), "volume": (62, False), "brightness": 70, "nightlight": False, "caffeine": True,
    "gaming": False, "profile": ("balanced", ["power-saver", "balanced", "performance"]), "cpu": 12, "memory": 38,
    "disk": 41, "battery": (86, ""), "now": time.strptime("2026-12-13 21:30", "%Y-%m-%d %H:%M"),
    "media_demo": ("Evening Drive", "Lofi Collective", True, 240_000_000, 92_000_000, "Music", "", 1),
}
# SDDM's generic face (256px) when present, so previews show how a real avatar sizes.
FACE = Path("/usr/share/sddm/faces/.face.icon")
if FACE.is_file():
    DEMO["avatar"] = (str(FACE), 0)


class Panel:
    def __init__(self, app: Gtk.Application) -> None:
        self.app = app
        self.anchors = self.placement()
        self.services = self.players = None
        if not preview:
            from media import Players
            from services import Services

            self.services = Services(config["cozy"], Path(config["actions"]), Path(config["state"]))
            self.services.hub.listeners.append(lambda _changed: self.redraw())
            self.players = Players(lambda: GLib.idle_add(self.redraw_media))
        cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "cozyland"
        self.ctx = Context(icons=config["icons"], services=self.services, players=self.players, cache=cache,
                           close=self.hide)
        self.timer = 0
        self.ticks = 0
        self.load_css()
        self.window = self.make_window()
        self.backdrop = None if preview else self.make_backdrop()
        self.redraw()

    @staticmethod
    def placement() -> tuple[str, ...]:
        # "edge" layouts drop from the middle of the bar's edge like a drawer; a side bar has no room for a
        # wide board, so those open from the top. Others sit in the corner beside the bar, or the center.
        if layout.get("placement") == "edge":
            side = config["bar_side"] if config["bar_side"] in ("top", "bottom") else "top"
            return (side.upper(),)
        return EDGES.get(config["popup"], ())

    @property
    def state(self) -> dict:
        return DEMO if preview else self.services.hub.state

    def load_css(self) -> None:
        provider = Gtk.CssProvider()
        provider.load_from_path(str(unit / "style.css"))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)

    def build(self) -> Gtk.Widget:
        grid = Gtk.Grid(css_classes=["panel-grid"], column_homogeneous=layout.get("homogeneous", True),
                        row_spacing=layout.get("spacing", 10), column_spacing=layout.get("spacing", 10))
        self.cards = []
        for spec in layout["cards"]:
            card = CARDS[spec["card"]](self.ctx, spec.get("variant", ""))
            card.widget.set_vexpand(spec.get("expand", False))
            grid.attach(card.widget, spec.get("col", 0), spec.get("row", 0), spec.get("w", 1), spec.get("h", 1))
            self.cards.append(card)
        grid.set_size_request(layout.get("width", 400), -1)
        # Short screens scroll instead of pushing the panel past the edge.
        scroller = Gtk.ScrolledWindow(child=grid, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                      propagate_natural_height=True, propagate_natural_width=True)
        monitor = next(iter(Gdk.Display.get_default().get_monitors()), None)
        if monitor and not preview:
            scroller.set_max_content_height(int(monitor.get_geometry().height * 0.86))
        panel = Gtk.Box(css_classes=["panel", f"style-{config['style']}"], orientation=Gtk.Orientation.VERTICAL)
        panel.append(scroller)
        return panel

    def make_window(self) -> Gtk.Window:
        window = Gtk.Window(application=self.app, title="Control center", decorated=False, resizable=False,
                            css_classes=["cozy-controlcenter"])
        window.set_child(self.build())
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", lambda _c, key, *_: key == Gdk.KEY_Escape and (self.hide() or True))
        window.add_controller(keys)
        if not preview and LayerShell and LayerShell.is_supported():
            LayerShell.init_for_window(window)
            # Hyprland animates by namespace: edge panels slide from their edge, centered ones pop in.
            LayerShell.set_namespace(window, "cozy-controlcenter" if self.anchors else "cozy-controlcenter-center")
            LayerShell.set_layer(window, LayerShell.Layer.OVERLAY)
            LayerShell.set_keyboard_mode(window, LayerShell.KeyboardMode.EXCLUSIVE)
            for edge in self.anchors:
                LayerShell.set_anchor(window, getattr(LayerShell.Edge, edge), True)
                LayerShell.set_margin(window, getattr(LayerShell.Edge, edge), config["gap"])
        return window

    def make_backdrop(self) -> Gtk.Window | None:
        # A clear layer under the panel: a click anywhere outside it closes the panel.
        if not (LayerShell and LayerShell.is_supported()):
            return None
        backdrop = Gtk.Window(application=self.app, decorated=False, css_classes=["cozy-controlcenter-backdrop"])
        LayerShell.init_for_window(backdrop)
        LayerShell.set_namespace(backdrop, "cozy-controlcenter-backdrop")
        LayerShell.set_layer(backdrop, LayerShell.Layer.TOP)
        LayerShell.set_keyboard_mode(backdrop, LayerShell.KeyboardMode.NONE)
        for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
            LayerShell.set_anchor(backdrop, getattr(LayerShell.Edge, edge), True)
        click = Gtk.GestureClick()
        click.connect("released", lambda *_: self.hide())
        backdrop.set_child(Gtk.Box(hexpand=True, vexpand=True))
        backdrop.add_controller(click)
        return backdrop

    def toggle(self) -> bool:
        self.hide() if self.window.get_visible() else self.show()
        return True

    def show(self) -> None:
        if self.window.get_visible():
            return
        # Everything but the cheap file reads is already current, so the first frame has its final size.
        if self.services:
            self.services.local.tick()
        self.redraw()
        if self.backdrop:
            self.backdrop.present()
        self.window.present()
        if not self.timer and not preview:
            self.timer = GLib.timeout_add(1000, self.tick)

    def hide(self) -> None:
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.window.set_visible(False)
        if self.backdrop:
            self.backdrop.set_visible(False)

    def tick(self) -> bool:
        self.ticks += 1
        if self.ticks % 2 == 0:
            self.services.local.tick()
        for card in self.cards:
            card.tick()
        return True

    def redraw(self) -> None:
        state = self.state
        for card in self.cards:
            card.update(state)

    def redraw_media(self) -> bool:
        for card in self.cards:
            if card.name == "media":
                card.update(self.state)
        return False


def snapshot(panel: Panel) -> bool:
    widget = panel.window.get_child()
    width, height = widget.get_width(), widget.get_height()
    shot = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(widget).snapshot(shot, width, height)
    texture = panel.window.get_renderer().render_texture(shot.to_node(), Graphene.Rect().init(0, 0, width, height))
    texture.save_to_png(preview)
    panel.app.quit()
    return False


def activate(app: Gtk.Application) -> None:
    panel = Panel(app)
    app.hold()
    if preview:
        panel.show()
        GLib.timeout_add(1500, snapshot, panel)
    else:
        signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR1, panel.toggle)
        signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR2, lambda: (panel.hide(), True)[1])


def main() -> int:
    app = Gtk.Application(application_id=None if preview else "org.cozyland.ControlCenter",
                          flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect("activate", activate)
    return app.run([sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
