# Cards made for a grid of square tiles. They keep the behaviour of the plain cards and only look different.
import time

from gi.repository import Gdk, GObject, Gtk

from cards import (SHORTCUTS, TOGGLES, Calendar, Card, Coalesce, Cover, Header, Media, Shortcuts, Sliders, Toggles, Weather, icon,
                   label)
from drawn import Curve, Lit, Ring


class Now(Header):
    name = "now"

    def build(self) -> None:
        self.shown_avatar = None
        self.time = label("", "now-time", xalign=0.5)
        self.date = label("", "now-date", xalign=0.5)
        self.box.append(self.time)
        self.box.append(self.date)
        row = Gtk.Box(spacing=self.ctx.px(0.6), halign=Gtk.Align.CENTER, css_classes=["now-row"])
        size = self.ctx.px(2.5)
        row.append(self.make_avatar(2.5))
        for button in self.make_buttons("square"):
            button.set_size_request(size, size)
            button.set_valign(Gtk.Align.CENTER)
            row.append(button)
        self.box.append(row)

    def update(self, state: dict) -> None:
        now = state.get("now") or time.localtime()
        self.time.set_label(time.strftime("%H:%M", now))
        self.date.set_label(time.strftime("%A, %-d %B", now))
        self.avatar.set_tooltip_text(f"{state.get('user', '')} · {state.get('uptime', '')}")
        self.show_avatar(state)


class Sky(Weather):
    name = "sky"
    COLUMNS, EVERY = 5, 3

    def build(self) -> None:
        super().build()
        self.edit.set_visible(False)
        self.shown: dict = {}

    def update(self, state: dict) -> None:
        super().update(state)
        # The place name opens the search; the pencil stands in for it until there is a place.
        self.edit.set_visible(not self.searching and not state.get("weather"))

    def now_view(self) -> Gtk.Widget:
        view = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        head, body = Gtk.Box(spacing=self.ctx.px(0.7)), Gtk.Box(spacing=self.ctx.px(0.7))
        self.place = label("", "sky-place")
        where = Gtk.Button(child=self.place, css_classes=["flat", "sky-where"], hexpand=True, tooltip_text="Change location")
        where.connect("clicked", lambda *_: self.open_search())
        self.glyph = icon("", "sky-glyph")
        head.append(where)
        head.append(self.glyph)
        self.temp = label("", "sky-temp", ellipsize=False)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        self.summary = label("", "sky-line", xalign=1)
        self.range = label("", "sky-line", "sky-soft", xalign=1)
        side.append(self.summary)
        side.append(self.range)
        body.append(self.temp)
        body.append(side)
        view.append(head)
        view.append(body)
        self.curve = Curve(self.ctx.px(1.8), self.ctx.px(0.15), self.COLUMNS, self.EVERY)
        view.append(self.curve)
        self.hours = Gtk.Box(homogeneous=True)
        view.append(self.hours)
        self.show_hours([])
        return view

    def show_now(self, data: dict) -> None:
        # Rebuilding the columns lays the whole panel out again, which shows while a slider is dragged.
        if data == self.shown:
            return
        self.shown = data
        self.glyph.set_label(self.ctx.i(f"weather_{data['kind']}"))
        self.place.set_label(data["place"])
        self.temp.set_label(data["temp"])
        self.summary.set_label(data["summary"])
        self.range.set_label(f"{data['high']} / {data['low']}   {self.ctx.i('humidity')} {data['humidity']}")
        hours = data.get("hours", [])[:(self.COLUMNS - 1) * self.EVERY + 1]
        self.curve.set_values([value for _hour, value in hours])
        self.show_hours([(f"{value}°", f"{hour}:00" if index else "Now")
                         for index, (hour, value) in enumerate(hours[::self.EVERY])])

    def show_hours(self, hours: list[tuple[str, str]]) -> None:
        while child := self.hours.get_first_child():
            self.hours.remove(child)
        # Blank columns hold the height until the forecast arrives.
        for value, hour in hours or [("", "")]:
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            column.append(label(value, "sky-hour", xalign=0.5))
            column.append(label(hour, "sky-hour", "sky-soft", xalign=0.5))
            self.hours.append(column)


