# The building blocks every style arranges. A card owns its widgets and redraws from a state snapshot;
# styles only choose which cards go where and which variant each one uses.
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from gi.repository import GLib, Gtk, Pango

import system
from media import Players, art_path


@dataclass
class Context:
    icons: dict[str, str]
    actions: system.Actions
    cozy: str
    cache: Path
    caffeine: system.Caffeine
    players: Players | None
    refresh: Callable[[], None]
    close: Callable[[], None]
    available: set[str] = field(default_factory=set)

    def i(self, name: str) -> str:
        return self.icons.get(name, "")


def icon(text: str, *classes: str) -> Gtk.Label:
    return Gtk.Label(label=text, css_classes=["icon", *classes])


def label(text: str = "", *classes: str, xalign: float = 0.0, ellipsize: bool = True) -> Gtk.Label:
    widget = Gtk.Label(label=text, css_classes=list(classes), xalign=xalign)
    if ellipsize:
        widget.set_ellipsize(Pango.EllipsizeMode.END)
    return widget


def background(work: Callable[[], None], then: Callable[[], None] | None = None) -> None:
    def task() -> None:
        work()
        if then:
            GLib.timeout_add(250, lambda: (then(), False)[1])

    threading.Thread(target=task, daemon=True).start()


class Card:
    name = ""

    def __init__(self, ctx: Context, variant: str = "") -> None:
        self.ctx = ctx
        self.variant = variant
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", f"card-{self.name}"])
        if variant:
            self.widget.add_css_class(f"variant-{variant}")
        self.build()

    def build(self) -> None:
        pass

    def update(self, state: dict) -> None:
        pass

    def button(self, text: str, run: Callable[[], None], *classes: str, tooltip: str = "") -> Gtk.Button:
        button = Gtk.Button(child=icon(text), css_classes=["flat", *classes], tooltip_text=tooltip or None)
        button.connect("clicked", lambda *_: run())
        return button


class Header(Card):
    name = "header"

    def build(self) -> None:
        row = Gtk.Box(spacing=12)
        self.avatar = Gtk.Box(css_classes=["avatar"], valign=Gtk.Align.CENTER)
        row.append(self.avatar)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        self.user = label("", "title")
        self.uptime = label("", "dim")
        text.append(self.user)
        text.append(self.uptime)
        row.append(text)
        buttons = Gtk.Box(spacing=4, valign=Gtk.Align.CENTER)
        for glyph, action, tip in (("lock", "session.lock", "Lock"), ("settings", None, "Settings"),
                                   ("shutdown", "powermenu.open", "Power")):
            if action and action not in self.ctx.available:
                continue
            buttons.append(self.button(self.ctx.i(glyph), lambda a=action: self.open(a), tooltip=tip))
        row.append(buttons)
        self.widget.append(row)

    def open(self, action: str | None) -> None:
        self.ctx.close()
        if action:
            self.ctx.actions.run(action)
        else:
            system.spawn(f"{self.ctx.cozy} menu settings")

    def update(self, state: dict) -> None:
        self.user.set_label(state.get("user", ""))
        self.uptime.set_label(state.get("uptime", ""))
        if self.avatar.get_first_child() is None:
            path = state.get("avatar")
            if path:
                picture = Gtk.Picture.new_for_filename(path)
                picture.set_content_fit(Gtk.ContentFit.COVER)
                picture.set_size_request(44, 44)
                self.avatar.append(picture)
            else:
                self.avatar.append(icon(self.ctx.i("account"), "avatar-icon"))


class Clock(Card):
    name = "clock"

    def build(self) -> None:
        self.time = label("", "clock-time", xalign=0.5 if self.variant == "center" else 0.0)
        self.date = label("", "clock-date", xalign=0.5 if self.variant == "center" else 0.0)
        self.widget.append(self.time)
        self.widget.append(self.date)

    def update(self, state: dict) -> None:
        now = state.get("now") or time.localtime()
        self.time.set_label(time.strftime("%H:%M", now))
        self.date.set_label(time.strftime("%A, %d %B", now))


class Calendar(Card):
    name = "calendar"

    def build(self) -> None:
        self.calendar = Gtk.Calendar(show_heading=True, show_day_names=True)
        self.widget.append(self.calendar)

    def update(self, state: dict) -> None:
        # Opening the panel on another day should land on today, not on the last month browsed.
        today = GLib.DateTime.new_now_local()
        if self.calendar.get_date().get_ymd() != today.get_ymd() and not self.widget.get_mapped():
            self.calendar.select_day(today)


