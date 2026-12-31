from typing import Any

from .model import contrast, from_hls, hls, luminance, mix, shift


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


def _readable(color: str, bg: str, minimum: float) -> str:
    # Black and white read equally well on a luminance of 0.18, not 0.5.
    step = 1 if luminance(bg) < 0.18 else -1
    for _ in range(100):
        if contrast(color, bg) >= minimum:
            break
        color = shift(color, step)
    return color


def _between(a: str, b: str) -> str:
    (ha, la, sa), (hb, lb, sb) = hls(a), hls(b)
    gap = (hb - ha + 0.5) % 1.0 - 0.5
    return from_hls(ha + gap / 2, (la + lb) / 2, max(sa, sb))


def _on(color: str, c: dict[str, Any]) -> str:
    best = max((c["bg_alt"], c["fg"]), key=lambda fg: contrast(fg, color))
    if contrast(best, color) >= 4.5:
        return best
    pick = max if luminance(color) < 0.18 else min
    return _readable(pick(c["bg_alt"], c["fg"], key=luminance), color, 4.5)


# Code colors shared by every editor-like app (nvim, helix, bat, delta...), so a keyword looks the same everywhere.
def syntax(colors: dict[str, Any]) -> dict[str, str]:
    c = colors
    orange = _readable(_between(c["error"], c["warning"]), c["bg"], 3.0)
    roles = {
        "comment": c["fg_subtle"], "keyword": c["secondary"], "function": c["primary"], "builtin": c["info"],
        "string": c["success"], "escape": c["secondary"], "regex": c["accent"], "type": c["info"],
        "constant": orange, "number": orange, "parameter": c["warning"],
        "property": mix(c["accent"], c["success"], 0.4), "variable": c["fg"], "operator": c["accent"],
        "punctuation": c["fg_muted"], "module": c["accent"], "tag": c["secondary"], "constructor": c["secondary"],
    }
    return {k: v if k in ("comment", "variable", "punctuation") else _readable(v, c["bg"], 3.0) for k, v in roles.items()}


# Interface colors for editor-like apps: surfaces, gutters, diffs, diagnostics and mode badges.
def ui(colors: dict[str, Any]) -> dict[str, str]:
    c = colors

    def tint(color: str, amount: float) -> str:
        return mix(c["bg"], color, amount)

    modes = {"normal": c["primary"], "insert": c["success"], "visual": c["secondary"],
             "replace": c["error"], "command": c["warning"], "terminal": c["accent"]}
    roles = {
        "bg": c["bg"], "bg_dark": c["bg_alt"], "float": c["bg_alt"], "cursorline": c["surface"],
        "selection": c["selection"], "popup": c["bg_alt"], "popup_selection": c["surface"],
        "statusline": c["bg_alt"], "statusline_fg": c["fg_muted"],
        "border": c["overlay"], "border_active": c["border_active_first"], "title": c["primary"],
        "line_nr": c["overlay"], "line_nr_active": c["primary"],
        "indent": c["surface"], "indent_scope": c["overlay"],
        "search": tint(c["warning"], 0.3), "search_current": c["warning"], "on_search_current": _on(c["warning"], c),
        "match": c["warning"], "reference": tint(c["primary"], 0.18),
        "added": c["success"], "changed": c["warning"], "removed": c["error"],
        "diff_add": tint(c["success"], 0.15), "diff_change": tint(c["primary"], 0.12),
        "diff_delete": tint(c["error"], 0.15), "diff_text": tint(c["primary"], 0.3),
        "error": c["error"], "warn": c["warning"], "info": c["info"], "hint": c["accent"],
        "error_bg": tint(c["error"], 0.1), "warn_bg": tint(c["warning"], 0.1),
        "info_bg": tint(c["info"], 0.1), "hint_bg": tint(c["accent"], 0.1),
    }
    for name, color in modes.items():
        roles[f"mode_{name}"] = color
        roles[f"on_mode_{name}"] = _on(color, c)
    return roles
