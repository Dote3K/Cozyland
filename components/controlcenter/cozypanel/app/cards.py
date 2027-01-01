# The building blocks every style arranges. A card owns its widgets and redraws from the shared state;
# styles only choose which cards go where and which variant each one uses.
import time
from collections.abc import Callable
from dataclasses import dataclass

from gi.repository import Gdk, GLib, GObject, Graphene, Gsk, Gtk, Pango

import system
from media import art, keep_art


@dataclass
class Context:
    icons: dict[str, str]
    services: object | None
    players: object | None
    close: Callable[[], None]
    em: float = 13.0
    page: Callable[[object, str], None] = lambda _card, _key: None
    wallpaper: str = ""
    backdrop: Callable[[Gdk.Texture | None], None] = lambda _cover: None

    def i(self, name: str) -> str:
        return self.icons.get(name, "")

    def px(self, em: float) -> int:
        return round(em * self.em)


def icon(text: str, *classes: str) -> Gtk.Label:
    return Gtk.Label(label=text, css_classes=["icon", *classes])


def reveal(widget: Gtk.Widget, shown: bool) -> None:
    # Fading keeps the widget's place, so the card and the panel keep their size.
    widget.set_can_target(shown)
    widget.set_can_focus(shown)
    if shown:
        widget.remove_css_class("faded")
    else:
        widget.add_css_class("faded")


def label(text: str = "", *classes: str, xalign: float = 0.0, ellipsize: bool = True) -> Gtk.Label:
    widget = Gtk.Label(label=text, css_classes=list(classes), xalign=xalign)
    if ellipsize:
        # A long text is cut rather than asked for room, so only the layout decides the panel's width.
        widget.set_ellipsize(Pango.EllipsizeMode.END)
        widget.set_max_width_chars(1)
        widget.set_hexpand(True)
    return widget


def full_text_tooltip(widget: Gtk.Label) -> None:
    def query(_widget, _x, _y, _keyboard, tooltip: Gtk.Tooltip) -> bool:
        tooltip.set_text(widget.get_label())
        return widget.get_layout().is_ellipsized()
    widget.set_has_tooltip(True)
    widget.connect("query-tooltip", query)


class Coalesce:
    # Turns a drag into one call per interval instead of one per pixel.
    def __init__(self, interval: int, apply: Callable[[int], None]) -> None:
        self.interval = interval
        self.apply = apply
        self.value: int | None = None
        self.last = 0.0

    def __call__(self, value: int) -> None:
        first = self.value is None
        self.value = value
        self.last = time.monotonic()
        if first:
            GLib.timeout_add(self.interval, self.flush)

    def flush(self) -> bool:
        value, self.value = self.value, None
        if value is not None:
            self.apply(value)
        return False

    @property
    def busy(self) -> bool:
        return self.value is not None or time.monotonic() - self.last < 0.8


class Card:
    name = ""

    def __init__(self, ctx: Context, variant: str = "") -> None:
        self.ctx = ctx
        self.services = ctx.services
        self.variant = variant
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", f"card-{self.name}"])
        if variant:
            self.widget.add_css_class(f"variant-{variant}")
        # When a column stretches a card, its content stays centered instead of hugging the top.
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, vexpand=True)
        self.widget.append(self.box)
        self.build()

    def build(self) -> None:
        pass

    def add_row(self, row: Gtk.Widget) -> None:
        """Spare height goes between rows, so the margins inside every card stay equal."""
        self.box.set_valign(Gtk.Align.FILL)
        if self.box.get_first_child():
            row.set_vexpand(True)
            row.set_valign(Gtk.Align.END)
        self.box.append(row)

    def escape(self) -> bool:
        return False

    def closed(self) -> None:
        pass

    def update(self, state: dict) -> None:
        pass

    def tick(self) -> None:
        pass

    def button(self, text: str, run: Callable[[], None], *classes: str, tooltip: str = "") -> Gtk.Button:
        button = Gtk.Button(child=icon(text), css_classes=["flat", *classes], tooltip_text=tooltip or None)
        button.connect("clicked", lambda *_: run())
        return button

    def more(self, key: str, title: str) -> Gtk.Button:
        return self.button(self.ctx.i("chevron_right"), lambda: self.ctx.page(self, key), "more", tooltip=title)


