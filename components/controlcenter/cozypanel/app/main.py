#!/usr/bin/env python3
# cozyland control center: a layer-shell panel that stays resident and is shown and hidden through a socket.
# usage: main.py <build dir> [--preview out.png]
import json
import os
import socket
import sys
import threading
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

import system
from cards import CARDS, Context

unit = Path(sys.argv[1])
preview = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--preview" else None
config = json.loads((unit / "config.json").read_text())
layout = json.loads((unit / "layout.json").read_text())
runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "cozyland"
SOCKET = runtime / "controlcenter.sock"
REFRESH_MS = 2000
EDGES = {"top": ("TOP", "RIGHT"), "bottom": ("BOTTOM", "RIGHT"), "left": ("LEFT", "TOP"), "right": ("RIGHT", "TOP")}
# Fixed made-up values, so previews shipped in the repo never show the machine they were taken on.
DEMO = {
    "user": "cozy", "uptime": "up 2h 41m", "wifi": (True, "Home"), "bluetooth": True, "dnd": False,
    "mic": (35, False), "volume": (62, False), "brightness": 70, "nightlight": False, "caffeine": True, "gaming": False,
    "profile": ("balanced", ["power-saver", "balanced", "performance"]), "cpu": 12, "memory": 38, "disk": 41,
    "battery": (86, ""), "now": time.strptime("2026-12-13 21:30", "%Y-%m-%d %H:%M"),
    "media_demo": ("Evening Drive", "Lofi Collective", True, 240_000_000, 92_000_000, "Music", "", 1),
}
PREVIEW_ACTIONS = {"session.lock", "powermenu.open", "audio.mute", "audio.mic_mute", "notifications.dnd", "nightlight.toggle"}


class Collector:
    def __init__(self, actions: system.Actions, caffeine: system.Caffeine) -> None:
        self.actions = actions
        self.caffeine = caffeine
        self.cpu = system.cpu_times()
        self.name = system.user()[1]
        self.avatar = system.avatar()
        self.backlight = system.has_backlight()

    def collect(self) -> dict:
        available = self.actions.available()
        cpu = system.cpu_times()
        state = {
            "user": self.name, "avatar": self.avatar, "uptime": system.uptime(),
            "wifi": system.wifi(), "bluetooth": system.bluetooth(),
            "dnd": system.dnd() if "notifications.dnd" in available else None,
            "volume": system.volume("@DEFAULT_AUDIO_SINK@"), "mic": system.volume("@DEFAULT_AUDIO_SOURCE@"),
            "brightness": system.brightness() if self.backlight else None,
            "caffeine": self.caffeine.on, "profile": system.power_profiles(),
            "cpu": system.cpu_percent(self.cpu, cpu), "memory": system.memory_percent(), "disk": system.disk_percent(),
            "available": available,
        }
        self.cpu = cpu
        battery = system.battery()
        state["battery"] = (battery[0], battery[1] if battery[1] not in ("Discharging", "Unknown") else "") if battery else None
        modes = system.modes(self.actions.cozy)
        state["nightlight"] = modes.get("nightlight") if "nightlight.toggle" in available else None
        state["gaming"] = modes.get("gaming")
        return state


