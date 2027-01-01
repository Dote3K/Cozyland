#!/usr/bin/env python3
# cozyland control center: a resident layer-shell panel. SIGUSR1 toggles it, so opening costs no process start.
# usage: main.py <build dir> [--preview out.png]
import json
import os
import signal
import socket
import sys
import time
from pathlib import Path

# A press while this still starts would kill it; held back, it opens the panel as soon as there is one.
signal.pthread_sigmask(signal.SIG_BLOCK, (signal.SIGUSR1, signal.SIGUSR2))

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

# Needed only to load this process; apps opened from the panel would inherit it, and GTK3 ones crash on it.
os.environ.pop("LD_PRELOAD", None)

import system
from cards import CARDS, Context, Media
from pages import Page
from tiles import TILES
from visuals import Backdrop, Hero

CARDS.update({Hero.name: Hero, **TILES})

unit = Path(sys.argv[1])
preview = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--preview" else None
config = json.loads((unit / "config.json").read_text())
layout = json.loads((unit / "layout.json").read_text())
# Sizes follow the font: 1em is the theme's UI font size, so the panel scales with text, not with pixels.
EM = config["font_size"] * 96 / 72
EDGES = {"top": ("TOP", "RIGHT"), "bottom": ("BOTTOM", "RIGHT"), "left": ("LEFT", "TOP"), "right": ("RIGHT", "TOP")}
# Fixed made-up values, so previews shipped in the repo never show the machine they were taken on.
DEMO = {
    "user": "Cozy", "uptime": "up 2h 41m", "avatar": None, "wifi": (True, "Home"), "bluetooth": True, "dnd": False,
    "mic": (35, False), "volume": (62, False), "brightness": 70, "nightlight": False, "caffeine": True,
    "gaming": False, "profile": ("balanced", ["power-saver", "balanced", "performance"]), "cpu": 12, "memory": 38,
    "disk": 41, "battery": (86, "", "battery_full"), "now": time.strptime("2026-12-13 21:30", "%Y-%m-%d %H:%M"),
    "media_demo": ("Evening Drive", "Lofi Collective", True, 240_000_000, 92_000_000, "Music", "", 2),
    "weather": {"kind": "partly_night", "temp": "18°", "feels": "17°", "high": "23°", "low": "15°", "humidity": "72%",
                "summary": "Partly cloudy", "place": "Cozytown",
                "hours": [(f"{(21 + n) % 24:02d}", t) for n, t in enumerate((18, 18, 17, 17, 16, 15, 15, 16, 17, 19, 21, 22, 23))]}, "weather_place": "Cozytown",
}
# SDDM's generic face (256px) when present, so previews show how a real avatar sizes.
FACE = Path("/usr/share/sddm/faces/.face.icon")
if FACE.is_file():
    DEMO["avatar"] = (str(FACE), 0)


def px(em: float) -> int:
    return round(em * EM)


def hyprland(request: str):
    # The socket answers in about a millisecond.
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    runtime = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    if not signature:
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(0.3)
            conn.connect(f"{runtime}/hypr/{signature}/.socket.sock")
            conn.sendall(f"j/{request}".encode())
            data = b""
            while chunk := conn.recv(65536):
                data += chunk
        return json.loads(data)
    except (OSError, ValueError):
        return None