class Header(Card):
    name = "header"

    def build(self) -> None:
        row = Gtk.Box(spacing=self.ctx.px(0.9))
        row.append(self.make_avatar(3))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER, hexpand=True)
        self.user = label("", "user-name")
        self.uptime = label("", "user-detail")
        text.append(self.user)
        text.append(self.uptime)
        row.append(text)
        buttons = Gtk.Box(spacing=2, valign=Gtk.Align.CENTER)
        for button in self.make_buttons("header-button"):
            buttons.append(button)
        row.append(buttons)
        self.box.append(row)
        self.shown_avatar = None

    def make_avatar(self, size: float) -> Gtk.Stack:
        self.avatar = Gtk.Stack(css_classes=["avatar"], overflow=Gtk.Overflow.HIDDEN, valign=Gtk.Align.CENTER, halign=Gtk.Align.START)
        # A fixed pixel size: a Picture would ask for the image's own size (256px for SDDM's faces).
        self.picture = Gtk.Image(pixel_size=self.ctx.px(size))
        self.avatar.set_size_request(self.ctx.px(size), self.ctx.px(size))
        self.avatar.add_named(icon(self.ctx.i("account"), "avatar-icon"), "icon")
        self.avatar.add_named(self.picture, "picture")
        return self.avatar

    def make_buttons(self, *classes: str) -> list[Gtk.Button]:
        return [self.button(self.ctx.i(glyph), lambda a=action: self.open(a), *classes, tooltip=tip)
                for glyph, action, tip in (("lock", "session.lock", "Lock"), ("settings", "menu.settings", "Settings"),
                                           ("shutdown", "powermenu.open", "Power"))]

    def open(self, action: str) -> None:
        self.ctx.close()
        if self.services:
            self.services.actions.run(action)

    def update(self, state: dict) -> None:
        self.user.set_label(state.get("user", ""))
        self.uptime.set_label(state.get("uptime", ""))
        self.show_avatar(state)

    def show_avatar(self, state: dict) -> None:
        avatar = state.get("avatar")
        if avatar == self.shown_avatar:
            return
        self.shown_avatar = avatar
        try:
            # A fresh texture each time: AccountsService rewrites the icon in place under the same name.
            self.picture.set_from_paintable(Gdk.Texture.new_from_filename(avatar[0]))
            self.avatar.set_visible_child_name("picture")
        except (GLib.Error, TypeError):
            self.avatar.set_visible_child_name("icon")


class Clock(Card):
    name = "clock"

    def build(self) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER, vexpand=True)
        self.time = label("", "clock-time", xalign=0.5)
        self.date = label("", "clock-date", xalign=0.5)
        box.append(self.time)
        box.append(self.date)
        self.box.append(box)

    def update(self, state: dict) -> None:
        now = state.get("now") or time.localtime()
        self.time.set_label(time.strftime("%H:%M", now))
        self.date.set_label(time.strftime("%A, %-d %B", now))


class Calendar(Card):
    name = "calendar"

    def build(self) -> None:
        self.calendar = Gtk.Calendar(show_heading=True, show_day_names=True)
        self.box.append(self.calendar)

    def update(self, state: dict) -> None:
        # Opening the panel on another day should land on today, not on the last month browsed.
        if not self.widget.get_mapped():
            now = state.get("now") or time.localtime()
            self.calendar.select_day(GLib.DateTime.new_local(now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0))