class Pillars(Sliders):
    name = "pillars"
    lying = False

    def build(self) -> None:
        self.rows = {}
        along = Gtk.Orientation.HORIZONTAL if self.lying else Gtk.Orientation.VERTICAL
        # Where the icon and the number stand: across and along the screen.
        foot, head = (((Gtk.Align.START, Gtk.Align.CENTER), (Gtk.Align.END, Gtk.Align.CENTER)) if self.lying else
                      ((Gtk.Align.CENTER, Gtk.Align.END), (Gtk.Align.CENTER, Gtk.Align.START)))
        self.box.set_valign(Gtk.Align.FILL)
        line = Gtk.Box(spacing=self.ctx.px(0.6 if self.lying else 0.75), homogeneous=True, vexpand=True,
                       orientation=Gtk.Orientation.VERTICAL if self.lying else Gtk.Orientation.HORIZONTAL)
        self.box.append(line)
        for key, title, mutable in (("brightness", "Brightness", False), ("volume", "Volume", True),
                                    ("mic", "Microphone", True)):
            pillar = Gtk.Overlay(css_classes=["pillar"], overflow=Gtk.Overflow.HIDDEN)
            scale = Gtk.Scale.new_with_range(along, 0, 100, 1)
            scale.set_inverted(not self.lying)
            scale.set_draw_value(False)
            scale.set_tooltip_text(title)
            pillar.set_child(scale)
            glyph = icon("", "pillar-icon")
            knob = Gtk.Button(child=glyph, css_classes=["flat", "pillar-knob"], can_target=mutable, can_focus=mutable,
                              halign=foot[0], valign=foot[1],
                              tooltip_text=f"Mute {title.lower()}" if mutable else None)
            pillar.add_overlay(knob)
            value = label("", "pillar-value", xalign=0.5, ellipsize=False)
            more = Gtk.Button(child=value, css_classes=["flat", "pillar-more"], can_target=mutable, can_focus=mutable,
                              halign=head[0], valign=head[1],
                              tooltip_text="Choose a device" if mutable else None)
            pillar.add_overlay(more)
            if mutable:
                knob.connect("clicked", lambda *_, k=key: self.services and self.services.audio.toggle_mute(k))
                more.connect("clicked", lambda *_, k=key: self.ctx.page(self, k))
            lit = Lit(along)
            for original, name, place in ((glyph, "pillar-knob", foot), (value, "pillar-more", head)):
                twin = Gtk.Label(css_classes=original.get_css_classes())
                original.bind_property("label", twin, "label", GObject.BindingFlags.SYNC_CREATE)
                lit.add_overlay(Gtk.Button(child=twin, css_classes=["flat", name], can_focus=False,
                                           halign=place[0], valign=place[1]))
            pillar.add_overlay(lit)
            send = Coalesce(50, lambda v, k=key: self.send(k, v))
            scale.connect("change-value", self.changed, value, send)
            scale.connect("value-changed", lambda s, lit=lit: lit.set_part(s.get_value() / 100))
            line.append(pillar)
            self.rows[key] = (scale, value, glyph, pillar, send)


class Bars(Pillars):
    name = "bars"
    lying = True


class Album(Media):
    name = "album"

    def build(self) -> None:
        super().build()
        size = self.ctx.px(10)
        self.art.set_size_request(size, size)
        self.art.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.art.set_transition_duration(280)
        self.spare = Gtk.Picture(can_shrink=True)
        self.art.add_child(self.spare)

    def show_art(self, texture: Gdk.Texture | None) -> None:
        # Two pictures take turns, so one cover fades into the next.
        if texture:
            self.picture, self.spare = self.spare, self.picture
            self.picture.set_paintable(Cover(texture))
            self.art.set_visible_child(self.picture)
        else:
            self.art.set_visible_child_name("empty")


class Stage(Album):
    """The cover as large as the panel allows, its colours spread over everything behind it."""
    name = "stage"

    def build(self) -> None:
        super().build()
        size = self.ctx.px(15)
        self.art.set_size_request(size, size)
        self.ctx.backdrop(None)

    def show_art(self, texture: Gdk.Texture | None) -> None:
        super().show_art(texture)
        self.ctx.backdrop(texture)


class Corners(Card):
    """The time in one corner and the weather in the other."""
    name = "corners"

    def build(self) -> None:
        row = Gtk.Box()
        self.time = label("", "corner-main")
        self.date = label("", "corner-note")
        self.temp = label("", "corner-main", xalign=1)
        self.summary = label("", "corner-note", xalign=1)
        for pair in ((self.time, self.date), (self.temp, self.summary)):
            side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            for widget in pair:
                side.append(widget)
            row.append(side)
        self.box.append(row)

    def update(self, state: dict) -> None:
        now = state.get("now") or time.localtime()
        self.time.set_label(time.strftime("%H:%M", now))
        self.date.set_label(time.strftime("%a, %-d %b", now))
        data = state.get("weather")
        self.temp.set_label(data["temp"] if data else "")
        self.summary.set_label(data["summary"] if data else "")