@dataclass
class Toggle:
    key: str
    title: str
    on_icon: str
    off_icon: str
    flip: Callable[[bool], None]
    detail: Callable[[dict], str] = lambda state: ""


class Toggles(Card):
    name = "toggles"

    def build(self) -> None:
        c = self.ctx
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                max_children_per_line=2 if self.variant == "tiles" else 4,
                                min_children_per_line=2 if self.variant == "tiles" else 4,
                                row_spacing=6, column_spacing=6)
        self.widget.append(self.grid)
        self.toggles = [
            Toggle("wifi", "Wi-Fi", c.i("wifi_4"), c.i("wifi_off"),
                   lambda on: background(lambda: system.set_wifi(not on), c.refresh),
                   lambda s: s["wifi"][1] if s.get("wifi") and s["wifi"][0] else ""),
            Toggle("bluetooth", "Bluetooth", c.i("bluetooth"), c.i("bluetooth_off"),
                   lambda on: background(lambda: system.set_bluetooth(not on), c.refresh)),
            Toggle("dnd", "Do not disturb", c.i("bell_dnd"), c.i("bell"),
                   lambda on: self.action("notifications.dnd")),
            Toggle("mic", "Microphone", c.i("mic"), c.i("mic_muted"),
                   lambda on: self.action("audio.mic_mute")),
            Toggle("nightlight", "Night light", c.i("night"), c.i("night"),
                   lambda on: self.action("nightlight.toggle")),
            Toggle("caffeine", "Keep awake", c.i("coffee"), c.i("coffee_outline"),
                   lambda on: (c.caffeine.toggle(), c.refresh())),
            Toggle("gaming", "Gaming", c.i("gaming"), c.i("gaming"),
                   lambda on: background(lambda: system.run(c.cozy, "mode", "gaming", "toggle", timeout=10), c.refresh)),
            Toggle("profile", "Power mode", c.i("speedometer"), c.i("speedometer"),
                   lambda on: self.cycle_profile(), lambda s: s["profile"][0] if s.get("profile") else ""),
        ]
        self.buttons: dict[str, tuple[Gtk.Button, Gtk.Label, Gtk.Label | None, Gtk.Label | None]] = {}
        for toggle in self.toggles:
            button = Gtk.ToggleButton(css_classes=["toggle"], tooltip_text=toggle.title)
            glyph = icon(toggle.off_icon)
            title = detail = None
            if self.variant == "tiles":
                box = Gtk.Box(spacing=10)
                box.append(glyph)
                text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
                title = label(toggle.title, "tile-title")
                detail = label("", "tile-detail")
                text.append(title)
                text.append(detail)
                box.append(text)
                button.set_child(box)
            else:
                button.set_child(glyph)
            button.connect("clicked", self.clicked, toggle)
            self.grid.append(button)
            self.buttons[toggle.key] = (button, glyph, title, detail)
        self.state: dict = {}

    def action(self, name: str) -> None:
        self.ctx.actions.run(name)
        GLib.timeout_add(400, lambda: (self.ctx.refresh(), False)[1])

    def cycle_profile(self) -> None:
        current, names = self.state["profile"]
        background(lambda: system.set_profile(system.next_profile(current, names)), self.ctx.refresh)

    def clicked(self, button: Gtk.ToggleButton, toggle: Toggle) -> None:
        if getattr(self, "updating", False):
            return
        toggle.flip(self.is_on(toggle.key, self.state))

    def is_on(self, key: str, state: dict) -> bool:
        value = state.get(key)
        if key == "wifi":
            return bool(value and value[0])
        if key == "mic":
            return bool(value and not value[1])
        if key == "profile":
            return bool(value and value[0] != "balanced")
        return bool(value)

    def update(self, state: dict) -> None:
        self.state = state
        self.updating = True
        for toggle in self.toggles:
            button, glyph, _title, detail = self.buttons[toggle.key]
            present = state.get(toggle.key) is not None
            button.get_parent().set_visible(present)
            if not present:
                continue
            on = self.is_on(toggle.key, state)
            button.set_active(on)
            glyph.set_label(toggle.on_icon if on else toggle.off_icon)
            if detail is not None:
                text = toggle.detail(state) or ("On" if on else "Off")
                detail.set_label(text)
        self.updating = False