class Weather(Card):
    name = "weather"

    def build(self) -> None:
        self.widget.set_overflow(Gtk.Overflow.HIDDEN)
        overlay = Gtk.Overlay(vexpand=True)
        self.widget.remove(self.box)
        overlay.set_child(self.box)
        self.edit = self.button(self.ctx.i("pencil"), self.open_search, "weather-edit", tooltip="Change location")
        self.edit.set_halign(Gtk.Align.END)
        self.edit.set_valign(Gtk.Align.START)
        overlay.add_overlay(self.edit)
        self.widget.append(overlay)

        self.stack = Gtk.Stack(css_classes=["fades"])
        self.box.append(self.stack)

        self.stack.add_named(self.now_view(), "now")

        self.message = label("", "dim", xalign=0.5)
        self.message.set_wrap(True)
        self.stack.add_named(self.message, "message")

        search = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.ctx.px(0.3), valign=Gtk.Align.CENTER)
        self.entry = Gtk.SearchEntry(placeholder_text="Search a city", search_delay=400)
        self.entry.connect("search-changed", self.search)
        self.entry.connect("activate", lambda *_: self.pick_row(self.results.get_row_at_index(0)))
        self.entry.connect("stop-search", lambda *_: self.escape())
        search.append(self.entry)
        self.results = Gtk.ListBox(css_classes=["weather-results"], selection_mode=Gtk.SelectionMode.NONE)
        self.results.connect("row-activated", lambda _list, row: self.pick_row(row))
        search.append(self.results)
        self.hint = label("", "dim", xalign=0.5)
        search.append(self.hint)
        # Like the player picker, the search lies over the card unmeasured, so results never make it taller.
        self.search_view = Gtk.ScrolledWindow(child=search, hscrollbar_policy=Gtk.PolicyType.NEVER, css_classes=["fades"])
        reveal(self.search_view, False)
        overlay.add_overlay(self.search_view)
        overlay.set_clip_overlay(self.search_view, True)
        self.found: list[dict] = []
        self.searching = False
        self.last: dict = {}

    def now_view(self) -> Gtk.Widget:
        now = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        top = Gtk.Box(spacing=self.ctx.px(0.75), halign=Gtk.Align.CENTER)
        self.glyph = icon("", "weather-icon")
        top.append(self.glyph)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        self.temp = label("", "weather-temp", ellipsize=False)
        self.summary = label("", "dim", ellipsize=False)
        text.append(self.temp)
        text.append(self.summary)
        top.append(text)
        now.append(top)
        self.details = label("", "dim", "weather-details", xalign=0.5)
        now.append(self.details)
        return now

    def show_now(self, data: dict) -> None:
        self.glyph.set_label(self.ctx.i(f"weather_{data['kind']}"))
        self.temp.set_label(data["temp"])
        self.summary.set_label(data["summary"])
        self.details.set_label(f"{data['high']} / {data['low']}   {self.ctx.i('humidity')} {data['humidity']}"
                               f"   {self.ctx.i('location')} {data['place']}")

    def open_search(self) -> None:
        self.searching = True
        self.entry.set_text("")
        self.fill([], "Type a city name")
        self.show_search(True)
        self.edit.set_visible(False)
        self.entry.grab_focus()

    def escape(self) -> bool:
        if not self.searching:
            return False
        self.searching = False
        self.fill([])
        self.entry.set_text("")
        self.show_search(False)
        self.edit.set_visible(True)
        self.update(self.last)
        return True

    def show_search(self, shown: bool) -> None:
        reveal(self.search_view, shown)
        reveal(self.stack, not shown)

    def search(self, entry: Gtk.SearchEntry) -> None:
        text = entry.get_text().strip()
        if len(text) < 2 or not self.services:
            self.fill([], "Type a city name")
            return
        self.hint.set_label("Searching…")
        self.services.weather.search(text, lambda found, t=text: t == entry.get_text().strip() and self.fill(found))

    def fill(self, found: list[dict], hint: str = "") -> None:
        self.found = found
        while row := self.results.get_row_at_index(0):
            self.results.remove(row)
        for place in found:
            row = label(place["label"], "weather-result")
            row.set_tooltip_text(place["label"])
            self.results.append(row)
        self.results.set_visible(bool(found))
        self.hint.set_label(hint or ("" if found else "No places found"))
        self.hint.set_visible(bool(self.hint.get_label()))

    def pick_row(self, row: Gtk.ListBoxRow | None) -> None:
        if row is None or not self.services:
            return
        self.services.weather.set_location(self.found[row.get_index()])
        self.escape()

    def update(self, state: dict) -> None:
        self.last = state
        if self.searching:
            return
        data = state.get("weather")
        if data:
            self.show_now(data)
            self.stack.set_visible_child_name("now")
        elif state.get("weather_place"):
            self.message.set_label(f"Loading weather for {state['weather_place']}…")
            self.stack.set_visible_child_name("message")
        else:
            self.message.set_label("Set a location to see the weather")
            self.stack.set_visible_child_name("message")


@dataclass
class Toggle:
    key: str
    title: str
    on_icon: str
    off_icon: str
    is_on: Callable[[dict], bool]
    flip: Callable[[object, bool], None]
    detail: Callable[[dict], str] | None = None
    more: str = ""