class Panel:
    def __init__(self, app: Gtk.Application) -> None:
        self.app = app
        self.anchors = self.placement()
        self.spots: dict[str, tuple[float, float]] = {}
        self.services = self.players = None
        self.window = None
        if not preview:
            from media import Players
            from services import Services
            from sources import sources

            self.services = Services(config["cozy"], Path(config["actions"]), Path(config["state"]),
                                     config["weather_units"])
            self.services.hub.listeners.append(lambda _changed: self.refresh())
            self.players = Players(lambda: GLib.idle_add(self.redraw_media))
        self.sources = sources(self.services) if self.services else {}
        self.ctx = Context(icons=config["icons"], services=self.services, players=self.players,
                           close=self.hide, em=EM, page=self.open_page,
                           wallpaper=str(Path(config["state"]) / "wallpaper"))
        self.backdrop = None
        if layout.get("backdrop"):
            self.backdrop = Backdrop(self.ctx.wallpaper)
            self.ctx.backdrop = self.backdrop.show
        self.pages: dict[str, Page] = {}
        self.timer = 0
        self.closed_at = 0.0
        self.ticks = 0
        self.load_css()
        self.window = self.make_window()
        self.redraw()

    @staticmethod
    def placement() -> tuple[str, ...]:
        side = config["bar_side"].upper()
        if layout.get("placement") == "button":
            if config["bar_button"] == "center":
                return (side,)
            return (side, "BOTTOM" if side in ("LEFT", "RIGHT") else "RIGHT")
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

    def card(self, spec: dict) -> Gtk.Widget:
        card = CARDS[spec["card"]](self.ctx, spec.get("variant", ""))
        # Cards keep their natural height and center their content; "expand" ones take what a column has left.
        card.widget.set_vexpand(spec.get("expand", False))
        self.cards.append(card)
        return card.widget

    def build(self) -> Gtk.Widget:
        spacing = px(layout.get("spacing", 0.7))
        self.cards = []
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
        for spec in layout.get("top", []):
            if "row" in spec:
                band = Gtk.Box(spacing=spacing, homogeneous=True)
                for part in spec["row"]:
                    band.append(self.card(part))
                self.content.append(band)
            else:
                self.content.append(self.card(spec))
        if "grid" in layout:
            self.content.append(self.tiles(spacing))
        row = Gtk.Box(spacing=spacing, homogeneous=True, vexpand=True)
        for column in layout.get("columns", []):
            stack = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
            for spec in column:
                stack.append(self.card(spec))
            cover = Gtk.Overlay(child=stack)
            page = Page(self.ctx, cover, stack)
            self.pages.update({spec["card"]: page for spec in column})
            row.append(cover)
        if "columns" in layout:
            self.content.append(row)
        # Short screens scroll instead of pushing the panel past the edge.
        self.scroller = Gtk.ScrolledWindow(child=self.content, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                           propagate_natural_height=True, propagate_natural_width=True)
        self.fit(None)
        panel = Gtk.Box(css_classes=["panel", f"style-{config['style']}"], orientation=Gtk.Orientation.VERTICAL)
        panel.append(self.scroller)
        if not layout.get("glass") and not self.backdrop:
            return panel
        # GTK works out the blurred shape again for every frame drawn inside it, so what moves is kept outside.
        frame = Gtk.Overlay(child=self.backdrop or Gtk.Box(css_classes=["glass"]))
        frame.add_overlay(panel)
        frame.set_measure_overlay(panel, True)
        return frame

    def tiles(self, spacing: int) -> Gtk.Widget:
        """Square tiles of one size: `at` is a card's column, row, width and height in tiles."""
        grid = Gtk.Grid(row_homogeneous=True, column_homogeneous=True, row_spacing=spacing, column_spacing=spacing)
        for spec in layout["grid"]:
            grid.attach(self.card(spec), *spec["at"])
        across, down = (max(spec["at"][i] + spec["at"][i + 2] for spec in layout["grid"]) for i in (0, 1))
        tile = (px(layout["width"]) - (across - 1) * spacing) / across
        grid.set_size_request(-1, round(down * tile + (down - 1) * spacing))
        cover = Gtk.Overlay(child=grid)
        page = Page(self.ctx, cover, grid)
        self.pages.update({spec["card"]: page for spec in layout["grid"]})
        return cover

    def open_page(self, card, key: str) -> None:
        page, source = self.pages.get(card.name), self.sources.get(key)
        if page and source:
            for other in set(self.pages.values()):
                other.close()
            page.open(source)

    def leave_page(self) -> bool:
        return any([page.escape() for page in set(self.pages.values())])

    def fit(self, monitor: Gdk.Monitor | None) -> None:
        # The layout asks for a width in em; a small screen gets at most most of its width and height.
        width = px(layout.get("width", 26))
        if monitor:
            area = monitor.get_geometry()
            width = min(width, int(area.width * 0.92))
            self.scroller.set_max_content_height(int(area.height * 0.86))
        self.content.set_size_request(width, -1)

    def beside_button(self, monitor: Gdk.Monitor) -> None:
        """Open where the bar was clicked. A shortcut reuses the last place, or the button's usual corner."""
        name = monitor.get_connector()
        screen = next((m for m in hyprland("monitors") or [] if m["name"] == name), None)
        cursor, layers = hyprland("cursorpos"), hyprland("layers")
        if screen and cursor and layers and (spot := system.bar_spot(cursor, layers, screen)):
            self.spots[name] = spot
        anchors, margins = self.anchors, {}
        if name in self.spots:
            x, y = self.spots[name]
            area, side = monitor.get_geometry(), config["bar_side"].upper()
            along = Gtk.Orientation.VERTICAL if side in ("LEFT", "RIGHT") else Gtk.Orientation.HORIZONTAL
            _least, size, _b, _n = self.window.get_child().measure(along, -1)
            if along == Gtk.Orientation.VERTICAL:
                far, margin = system.beside(y, area.height, min(size, area.height), config["gap"])
                end = "BOTTOM" if far else "TOP"
            else:
                far, margin = system.beside(x, area.width, min(size, area.width), config["gap"])
                end = "RIGHT" if far else "LEFT"
            anchors, margins = (side, end), {end: margin}
        for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
            LayerShell.set_anchor(self.window, getattr(LayerShell.Edge, edge), edge in anchors)
            LayerShell.set_margin(self.window, getattr(LayerShell.Edge, edge),
                                  margins.get(edge, config["gap"]) if edge in anchors else 0)

    def monitor(self) -> Gdk.Monitor | None:
        name = next((m["name"] for m in hyprland("monitors") or [] if m.get("focused")), None)
        monitors = list(Gdk.Display.get_default().get_monitors())
        return next((m for m in monitors if m.get_connector() == name), monitors[0] if monitors else None)

    def make_window(self) -> Gtk.Window:
        window = Gtk.Window(application=self.app, title="Control center", decorated=False, resizable=False,
                            css_classes=["cozy-controlcenter"])
        window.set_child(self.build())
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.key_pressed)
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

    def key_pressed(self, _controller, key: int, *_args) -> bool:
        if key != Gdk.KEY_Escape:
            return False
        # Esc steps back one level: out of a card's own mode first, then the panel closes.
        if not self.leave_page() and not any(card.escape() for card in self.cards):
            self.hide()
        return True

    def toggle(self) -> bool:
        if self.open:
            self.hide()
        elif time.monotonic() - self.closed_at > 0.3:
            self.show()
        return True

    def close_from_outside(self) -> bool:
        # A click on the bar's button counts as outside too, and its own toggle follows: that must not open it again.
        if self.open:
            self.closed_at = time.monotonic()
            self.hide()
        return True

    def show(self) -> None:
        if self.window.get_visible():
            return
        # Everything but the cheap file reads is already current, so the first frame has its final size.
        if self.services:
            self.services.local.tick()
            monitor = self.monitor()
            if monitor and LayerShell and LayerShell.is_supported():
                LayerShell.set_monitor(self.window, monitor)
            self.fit(monitor)
        self.redraw()
        if self.services and monitor and layout.get("placement") == "button" and LayerShell and LayerShell.is_supported():
            self.beside_button(monitor)
        self.window.present()
        if not self.timer and not preview:
            self.timer = GLib.timeout_add(1000, self.tick)

    def hide(self) -> None:
        for page in set(self.pages.values()):
            page.close()
        for card in self.cards:
            card.escape()
            card.closed()
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.window.set_visible(False)

    def tick(self) -> bool:
        self.ticks += 1
        if self.ticks % 2 == 0:
            self.services.local.tick()
        for card in self.cards:
            card.tick()
        return True

    @property
    def open(self) -> bool:
        return bool(self.window and self.window.get_visible())

    def refresh(self) -> None:
        # show() redraws everything, so a closed panel has nothing to keep up with.
        if self.open:
            self.redraw()

    def redraw(self) -> None:
        state = self.state
        for card in self.cards:
            card.update(state)
        for page in set(self.pages.values()):
            page.sync()

    def redraw_media(self) -> bool:
        for card in self.cards if self.open else ():
            if isinstance(card, Media):
                card.update(self.state)
        return False


def snapshot(panel: Panel) -> bool:
    widget = panel.window.get_child()
    width, height = widget.get_width(), widget.get_height()
    shot = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(widget).snapshot(shot, width, height)
    node = shot.to_node()
    # Nothing is drawn until the first frame lands, which a busy preview server can delay.
    if node is None:
        panel.tries = getattr(panel, "tries", 0) + 1
        return panel.tries < 10
    texture = panel.window.get_renderer().render_texture(node, Graphene.Rect().init(0, 0, width, height))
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
        signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR2, panel.close_from_outside)
        signal.pthread_sigmask(signal.SIG_UNBLOCK, (signal.SIGUSR1, signal.SIGUSR2))


def main() -> int:
    app = Gtk.Application(application_id=None if preview else "org.cozyland.ControlCenter",
                          flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect("activate", activate)
    return app.run([sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
