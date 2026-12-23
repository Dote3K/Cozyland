# A list that lies over the column it was opened from. As an overlay it is never measured, so the panel keeps
# its size however many networks there are.
from typing import TYPE_CHECKING

from gi.repository import Gdk, Graphene, Gsk, Gtk

from cards import Context, icon, label, reveal
from lists import Item

if TYPE_CHECKING:
    from sources import Source


class FadingScroller(Gtk.ScrolledWindow):
    """A mask rather than a colour laid on top, which would show as a box on frosted panels."""

    def __init__(self, fade: int, **properties) -> None:
        super().__init__(**properties)
        self.fade = fade
        for signal in ("changed", "value-changed"):
            self.get_vadjustment().connect(signal, lambda *_: self.queue_draw())

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        place = self.get_vadjustment()
        above = place.get_value()
        below = place.get_upper() - place.get_page_size() - above
        width, height = self.get_width(), self.get_height()
        if height <= 0 or max(above, below) < 1:
            Gtk.ScrolledWindow.do_snapshot(self, snapshot)
            return
        top, bottom = (min(self.fade, max(hidden, 0), height / 2) / height for hidden in (above, below))
        stops = []
        for offset, alpha in ((0, 0 if top else 1), (top, 1), (1 - bottom, 1), (1, 0 if bottom else 1)):
            stop = Gsk.ColorStop()
            stop.offset = offset
            stop.color = Gdk.RGBA(0, 0, 0, alpha)
            stops.append(stop)
        area = Graphene.Rect().init(0, 0, width, height)
        snapshot.push_mask(Gsk.MaskMode.ALPHA)
        snapshot.append_linear_gradient(area, Graphene.Point().init(0, 0), Graphene.Point().init(0, height), stops)
        snapshot.pop()
        Gtk.ScrolledWindow.do_snapshot(self, snapshot)
        snapshot.pop()


class Row(Gtk.ListBoxRow):
    def __init__(self, ctx: Context, item: Item) -> None:
        super().__init__()
        self.ctx = ctx
        self.key = item.key
        self.order = 0
        box = Gtk.Box(spacing=ctx.px(0.6))
        self.glyph = icon("", "page-glyph")
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        self.title = label("", "page-title")
        self.detail = label("", "dim")
        text.append(self.title)
        text.append(self.detail)
        self.mark = icon(ctx.i("check"), "page-mark")
        for widget in (self.glyph, text, self.mark):
            box.append(widget)
        self.set_child(box)
        self.item: Item | None = None
        self.show_item(item)

    def show_item(self, item: Item) -> None:
        if item == self.item:
            return
        self.item = item
        self.glyph.set_label(self.ctx.i(item.glyph))
        self.title.set_label(item.title)
        self.detail.set_label(item.detail)
        self.detail.set_visible(bool(item.detail))
        self.mark.set_opacity(1 if item.active else 0)
        self.set_tooltip_text(item.tip or None)
        for name, on in (("current", item.active), ("failed", item.failed)):
            (self.add_css_class if on else self.remove_css_class)(name)