class Keys(Toggles):
    """The first six toggles this computer has, one tile each."""
    name = "keys"
    ORDER = ("wifi", "bluetooth", "dnd", "nightlight", "caffeine", "profile", "gaming", "mic")
    PROFILES = {"power-saver": "leaf", "balanced": "balance", "performance": "rocket"}

    def build(self) -> None:
        self.rows = {}
        self.updating = False
        self.shown: list[str] = []
        self.box.set_valign(Gtk.Align.FILL)
        self.grid = Gtk.Grid(row_homogeneous=True, column_homogeneous=True, vexpand=True,
                             row_spacing=self.ctx.px(0.75), column_spacing=self.ctx.px(0.75))
        self.box.append(self.grid)
        self.places = {}
        for toggle in TOGGLES:
            self.places[toggle.key] = place = Gtk.Box()
            cell = self.make(toggle)
            cell.set_hexpand(True)
            place.append(cell)

    def update(self, state: dict) -> None:
        super().update(state)
        shown = [key for key in self.ORDER if state.get(key) is not None][:6]
        if shown != self.shown:
            for key in self.shown:
                self.grid.remove(self.places[key])
            # Two rows whatever the count, each shared out evenly, so a computer with fewer leaves no hole.
            first = (len(shown) + 1) // 2
            for row, keys in enumerate((shown[:first], shown[first:])):
                for index, key in enumerate(keys):
                    span = 6 // len(keys)
                    self.grid.attach(self.places[key], index * span, row, span, 1)
            self.shown = shown
        if state.get("profile"):
            button, glyph, _detail, _cell = self.rows["profile"]
            name = state["profile"][0]
            glyph.set_label(self.ctx.i(self.PROFILES.get(name, "speedometer")))
            button.set_tooltip_text(f"Power mode: {name.replace('-', ' ')}")


class Vitals(Card):
    name = "vitals"

    def build(self) -> None:
        self.rings = {}
        for key, title in (("cpu", "CPU"), ("memory", "Memory"), ("disk", "Disk")):
            item = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.ctx.px(0.1), tooltip_text=title)
            dial = Gtk.Overlay(child=Ring(self.ctx.px(3.1), self.ctx.px(0.3)))
            glyph = icon(self.ctx.i(key))
            glyph.set_halign(Gtk.Align.CENTER)
            glyph.set_valign(Gtk.Align.CENTER)
            dial.add_overlay(glyph)
            value = label("", "ring-value", xalign=0.5)
            item.append(dial)
            item.append(value)
            self.add_row(item)
            self.rings[key] = (dial.get_child(), value)

    def update(self, state: dict) -> None:
        for key, (ring, value) in self.rings.items():
            percent = state.get(key) or 0
            ring.set_part(percent / 100)
            value.set_label(f"{percent}%")
            (ring.add_css_class if percent >= 90 else ring.remove_css_class)("high")


class Month(Calendar):
    name = "month"

    def build(self) -> None:
        super().build()
        self.calendar.set_show_heading(False)
        self.calendar.set_vexpand(True)
        self.box.set_valign(Gtk.Align.FILL)
        head = Gtk.Box()
        self.title = label("", "month-title")
        head.append(self.title)
        head.append(self.button(self.ctx.i("chevron_left"), lambda: self.move(-1), tooltip="Previous month"))
        head.append(self.button(self.ctx.i("chevron_right"), lambda: self.move(1), tooltip="Next month"))
        self.box.prepend(head)
        self.calendar.connect("notify::date", lambda *_: self.name_month())
        self.name_month()

    def move(self, months: int) -> None:
        self.calendar.select_day(self.calendar.get_date().add_months(months))

    def name_month(self) -> None:
        self.title.set_label(self.calendar.get_date().format("%B %Y"))


class Battery(Card):
    name = "battery"

    def build(self) -> None:
        row = Gtk.Box(spacing=self.ctx.px(0.6), vexpand=True)
        self.glyph = icon("", "battery-icon")
        self.level = label("", "battery-level", ellipsize=False)
        self.note = label("", "battery-note", xalign=1)
        for widget in (self.glyph, self.level, self.note):
            row.append(widget)
        self.box.append(row)

    def update(self, state: dict) -> None:
        # Without a battery the tile tells how long the computer has been on.
        percent, note, glyph = state.get("battery") or (None, "Uptime", "clock")
        self.glyph.set_label(self.ctx.i(glyph))
        self.level.set_label(state.get("uptime", "").removeprefix("up ") if percent is None else f"{percent}%")
        if percent is not None:
            note = note and f"{note} {'to full' if glyph == 'battery_charging' else 'left'}" or ("Plugged in" if glyph == "plugged" else "")
        self.note.set_label(note)
        low = percent is not None and percent <= 15 and glyph == "battery_full"
        (self.glyph.add_css_class if low else self.glyph.remove_css_class)("low")


class Dock(Shortcuts):
    name = "dock"

    def build(self) -> None:
        available = set(self.services.actions.commands()) if self.services else {a for _, a, _ in SHORTCUTS}
        row = Gtk.Box(homogeneous=True, vexpand=True)
        for glyph, action, title in SHORTCUTS:
            if action in available:
                row.append(self.button(self.ctx.i(glyph), lambda a=action: self.run(a), "dock-item", tooltip=title))
        self.box.set_valign(Gtk.Align.FILL)
        self.box.append(row)


TILES = {card.name: card for card in (Now, Sky, Pillars, Bars, Album, Stage, Corners, Keys, Vitals, Month, Battery, Dock)}