TOGGLES = [
    Toggle("wifi", "Wi-Fi", "wifi_4", "wifi_off", lambda s: s["wifi"][0], lambda sv, on: sv.network.toggle(on),
           lambda s: s["wifi"][1], "Choose a network"),
    Toggle("bluetooth", "Bluetooth", "bluetooth", "bluetooth_off", lambda s: s["bluetooth"],
           lambda sv, on: sv.bluetooth.toggle(on), None, "Choose a device"),
    Toggle("dnd", "Do not disturb", "bell_dnd", "bell", lambda s: s["dnd"], lambda sv, on: sv.dnd.toggle(on)),
    Toggle("mic", "Microphone", "mic", "mic_muted", lambda s: not s["mic"][1], lambda sv, on: sv.audio.toggle_mute("mic")),
    Toggle("nightlight", "Night light", "night", "night", lambda s: s["nightlight"],
           lambda sv, on: sv.actions.mode("nightlight", on, sv.hub, sv.local)),
    Toggle("caffeine", "Keep awake", "coffee", "coffee_outline", lambda s: s["caffeine"],
           lambda sv, on: sv.caffeine.toggle(on)),
    Toggle("gaming", "Gaming", "gaming", "gaming", lambda s: s["gaming"],
           lambda sv, on: sv.actions.mode("gaming", on, sv.hub, sv.local)),
    Toggle("profile", "Power mode", "speedometer", "speedometer", lambda s: s["profile"][0] != "balanced",
           lambda sv, on: sv.profiles.cycle(), lambda s: s["profile"][0].replace("-", " ").capitalize()),
]


class Toggles(Card):
    name = "toggles"

    def build(self) -> None:
        tiles = self.variant == "tiles"
        per_line = 2 if tiles else 8 if self.variant == "line" else 4
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, row_spacing=self.ctx.px(0.7),
                                column_spacing=self.ctx.px(0.7), max_children_per_line=per_line, min_children_per_line=per_line)
        self.box.set_valign(Gtk.Align.FILL)
        self.grid.set_vexpand(True)
        self.box.append(self.grid)
        self.rows = {}
        self.updating = False
        for toggle in TOGGLES:
            self.grid.append(self.make(toggle, tiles))

    def make(self, toggle: Toggle, tiles: bool = False) -> Gtk.Widget:
        button = Gtk.ToggleButton(css_classes=["toggle"], tooltip_text=toggle.title)
        glyph = icon(self.ctx.i(toggle.off_icon))
        detail = None
        if tiles:
            box = Gtk.Box(spacing=self.ctx.px(0.75))
            box.append(glyph)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
            text.append(label(toggle.title, "tile-title"))
            detail = label("", "tile-detail")
            text.append(detail)
            box.append(text)
            button.set_child(box)
        else:
            button.set_child(glyph)
        button.connect("toggled", self.toggled, toggle)
        cell = button
        if toggle.more:
            # Laid over the toggle, not beside it, so every toggle keeps the same width.
            cell = Gtk.Overlay(child=button)
            more = self.more(toggle.key, toggle.more)
            more.set_halign(Gtk.Align.END)
            more.set_valign(Gtk.Align.CENTER if tiles else Gtk.Align.END)
            cell.add_overlay(more)
            press = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
            press.connect("pressed", lambda *_, k=toggle.key: self.ctx.page(self, k))
            cell.add_controller(press)
        self.rows[toggle.key] = (button, glyph, detail, cell)
        return cell

    def toggled(self, button: Gtk.ToggleButton, toggle: Toggle) -> None:
        if not self.updating and self.services:
            toggle.flip(self.services, button.get_active())

    def update(self, state: dict) -> None:
        self.updating = True
        for toggle in (t for t in TOGGLES if t.key in self.rows):
            button, glyph, detail, cell = self.rows[toggle.key]
            present = state.get(toggle.key) is not None
            cell.get_parent().set_visible(present)
            if not present:
                continue
            on = bool(toggle.is_on(state))
            button.set_active(on)
            glyph.set_label(self.ctx.i(toggle.on_icon if on else toggle.off_icon))
            if detail is not None:
                detail.set_label((toggle.detail(state) if toggle.detail else "") or ("On" if on else "Off"))
        if self.variant == "line":
            # A single row has no second line to leave a gap on, so it divides by what this machine has.
            count = max(1, sum(state.get(toggle.key) is not None for toggle in TOGGLES))
            self.grid.set_min_children_per_line(min(count, self.grid.get_min_children_per_line()))
            self.grid.set_max_children_per_line(count)
            self.grid.set_min_children_per_line(count)
        self.updating = False


