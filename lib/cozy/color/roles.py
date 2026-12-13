from typing import Any

from .model import hls, mix, shift


def base16(colors: dict[str, Any]) -> dict[str, str]:
    c = colors
    ansi = c["ansi"]
    return {
        "base00": c["bg"], "base01": c["surface"], "base02": c["selection"], "base03": c["fg_subtle"],
        "base04": c["fg_muted"], "base05": c["fg"], "base06": mix(c["fg"], ansi[15], 0.5), "base07": ansi[15],
        "base08": c["error"], "base09": mix(c["error"], c["warning"], 0.5), "base0A": c["warning"],
        "base0B": c["success"], "base0C": c["accent"], "base0D": c["primary"], "base0E": c["secondary"],
        "base0F": shift(c["error"], -15),
    }


# GNOME's named accents (the only values org.gnome.desktop.interface accent-color accepts).
ACCENTS = {
    "blue": "#3584e4", "teal": "#2190a4", "green": "#3a944a", "yellow": "#c88800", "orange": "#ed5b00",
    "red": "#e62d42", "pink": "#d56199", "purple": "#9141ac", "slate": "#6f8396",
}


def gnome_accent(color: str) -> str:
    h, _, s = hls(color)
    if s < 0.2:
        return "slate"

    def distance(name: str) -> float:
        ah = hls(ACCENTS[name])[0]
        return min(abs(h - ah), 1 - abs(h - ah))

    return min((n for n in ACCENTS if n != "slate"), key=distance)