class Page:
    def __init__(self, ctx: Context, cover: Gtk.Overlay, under: Gtk.Widget) -> None:
        self.ctx = ctx
        self.cover = cover
        self.under = under
        self.under.add_css_class("fades")
        self.source: Source | None = None
        self.view: Gtk.Widget | None = None
        self.rows: dict[str, Row] = {}

    def build(self) -> None:
        self.view = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.ctx.px(0.45),
                            css_classes=["card", "page", "fades", "faded"])
        head = Gtk.Box(spacing=self.ctx.px(0.3))
        self.back = self.button("chevron_left", self.escape, "Back")
        head.append(self.back)
        self.title = label("", "title")
        head.append(self.title)
        head.append(self.button("settings", self.settings, "More settings"))
        self.view.append(head)

        self.stack = Gtk.Stack(vexpand=True)
        self.view.append(self.stack)
        self.list = Gtk.ListBox(css_classes=["page-list"], selection_mode=Gtk.SelectionMode.NONE)
        self.list.set_sort_func(lambda a, b: a.order - b.order)
        self.list.connect("row-activated", lambda _list, row: self.source and self.source.choose(row.key))
        self.stack.add_named(FadingScroller(self.ctx.px(2.2), child=self.list,
                                            hscrollbar_policy=Gtk.PolicyType.NEVER), "list")

        message = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.ctx.px(0.6), valign=Gtk.Align.CENTER)
        self.message = label("", "dim", xalign=0.5)
        message.append(self.message)
        self.power = Gtk.Button(label="Turn on", css_classes=["accent"], halign=Gtk.Align.CENTER)
        self.power.connect("clicked", lambda *_: self.source and self.source.turn_on())
        message.append(self.power)
        self.stack.add_named(message, "message")

        ask = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.ctx.px(0.6), valign=Gtk.Align.CENTER,
                      css_classes=["page-ask"])
        self.ask_title = label("", "title", xalign=0.5)
        self.ask_note = label("", "dim", "failed", xalign=0.5)
        self.entry = Gtk.PasswordEntry(show_peek_icon=True, placeholder_text="Password")
        self.entry.connect("activate", lambda *_: self.answer())
        join = Gtk.Button(label="Connect", css_classes=["accent"], halign=Gtk.Align.CENTER)
        join.connect("clicked", lambda *_: self.answer())
        for widget in (self.ask_title, self.entry, self.ask_note, join):
            ask.append(widget)
        self.stack.add_named(ask, "ask")
        self.cover.add_overlay(self.view)
        self.cover.set_clip_overlay(self.view, True)

    def button(self, glyph: str, run, tip: str) -> Gtk.Button:
        button = Gtk.Button(child=icon(self.ctx.i(glyph)), css_classes=["flat"], tooltip_text=tip)
        button.connect("clicked", lambda *_: run())
        return button

    def open(self, source: Source) -> None:
        # Built on first use: most sessions never open one.
        if not self.view:
            self.build()
        self.source = source
        self.title.set_label(source.title)
        self.on = source.on()
        self.fill([])
        source.open(self.sync)
        self.sync()
        reveal(self.view, True)
        reveal(self.under, False)
        self.back.grab_focus()

    def close(self) -> None:
        if not self.source:
            return
        source, self.source = self.source, None
        source.close()
        self.entry.set_text("")
        reveal(self.view, False)
        reveal(self.under, True)

    def escape(self) -> bool:
        if not self.source:
            return False
        if self.source.asking:
            self.source.asking = ""
            self.sync()
        else:
            self.close()
        return True

    def settings(self) -> None:
        action = self.source.action
        self.ctx.close()
        self.ctx.services.actions.run(action)

    def answer(self) -> None:
        if self.source and self.entry.get_text():
            self.source.answer(self.entry.get_text())
            if self.source and self.source.asking:
                self.ask_note.set_label("Passwords have at least 8 characters")

    def sync(self) -> None:
        source = self.source
        if not source:
            return
        if source.on() != self.on:
            self.on = source.on()
            source.queue()
        if source.asking:
            self.ask(source)
            return
        self.entry.set_text("")
        self.power.set_visible(not self.on)
        if not self.on:
            self.message.set_label(source.off)
        elif not source.items:
            self.message.set_label("Searching…" if source.items is None else source.empty)
        self.fill(source.items if self.on and source.items else [])
        self.stack.set_visible_child_name("list" if self.rows else "message")

    def ask(self, source: Source) -> None:
        if self.stack.get_visible_child_name() == "ask":
            return
        failed = source.failed[0] == source.asking
        self.ask_title.set_label(source.asking)
        self.ask_note.set_label(source.failed[1] if failed else "")
        self.entry.set_text("")
        self.stack.set_visible_child_name("ask")
        self.entry.grab_focus()

    def fill(self, items: list[Item]) -> None:
        # Rows are kept and moved rather than rebuilt, so a scan never drops the focus or the scroll position.
        for key in set(self.rows) - {item.key for item in items}:
            self.list.remove(self.rows.pop(key))
        for order, item in enumerate(items):
            row = self.rows.get(item.key)
            if row:
                row.show_item(item)
            else:
                row = self.rows[item.key] = Row(self.ctx, item)
                self.list.append(row)
            row.order = order
        self.list.invalidate_sort()