class Sliders(Card):
    name = "sliders"

    def build(self) -> None:
        self.rows = {}
        for key, title, mutable in (("volume", "Volume", True), ("mic", "Microphone", True),
                                    ("brightness", "Brightness", False)):
            pair = self.variant == "pair"
            if pair and key == "mic":
                continue
            row = Gtk.Box(spacing=self.ctx.px(0.75), css_classes=["slider-row"])
            glyph = icon("")
            # Always a button, so every slider starts at the same x; brightness has nothing to toggle.
            knob = Gtk.Button(child=glyph, css_classes=["flat", "slider-icon"], can_target=mutable,
                              tooltip_text=f"Mute {title.lower()}" if mutable else None)
            if mutable:
                knob.connect("clicked", lambda *_, k=key: self.services and self.services.audio.toggle_mute(k))
            row.append(knob)
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
            scale.set_hexpand(True)
            scale.set_draw_value(False)
            row.append(scale)
            value = label("", "slider-value", xalign=1.0, ellipsize=False)
            value.set_width_chars(4)
            more = self.more(key, "Choose a device")
            if pair:
                # The number opens the devices itself: a chevron on one row only would break the right margin.
                glyph.set_xalign(0)
                more.set_child(value)
                more.set_can_target(mutable)
                more.set_can_focus(mutable)
            else:
                row.append(value)
            row.append(more)
            if not mutable and not pair:
                reveal(more, False)
                more.add_css_class("faded")
            outer = row
            if self.variant == "labelled":
                outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, css_classes=["slider-row"])
                outer.append(label(title, "dim"))
                row.remove_css_class("slider-row")
                outer.append(row)
            self.add_row(outer)
            send = Coalesce(50, lambda v, k=key: self.send(k, v))
            scale.connect("change-value", self.changed, value, send)
            self.rows[key] = (scale, value, glyph, outer, send)

    def send(self, key: str, value: int) -> None:
        if not self.services:
            return
        if key == "brightness":
            self.services.backlight.set(value)
        else:
            self.services.audio.set_volume(key, value)

    def changed(self, _scale, _scroll, value: float, shown: Gtk.Label, send: Coalesce) -> bool:
        percent = int(max(0, min(100, value)))
        shown.set_label(f"{percent}%")
        send(percent)
        return False

    def update(self, state: dict) -> None:
        i = self.ctx.i
        for key, (scale, value, glyph, outer, send) in self.rows.items():
            data = state.get(key)
            outer.set_visible(data is not None)
            if data is None:
                continue
            percent, muted = data if isinstance(data, tuple) else (data, False)
            if key == "volume":
                glyph.set_label(i("volume_muted") if muted else i("volume_high" if percent > 66 else "volume_medium" if percent > 33 else "volume_low"))
            elif key == "mic":
                glyph.set_label(i("mic_muted") if muted else i("mic"))
            else:
                glyph.set_label(i("brightness"))
            # An echo of an older value must not yank the knob back mid-drag.
            if not send.busy:
                scale.set_value(percent)
                value.set_label(f"{percent}%")
            (scale.add_css_class if muted else scale.remove_css_class)("muted")


class Cover(GObject.Object, Gdk.Paintable):
    # A texture cropped to fill whatever box it gets. Having no size of its own, a wide cover
    # can never push the panel wider the way a Gtk.Picture of it would.
    # `fade` is (position, opacity) stops from top to bottom. An option rather than a subclass: PyGObject installs
    # a subclass's do_snapshot for the parent class too, which leaves every other cover blank.
    def __init__(self, texture: Gdk.Texture, fade: tuple[tuple[float, float], ...] = ()) -> None:
        super().__init__()
        self.texture = texture
        self.fade = fade

    def do_snapshot(self, snapshot: Gdk.Snapshot, width: float, height: float) -> None:
        if self.fade:
            stops = []
            for offset, alpha in self.fade:
                stop = Gsk.ColorStop()
                stop.offset = offset
                stop.color = Gdk.RGBA(0, 0, 0, alpha)
                stops.append(stop)
            # Masked rather than covered with the panel's color, which would show as a box on frosted panels.
            snapshot.push_mask(Gsk.MaskMode.ALPHA)
            snapshot.append_linear_gradient(Graphene.Rect().init(0, 0, width, height), Graphene.Point().init(0, 0),
                                            Graphene.Point().init(0, height), stops)
            snapshot.pop()
        tw, th = self.texture.get_width(), self.texture.get_height()
        scale = max(width / tw, height / th)
        w, h = tw * scale, th * scale
        snapshot.push_clip(Graphene.Rect().init(0, 0, width, height))
        snapshot.append_texture(self.texture, Graphene.Rect().init((width - w) / 2, (height - h) / 2, w, h))
        snapshot.pop()
        if self.fade:
            snapshot.pop()

    def do_get_flags(self) -> Gdk.PaintableFlags:
        return Gdk.PaintableFlags.CONTENTS | Gdk.PaintableFlags.SIZE


