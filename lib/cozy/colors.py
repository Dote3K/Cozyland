def to_rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def to_hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{round(max(0, min(255, c))):02x}" for c in rgb)


def hls(color: str) -> tuple[float, float, float]:
    import colorsys

    return colorsys.rgb_to_hls(*(v / 255 for v in to_rgb(color)))


def from_hls(h: float, l: float, s: float) -> str:
    import colorsys

    return to_hex(tuple(c * 255 for c in colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))))


def shift(color: str, percent: float) -> str:
    h, l, s = hls(color)
    return from_hls(h, l + percent / 100, s)


def mix(a: str, b: str, ratio: float) -> str:
    ra, rb = to_rgb(a), to_rgb(b)
    return to_hex(tuple(x * (1 - ratio) + y * ratio for x, y in zip(ra, rb)))


def luminance(hex_color: str) -> float:
    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in to_rgb(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# GNOME's named accents (the only values org.gnome.desktop.interface accent-color accepts).
ACCENTS = {
    "blue": "#3584e4", "teal": "#2190a4", "green": "#3a944a", "yellow": "#c88800", "orange": "#ed5b00",
    "red": "#e62d42", "pink": "#d56199", "purple": "#9141ac", "slate": "#6f8396",
}


def nearest_accent(color: str) -> str:
    h, _, s = hls(color)
    if s < 0.2:
        return "slate"

    def distance(name: str) -> float:
        ah = hls(ACCENTS[name])[0]
        return min(abs(h - ah), 1 - abs(h - ah))

    return min((n for n in ACCENTS if n != "slate"), key=distance)