class Sliders(Card):
    name = "sliders"

    def build(self) -> None:
        c = self.ctx
        self.rows: dict[str, tuple[Gtk.Scale, Gtk.Label, Gtk.Label, Gtk.Widget]] = {}
        specs = [
            ("volume", "Volume", lambda v: system.set_volume("@DEFAULT_AUDIO_SINK@", v), "audio.mute"),
            ("mic", "Microphone", lambda v: system.set_volume("@DEFAULT_AUDIO_SOURCE@", v), "audio.mic_mute"),
            ("brightness", "Brightness", system.set_brightness, None),
        ]
        self.pending: dict[str, int] = {}
        self.dragging: dict[str, float] = {}
        for key, title, setter, mute in specs:
            row = Gtk.Box(spacing=10, css_classes=["slider-row"])
            glyph = icon("")
            if mute and mute in c.available:
                knob = Gtk.Button(child=glyph, css_classes=["flat", "slider-icon"], tooltip_text=f"Mute {title.lower()}")
                knob.connect("clicked", lambda *_, m=mute: (c.actions.run(m), GLib.timeout_add(300, lambda: (c.refresh(), False)[1])))
                row.append(knob)
            else:
                glyph.add_css_class("slider-glyph")
                row.append(glyph)
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
            scale.set_hexpand(True)
            scale.set_draw_value(False)
            scale.connect("change-value", self.changed, key, setter)
            row.append(scale)
            value = label("", "slider-value", xalign=1.0, ellipsize=False)
            value.set_width_chars(4)
            row.append(value)
            if self.variant == "labelled":
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                box.append(label(title, "dim"))
                box.append(row)
                self.widget.append(box)
                row = box
            else:
                self.widget.append(row)
            self.rows[key] = (scale, value, glyph, row)

    def changed(self, scale: Gtk.Scale, _scroll, value: float, key: str, setter: Callable[[int], None]) -> bool:
        percent = int(max(0, min(100, value)))
        self.dragging[key] = time.monotonic()
        self.rows[key][1].set_label(f"{percent}%")
        # Coalesce a drag into one command per 60 ms instead of one per pixel.
        first = key not in self.pending
        self.pending[key] = percent
        if first:
            GLib.timeout_add(60, self.flush, key, setter)
        return False

    def flush(self, key: str, setter: Callable[[int], None]) -> bool:
        percent = self.pending.pop(key)
        background(lambda: setter(percent))
        return False

    def update(self, state: dict) -> None:
        c = self.ctx
        icons = {
            "volume": lambda v, m: c.i("volume_muted") if m else c.i("volume_high" if v > 66 else "volume_medium" if v > 33 else "volume_low"),
            "mic": lambda v, m: c.i("mic_muted") if m else c.i("mic"),
            "brightness": lambda v, m: c.i("brightness"),
        }
        for key, (scale, value, glyph, row) in self.rows.items():
            data = state.get(key)
            row.set_visible(data is not None)
            if data is None:
                continue
            percent, muted = data if isinstance(data, tuple) else (data, False)
            glyph.set_label(icons[key](percent, muted))
            # A refresh landing mid-drag would yank the knob back to the old value.
            if time.monotonic() - self.dragging.get(key, 0) > 1.0:
                scale.set_value(percent)
                value.set_label(f"{percent}%")
            if muted:
                scale.add_css_class("muted")
            else:
                scale.remove_css_class("muted")