class Media(Card):
    name = "media"

    def build(self) -> None:
        i = self.ctx.i
        large = self.variant == "large"
        # "slim" is one line of text and buttons. Like the large one it keeps its height when nothing is playing.
        self.slim = self.variant == "slim"
        self.idles = self.slim or large
        align = 0.5 if large else 0.0
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if large else Gtk.Orientation.HORIZONTAL, spacing=self.ctx.px(0.9),
                            valign=Gtk.Align.CENTER, vexpand=large)
        size = self.ctx.px(11 if large else 2.9 if self.slim else 4.8)
        self.art = Gtk.Stack(css_classes=["art"], overflow=Gtk.Overflow.HIDDEN, halign=Gtk.Align.CENTER if large else Gtk.Align.START,
                             valign=Gtk.Align.CENTER)
        self.art.set_size_request(size, size)
        self.picture = Gtk.Picture(can_shrink=True, hexpand=False, vexpand=False)
        self.art.add_named(icon(i("music"), "art-placeholder"), "empty")
        self.art.add_named(self.picture, "image")
        self.body.append(self.art)
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        source = Gtk.Box(spacing=self.ctx.px(0.3))
        self.source = label("", "player-name", ellipsize=False)
        self.source_more = icon(i("chevron_down"), "player-name")
        source.append(self.source)
        source.append(self.source_more)
        self.source_button = Gtk.Button(child=source, css_classes=["flat", "player-source"],
                                        halign=Gtk.Align.CENTER if large else Gtk.Align.START,
                                        tooltip_text="Choose a player")
        self.source_button.connect("clicked", lambda *_: self.open_picker())
        self.title = label("", "title", "track-title", xalign=align)
        self.artist = label("", "dim", xalign=align)
        full_text_tooltip(self.title)
        full_text_tooltip(self.artist)
        info.append(self.source_button)
        info.append(self.title)
        info.append(self.artist)
        self.progress = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 1)
        self.progress.set_draw_value(False)
        self.progress.add_css_class("progress")
        self.seek = Coalesce(150, lambda v: self.player() and self.player().seek(v))
        self.progress.connect("change-value", self.seeking)
        times = Gtk.Box()
        self.elapsed = label("", "time", ellipsize=False)
        self.total = label("", "time", xalign=1.0, ellipsize=False)
        self.total.set_hexpand(True)
        times.append(self.elapsed)
        times.append(self.total)
        self.timeline = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["timeline", "fades"])
        self.timeline.append(self.progress)
        self.timeline.append(times)
        info.append(self.timeline)
        controls = Gtk.Box(spacing=2, css_classes=["controls"],
                           halign=Gtk.Align.CENTER if large else Gtk.Align.START)
        self.prev = self.button(i("media_prev"), lambda: self.call("Previous"))
        self.play = self.button(i("play"), lambda: self.call("PlayPause"), "play")
        self.next = self.button(i("media_next"), lambda: self.call("Next"))
        for widget in (self.prev, self.play, self.next):
            controls.append(widget)
        info.append(controls)
        self.body.append(info)
        if self.slim:
            info.remove(self.timeline)
            info.remove(controls)
            info.remove(self.source_button)
            # The cover picks the player, so the title gets the room a separate button would hold.
            source.remove(self.source)
            source.set_halign(Gtk.Align.END)
            source.set_valign(Gtk.Align.END)
            source.add_css_class("art-more")
            self.source_button.set_halign(Gtk.Align.FILL)
            self.source_button.add_css_class("art-source")
            self.body.remove(self.art)
            cover = Gtk.Overlay(child=self.art, valign=Gtk.Align.CENTER)
            cover.add_overlay(self.source_button)
            self.body.prepend(cover)
            controls.set_valign(Gtk.Align.CENTER)
            self.body.append(controls)
        # The picker covers the player inside the card: a popover could reach past the panel, where a click
        # counts as outside, and as an overlay it is never measured, so the panel cannot grow with it.
        self.pages = Gtk.Overlay(child=self.body)
        self.body.add_css_class("fades")
        self.picker = Gtk.ListBox(css_classes=["player-picker"], selection_mode=Gtk.SelectionMode.NONE)
        self.picker.connect("row-activated", lambda _list, row: self.pick(row))
        self.picker_view = Gtk.ScrolledWindow(child=self.picker, hscrollbar_policy=Gtk.PolicyType.NEVER, css_classes=["fades"])
        reveal(self.picker_view, False)
        self.pages.add_overlay(self.picker_view)
        self.pages.set_clip_overlay(self.picker_view, True)
        self.picking = False
        self.listed: list[str] = []
        self.empty = Gtk.Box(spacing=self.ctx.px(0.75), halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, vexpand=large,
                             css_classes=["media-empty"])
        self.empty.append(icon(i("music_off"), "dim"))
        self.empty.append(label("Nothing playing", "dim", ellipsize=False))
        self.box.append(self.pages)
        self.box.append(self.empty)
        self.art_url = None
        self.reopened = False
        self.length = 0

    def player(self):
        return self.ctx.players.active() if self.ctx.players else None

    def open_picker(self) -> None:
        if not self.ctx.players or len(self.ctx.players.candidates()) < 2:
            return
        self.picking = True
        self.fill_picker()
        self.show_picker(True)

    def escape(self) -> bool:
        if not self.picking:
            return False
        self.picking = False
        self.show_picker(False)
        return True

    def closed(self) -> None:
        self.reopened = True
        keep_art(self.art_url)

    def show_picker(self, shown: bool) -> None:
        reveal(self.picker_view, shown)
        reveal(self.body, not shown)

    def fill_picker(self) -> None:
        players = self.ctx.players
        active = players.active()
        while row := self.picker.get_row_at_index(0):
            self.picker.remove(row)
        self.listed = []
        for player in players.candidates():
            row = Gtk.Box(spacing=self.ctx.px(0.75), css_classes=["player-option"])
            row.append(icon(self.ctx.i("pause" if player.playing else "play"), "dim"))
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
            text.append(label(player.identity, "player-name"))
            text.append(label(player.title or player.artist, "dim"))
            row.append(text)
            mark = icon(self.ctx.i("check"), "player-current")
            mark.set_opacity(1 if active is player else 0)
            row.append(mark)
            self.picker.append(row)
            self.listed.append(player.name)

    def pick(self, row: Gtk.ListBoxRow) -> None:
        if self.ctx.players and row.get_index() < len(self.listed):
            self.ctx.players.choose(self.listed[row.get_index()])
        self.escape()

    def call(self, method: str) -> None:
        player = self.player()
        if player:
            player.call(method)

    def seeking(self, _scale, _scroll, value: float) -> bool:
        self.show_position(int(value))
        self.seek(int(value))
        return False

    def show_position(self, position: int) -> None:
        self.elapsed.set_label(system.clock(position))
        if not self.seek.busy:
            self.progress.set_value(min(position, self.length))

    def update(self, state: dict) -> None:
        demo = state.get("media_demo")
        player = None if demo else self.player()
        if not player and not demo and self.idles:
            self.escape()
            self.show_idle()
            return
        if not player and not demo:
            self.pages.set_visible(False)
            self.escape()
            self.empty.set_visible(True)
            self.art_url = None
            return
        self.pages.set_visible(True)
        self.empty.set_visible(False)
        if demo:
            title, artist, playing, length, position, source, url, count = demo
            can_seek = can_prev = can_next = True
        else:
            title, artist, playing, length = player.title, player.artist, player.playing, player.length
            source, url, count = player.identity, player.art_url, len(self.ctx.players.candidates())
            can_seek, can_prev, can_next = player.can_seek, player.can("CanGoPrevious"), player.can("CanGoNext")
            position = None
        self.source.set_label(source)
        self.source_more.set_visible(self.slim or count > 1)
        self.source_button.set_can_target(count > 1)
        if self.idles:
            reveal(self.source_button, count > 1 or not self.slim)
        if self.picking:
            if count > 1 and not demo:
                self.fill_picker()
            else:
                self.escape()
        self.title.set_label(title or artist)
        self.artist.set_label(artist if title else "")
        self.artist.set_visible(not self.slim and self.idles or bool(artist and title))
        self.play.set_sensitive(True)
        self.play.get_child().set_label(self.ctx.i("pause") if playing else self.ctx.i("play"))
        self.prev.set_sensitive(can_prev)
        self.next.set_sensitive(can_next)
        self.length = length
        if self.idles:
            reveal(self.timeline, length > 0)
        else:
            self.timeline.set_visible(length > 0)
        self.progress.set_sensitive(can_seek)
        if length:
            self.progress.set_range(0, length)
            self.total.set_label(system.clock(length))
        if position is not None:
            self.show_position(position)
        else:
            self.tick()
        if url != self.art_url:
            self.art_url = url
            if self.reopened:
                self.show_art(None)
            # A slow download must not replace the cover of a track skipped to since.
            art(url, lambda texture: url == self.art_url and self.show_art(texture))
        self.reopened = False

    def show_idle(self) -> None:
        self.pages.set_visible(True)
        self.empty.set_visible(False)
        reveal(self.source_button, False)
        reveal(self.timeline, False)
        self.title.set_label("Nothing playing")
        self.artist.set_label("")
        # The cover alone holds a slim card's height, so its one line can stand in the middle.
        self.artist.set_visible(not self.slim)
        self.play.get_child().set_label(self.ctx.i("play"))
        for button in (self.prev, self.play, self.next):
            button.set_sensitive(False)
        self.length = 0
        self.art_url = None
        self.show_art(None)

    def tick(self) -> None:
        player = self.player()
        if player and self.length:
            player.position(self.show_position)

    def show_art(self, texture: Gdk.Texture | None) -> None:
        self.picture.set_paintable(Cover(texture) if texture else None)
        self.art.set_visible_child_name("image" if texture else "empty")


