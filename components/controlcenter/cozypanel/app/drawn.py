# Shapes CSS cannot draw. Each takes its colour from CSS, so themes reach them like any other widget.
import math

from gi.repository import Gdk, Graphene, Gsk, Gtk


def faint(color: Gdk.RGBA, alpha: float) -> Gdk.RGBA:
    tint = color.copy()
    tint.alpha *= alpha
    return tint


def point(x: float, y: float) -> Graphene.Point:
    return Graphene.Point().init(x, y)


def circle(x: float, y: float, radius: float) -> Gsk.RoundedRect:
    shape = Gsk.RoundedRect()
    shape.init_from_rect(Graphene.Rect().init(x - radius, y - radius, 2 * radius, 2 * radius), radius)
    return shape


class Ring(Gtk.Widget):
    def __init__(self, size: int, width: float) -> None:
        super().__init__(css_classes=["ring"], halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.size = size
        self.line = width
        self.part = 0.0

    def set_part(self, part: float) -> None:
        if part != self.part:
            self.part = part
            self.queue_draw()

    def do_measure(self, _orientation, _for_size) -> tuple[int, int, int, int]:
        return self.size, self.size, -1, -1

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        # Borders and gradients rather than stroked paths, which GTK draws on the CPU.
        x, y = self.get_width() / 2, self.get_height() / 2
        outer = min(x, y)
        color, widths = self.get_color(), [self.line] * 4
        snapshot.append_border(circle(x, y, outer), widths, [faint(color, 0.18)] * 4)
        if self.part <= 0.002:
            return
        stops = []
        for offset, alpha in ((0, 1), (self.part, 1), (self.part, 0), (1, 0)):
            stop = Gsk.ColorStop()
            stop.offset, stop.color = offset, faint(color, alpha)
            stops.append(stop)
        snapshot.push_mask(Gsk.MaskMode.ALPHA)
        snapshot.append_border(circle(x, y, outer), widths, [Gdk.RGBA(0, 0, 0, 1)] * 4)
        snapshot.pop()
        snapshot.append_conic_gradient(Graphene.Rect().init(x - outer, y - outer, 2 * outer, 2 * outer), point(x, y), 0, stops)
        snapshot.pop()
        if self.part < 0.999:
            middle = outer - self.line / 2
            for turn in (0, 2 * math.pi * self.part):
                end = circle(x + middle * math.sin(turn), y - middle * math.cos(turn), self.line / 2)
                snapshot.push_rounded_clip(end)
                snapshot.append_color(color, end.bounds)
                snapshot.pop()


class Lit(Gtk.Overlay):
    """Shows its children only over the filled part of a bar, so text on the edge of the fill changes colour there."""

    def __init__(self, along: Gtk.Orientation) -> None:
        super().__init__(css_classes=["lit"], can_target=False)
        self.along = along
        self.part = 0.0

    def set_part(self, part: float) -> None:
        self.part = part
        self.queue_draw()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width, height = self.get_width(), self.get_height()
        filled = (Graphene.Rect().init(0, 0, width * self.part, height) if self.along == Gtk.Orientation.HORIZONTAL else
                  Graphene.Rect().init(0, height * (1 - self.part), width, height * self.part))
        snapshot.push_clip(filled)
        Gtk.Overlay.do_snapshot(self, snapshot)
        snapshot.pop()


class Curve(Gtk.Widget):
    """A line through `values`, its ends half a column in, so every `every`-th dot stands over the middle of its column."""

    def __init__(self, height: int, width: float, columns: int, every: int) -> None:
        super().__init__(css_classes=["curve"], hexpand=True)
        self.height = height
        self.line = width
        self.columns = columns
        self.every = every
        self.values: list[float] = []

    def set_values(self, values: list[float]) -> None:
        self.values = values
        self.queue_draw()

    def do_measure(self, orientation, _for_size) -> tuple[int, int, int, int]:
        size = self.height if orientation == Gtk.Orientation.VERTICAL else 1
        return size, size, -1, -1

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        if len(self.values) < 2:
            return
        dot = self.line * 1.7
        column = self.get_width() / self.columns
        low, span = min(self.values), max(max(self.values) - min(self.values), 1)
        dots = [(column * (0.5 + i / self.every), dot + (1 - (v - low) / span) * (self.get_height() - 2 * dot))
                for i, v in enumerate(self.values)]
        path = Gsk.PathBuilder.new()
        path.move_to(*dots[0])
        for i in range(len(dots) - 1):
            before, here, there, after = dots[max(i - 1, 0)], dots[i], dots[i + 1], dots[min(i + 2, len(dots) - 1)]
            path.cubic_to(here[0] + (there[0] - before[0]) / 6, here[1] + (there[1] - before[1]) / 6,
                          there[0] - (after[0] - here[0]) / 6, there[1] - (after[1] - here[1]) / 6, *there)
        color = self.get_color()
        line = Gsk.Stroke.new(self.line)
        line.set_line_cap(Gsk.LineCap.ROUND)
        snapshot.append_stroke(path.to_path(), line, color)
        for x, y in dots[::self.every]:
            snapshot.push_rounded_clip(circle(x, y, dot))
            snapshot.append_color(color, Graphene.Rect().init(x - dot, y - dot, 2 * dot, 2 * dot))
            snapshot.pop()