class Media(Card):
    name = "media"

    def build(self) -> None:
        c = self.ctx
        large = self.variant == "large"
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if large else Gtk.Orientation.HORIZONTAL, spacing=12)
        size = 200 if large else 72
        self.art = Gtk.Stack(css_classes=["art"], halign=Gtk.Align.CENTER if large else Gtk.Align.START)
        self.art.set_size_request(size, size)
        self.picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        self.art.add_named(icon(c.i("music"), "art-placeholder"), "empty")
        self.art.add_named(self.picture, "image")
        self.body.append(self.art)
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True, valign=Gtk.Align.CENTER)
        self.title = label("", "title", xalign=0.5 if large else 0.0)
        self.artist = label("", "dim", xalign=0.5 if large else 0.0)
        info.append(self.title)
        info.append(self.artist)
        self.progress = Gtk.ProgressBar(css_classes=["progress"])
        info.append(self.progress)
        controls = Gtk.Box(spacing=4, halign=Gtk.Align.CENTER if large else Gtk.Align.START)
        self.prev_player = self.button(c.i("chevron_left"), lambda: c.players and c.players.cycle(-1), "player-switch")
        controls.append(self.prev_player)
        controls.append(self.button(c.i("media_prev"), lambda: self.call("Previous")))
        self.play = self.button(c.i("play"), lambda: self.call("PlayPause"), "play")
        controls.append(self.play)
        controls.append(self.button(c.i("media_next"), lambda: self.call("Next")))
        self.next_player = self.button(c.i("chevron_right"), lambda: c.players and c.players.cycle(1), "player-switch")
        controls.append(self.next_player)
        info.append(controls)
        self.source = label("", "dim", "player-name", xalign=0.5 if large else 0.0)
        info.append(self.source)
        self.body.append(info)
        self.empty = label("Nothing playing", "dim", xalign=0.5)
        self.widget.append(self.body)
        self.widget.append(self.empty)
        self.art_url = None

    def call(self, method: str) -> None:
        player = self.ctx.players.active() if self.ctx.players else None
        if player:
            player.call(method)

    def update(self, state: dict) -> None:
        demo = state.get("media_demo")
        player = None if demo else (self.ctx.players.active() if self.ctx.players else None)
        if not player and not demo:
            self.body.set_visible(False)
            self.empty.set_visible(True)
            return
        self.body.set_visible(True)
        self.empty.set_visible(False)
        if demo:
            title, artist, playing, length, position, source, url, count = demo
        else:
            title, artist, playing, length = player.title, player.artist, player.playing, player.length
            position, source, url, count = player.position(), player.identity, player.art_url, len(self.ctx.players.players)
        self.title.set_label(title or "Unknown title")
        self.artist.set_label(artist)
        self.artist.set_visible(bool(artist))
        self.play.get_child().set_label(self.ctx.i("pause") if playing else self.ctx.i("play"))
        self.progress.set_fraction(min(1.0, position / length) if length else 0.0)
        self.progress.set_visible(bool(length))
        self.source.set_label(source)
        self.prev_player.set_visible(count > 1)
        self.next_player.set_visible(count > 1)
        if url != self.art_url:
            self.art_url = url
            art_path(url, self.ctx.cache / "art", self.show_art)

    def show_art(self, path: str | None) -> bool:
        if path and Path(path).is_file():
            self.picture.set_filename(path)
            self.art.set_visible_child_name("image")
        else:
            self.art.set_visible_child_name("empty")
        return False


class Resources(Card):
    name = "resources"

    def build(self) -> None:
        c = self.ctx
        self.rows = {}
        for key, glyph, title in (("cpu", "cpu", "CPU"), ("memory", "memory", "Memory"), ("disk", "disk", "Disk"),
                                  ("battery", "battery_full", "Battery")):
            row = Gtk.Box(spacing=10, css_classes=["resource-row"])
            row.append(icon(c.i(glyph)))
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
            head = Gtk.Box()
            head.append(label(title, "dim"))
            value = label("", "resource-value", xalign=1.0, ellipsize=False)
            value.set_hexpand(True)
            head.append(value)
            box.append(head)
            bar = Gtk.LevelBar(min_value=0, max_value=100, css_classes=["level"])
            bar.remove_offset_value(Gtk.LEVEL_BAR_OFFSET_LOW)
            bar.remove_offset_value(Gtk.LEVEL_BAR_OFFSET_HIGH)
            bar.remove_offset_value(Gtk.LEVEL_BAR_OFFSET_FULL)
            box.append(bar)
            row.append(box)
            self.widget.append(row)
            self.rows[key] = (row, value, bar)

    def update(self, state: dict) -> None:
        for key, (row, value, bar) in self.rows.items():
            data = state.get(key)
            row.set_visible(data is not None)
            if data is None:
                continue
            percent, extra = data if isinstance(data, tuple) else (data, "")
            bar.set_value(percent)
            value.set_label(f"{percent}%" + (f"  {extra}" if extra else ""))
            if percent >= 90 and key != "battery" or key == "battery" and percent <= 15:
                bar.add_css_class("high")
            else:
                bar.remove_css_class("high")


CARDS = {card.name: card for card in (Header, Clock, Calendar, Toggles, Sliders, Media, Resources)}