SHORTCUTS = (
    ("screenshot", "screenshot.region", "Capture"), ("color_picker", "colorpicker.pick", "Color"),
    ("clipboard", "clipboard.pick", "Clipboard"), ("emoji", "emoji.pick", "Emoji"),
    ("wallpaper", "wallpaper.next", "Wallpaper"), ("palette", "menu.theme", "Theme"),
    ("note", "notes.edit", "Notes"), ("chart", "sysmonitor.open", "Monitor"),
)


class Shortcuts(Card):
    name = "shortcuts"

    def build(self) -> None:
        available = set(self.services.actions.commands()) if self.services else {a for _, a, _ in SHORTCUTS}
        grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, row_spacing=2, column_spacing=2,
                           max_children_per_line=4, min_children_per_line=4)
        for glyph, action, title in SHORTCUTS:
            if action not in available:
                continue
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.ctx.px(0.3))
            box.append(icon(self.ctx.i(glyph)))
            caption = label(title, "shortcut-label", xalign=0.5)
            caption.set_max_width_chars(8)
            box.append(caption)
            button = Gtk.Button(child=box, css_classes=["flat", "shortcut"], tooltip_text=title)
            button.connect("clicked", lambda *_, a=action: self.run(a))
            grid.append(button)
        self.box.append(grid)

    def run(self, action: str) -> None:
        self.ctx.close()
        # Wait for the panel to fade, so a screenshot or color pick never catches it.
        if self.services:
            GLib.timeout_add(250, lambda: (self.services.actions.run(action), False)[1])