class Panel:
    def __init__(self, app: Gtk.Application) -> None:
        self.app = app
        self.edge = config["popup"].split("-")[0]
        self.actions = system.Actions(config["cozy"], Path(config["actions"]))
        self.caffeine = system.Caffeine()
        self.collector = Collector(self.actions, self.caffeine)
        players = None
        if not preview:
            from media import Players

            players = Players(lambda: GLib.idle_add(self.redraw_media))
        self.ctx = Context(icons=config["icons"], actions=self.actions, cozy=config["cozy"],
                           cache=Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "cozyland", caffeine=self.caffeine, players=players,
                           refresh=self.refresh, close=self.hide,
                           available=PREVIEW_ACTIONS if preview else self.actions.available())
        self.state: dict = {}
        self.timer = 0
        self.busy = False
        self.load_css()
        self.window = self.make_window()
        self.backdrop = None if preview else self.make_backdrop()

    def load_css(self) -> None:
        provider = Gtk.CssProvider()
        provider.load_from_path(str(unit / "style.css"))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)

    def build(self) -> Gtk.Widget:
        grid = Gtk.Grid(css_classes=["panel-grid"], column_homogeneous=layout.get("homogeneous", True),
                        row_spacing=layout.get("spacing", 10), column_spacing=layout.get("spacing", 10))
        self.cards = []
        variants = layout.get("variants", {})
        for spec in layout["cards"]:
            card = CARDS[spec["card"]](self.ctx, spec.get("variant", variants.get(spec["card"], "")))
            card.widget.set_vexpand(spec.get("expand", False))
            grid.attach(card.widget, spec.get("col", 0), spec.get("row", 0), spec.get("w", 1), spec.get("h", 1))
            self.cards.append(card)
        panel = Gtk.Box(css_classes=["panel", f"style-{config['style']}"], orientation=Gtk.Orientation.VERTICAL)
        panel.set_size_request(layout.get("width", 400), -1)
        panel.append(grid)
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
            LayerShell.set_namespace(window, "cozy-controlcenter" if self.edge in EDGES else "cozy-controlcenter-center")
            LayerShell.set_layer(window, LayerShell.Layer.OVERLAY)
            LayerShell.set_keyboard_mode(window, LayerShell.KeyboardMode.EXCLUSIVE)
            gap = config["gap"]
            anchors = EDGES.get(self.edge, ())
            for edge in anchors:
                LayerShell.set_anchor(window, getattr(LayerShell.Edge, edge), True)
                LayerShell.set_margin(window, getattr(LayerShell.Edge, edge), gap)
        return window

    def make_backdrop(self) -> Gtk.Window | None:
        # A clear full-screen layer under the panel: a click anywhere outside it closes the panel.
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

    @property
    def shown(self) -> bool:
        return self.window.get_visible()

    def toggle(self) -> None:
        self.hide() if self.shown else self.show()

    def show(self) -> None:
        if self.shown:
            return
        if not preview:
            self.ctx.available = self.actions.available()
        self.refresh()
        if self.backdrop:
            self.backdrop.present()
        self.window.present()
        if not self.timer:
            self.timer = GLib.timeout_add(REFRESH_MS, lambda: (self.refresh(), True)[1])

    def hide(self) -> None:
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.window.set_visible(False)
        if self.backdrop:
            self.backdrop.set_visible(False)

    def refresh(self) -> None:
        if preview:
            self.apply(DEMO)
            return
        if self.busy:
            return
        self.busy = True

        def work() -> None:
            state = self.collector.collect()
            GLib.idle_add(self.apply, state)

        threading.Thread(target=work, daemon=True).start()

    def apply(self, state: dict) -> bool:
        self.busy = False
        self.state = state
        for card in self.cards:
            card.update(state)
        return False

    def redraw_media(self) -> bool:
        for card in self.cards:
            if card.name == "media":
                card.update(self.state)
        return False

    def command(self, text: str) -> bool:
        {"toggle": self.toggle, "show": self.show, "hide": self.hide}.get(text.strip(), lambda: None)()
        return False


def listen(panel: Panel) -> None:
    runtime.mkdir(parents=True, exist_ok=True)
    SOCKET.unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(SOCKET))
    server.listen(4)

    def loop() -> None:
        while True:
            conn, _ = server.accept()
            with conn:
                GLib.idle_add(panel.command, conn.recv(64).decode(errors="ignore"))

    threading.Thread(target=loop, daemon=True).start()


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
        listen(panel)


def main() -> int:
    app = Gtk.Application(application_id=None if preview else "org.cozyland.ControlCenter",
                          flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect("activate", activate)
    return app.run([sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