class Resources(Card):
    name = "resources"

    def build(self) -> None:
        self.rows = {}
        for key, glyph, title in (("cpu", "cpu", "CPU"), ("memory", "memory", "Memory"), ("disk", "disk", "Disk"),
                                  ("battery", "battery_full", "Battery")):
            row = Gtk.Box(spacing=self.ctx.px(0.75), css_classes=["resource-row"])
            mark = icon(self.ctx.i(glyph))
            row.append(mark)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.ctx.px(0.3), hexpand=True)
            head = Gtk.Box()
            head.append(label(title, "dim"))
            value = label("", "resource-value", xalign=1.0, ellipsize=False)
            value.set_hexpand(True)
            head.append(value)
            box.append(head)
            bar = Gtk.LevelBar(min_value=0, max_value=100, css_classes=["level"])
            for offset in (Gtk.LEVEL_BAR_OFFSET_LOW, Gtk.LEVEL_BAR_OFFSET_HIGH, Gtk.LEVEL_BAR_OFFSET_FULL):
                bar.remove_offset_value(offset)
            box.append(bar)
            row.append(box)
            self.add_row(row)
            self.rows[key] = (row, mark, value, bar)

    def update(self, state: dict) -> None:
        for key, (row, mark, value, bar) in self.rows.items():
            data = state.get(key)
            row.set_visible(data is not None)
            if data is None:
                continue
            percent, extra, glyph = data if isinstance(data, tuple) else (data, "", "")
            if glyph:
                mark.set_label(self.ctx.i(glyph))
            bar.set_value(percent)
            value.set_label(f"{percent}%" + (f" · {extra}" if extra else ""))
            low = percent <= 15 if key == "battery" else percent >= 90
            (bar.add_css_class if low else bar.remove_css_class)("high")


CARDS = {card.name: card for card in (Header, Clock, Calendar, Weather, Toggles, Sliders, Media, Shortcuts,
                                               Resources)}
