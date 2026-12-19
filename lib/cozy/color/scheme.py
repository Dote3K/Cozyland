import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .. import CozyError
from . import extract
from .model import contrast, from_hls, luminance, mix, shift

# (foreground, background, minimum ratio): WCAG 2.2 AAA for body text, AA for secondary
# text, 3:1 for accents and state colors used as UI components.
CONTRAST = [
    ("fg", "bg", 7.0), ("fg", "bg_alt", 7.0), ("fg", "surface", 4.5), ("fg", "selection", 4.5),
    ("fg_muted", "bg", 4.5), ("fg_subtle", "bg", 2.0),
    ("primary", "bg", 3.0), ("secondary", "bg", 3.0), ("accent", "bg", 3.0),
    ("error", "bg", 3.0), ("warning", "bg", 3.0), ("success", "bg", 3.0),
    ("on_primary", "primary", 4.5), ("on_error", "error", 4.5),
    ("surface", "bg", 1.1), ("overlay", "bg", 1.5),
]


# Colors a fix may move; backgrounds stay put so the theme keeps its character.
ADJUSTABLE = {"fg", "fg_muted", "fg_subtle", "primary", "secondary", "accent", "error", "warning", "success",
              "surface", "overlay"}


def _away(color: str, background: str, step: float) -> str:
    return shift(color, step if luminance(background) < 0.5 else -step)


def enforce(colors: dict[str, Any]) -> list[str]:
    fixed = []
    for fg, bg, minimum in CONTRAST:
        if fg.startswith("on_"):
            continue
        target = fg if fg in ADJUSTABLE else None
        if target is None or target not in colors or bg not in colors:
            continue
        before = colors[target]
        for _ in range(100):
            if contrast(colors[target], colors[bg]) >= minimum:
                break
            colors[target] = _away(colors[target], colors[bg], 1)
        if colors[target] != before:
            fixed.append(f"{target} {before} -> {colors[target]}")
    for name in ("primary", "error"):
        before = colors[name]
        # on_<name> is whichever of bg/fg reads best on it. Moving away from bg makes bg-colored text on it
        # readable without ever lowering its contrast against the background.
        for _ in range(100):
            if max(contrast(colors["bg"], colors[name]), contrast(colors["fg"], colors[name])) >= 4.5:
                break
            colors[name] = _away(colors[name], colors["bg"], 1)
        if colors[name] != before:
            fixed.append(f"{name} {before} -> {colors[name]}")
    if contrast(colors["fg_subtle"], colors["bg"]) >= contrast(colors["fg_muted"], colors["bg"]):
        colors["fg_subtle"] = mix(colors["fg_muted"], colors["bg"], 0.45)
        fixed.append(f"fg_subtle -> {colors['fg_subtle']}")
    return fixed


def _ansi(c: dict[str, str], dark: str, bright: dict[str, str] | None = None) -> list[str]:
    b = bright or {}
    normal = [dark, c["error"], c["success"], c["warning"], c["primary"], c["secondary"], c["accent"], c["fg_muted"]]
    return normal + [c["overlay"]] + [b.get(k, c[k]) for k in ("error", "success", "warning", "primary", "secondary", "accent")] + [c["fg"]]


def complete(colors: dict[str, str]) -> dict[str, Any]:
    colors.setdefault("border_active", [colors["primary"], colors["secondary"]])
    colors.setdefault("border_inactive", colors["overlay"])
    colors.setdefault("info", colors["accent"])
    colors.setdefault("ansi", _ansi(colors, colors["bg_alt"]))
    return colors


def derive(colors: dict[str, Any]) -> None:
    c = colors
    c.setdefault("info", c["accent"])
    c.setdefault("selection", mix(c["bg"], c["primary"], 0.3))
    for name in ("primary", "secondary", "accent", "error"):
        c.setdefault(f"on_{name}", max((c["bg"], c["fg"]), key=lambda fg: contrast(fg, c[name])))
    border = c["border_active"]
    c["border_active_first"] = border[0] if isinstance(border, list) else border
    inactive = c["border_inactive"]
    c["border_inactive_gradient"] = inactive if isinstance(inactive, list) else [inactive]
    c["border_inactive"] = c["border_inactive_gradient"][0]


BASE16_KEY = re.compile(r'^\s*(base[0-9A-Fa-f]{2}|name|scheme|author|variant|system)\s*:\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s#]+))')


def parse_base16(text: str) -> dict[str, str]:
    found = {}
    for line in text.splitlines():
        match = BASE16_KEY.match(line)
        if match:
            key = match.group(1)
            value = next(g for g in match.groups()[1:] if g is not None).strip()
            if key.startswith("base"):
                key = "base" + key[4:].upper()
                value = "#" + value.lstrip("#").lower()
                if not re.fullmatch(r"#[0-9a-f]{6}", value):
                    raise CozyError(f"{key}: {value!r} is not a hex color")
            found[key] = value
    missing = [f"base{i:02X}" for i in range(16) if f"base{i:02X}" not in found]
    if missing:
        raise CozyError(f"not a base16/base24 scheme: missing {', '.join(missing)}")
    return found


def from_base16(scheme: dict[str, str]) -> tuple[dict[str, Any], list[str]]:
    b = scheme
    dark = luminance(b["base00"]) < 0.5
    colors = {
        "bg": b["base00"],
        "bg_alt": shift(b["base00"], -3 if dark else 3),
        "surface": b["base01"],
        "overlay": b["base02"],
        "selection": b["base02"],
        "fg": b["base05"],
        "fg_muted": b["base04"],
        "fg_subtle": b["base03"],
        "primary": b["base0D"],
        "secondary": b["base0E"],
        "accent": b["base0C"],
        "info": b["base0C"],
        "error": b["base08"],
        "warning": b["base0A"],
        "success": b["base0B"],
    }
    fixes = enforce(colors)
    # base24 adds bright variants for the terminal.
    bright = {k: b[v] for k, v in (("error", "base12"), ("warning", "base13"), ("success", "base14"),
                                   ("accent", "base15"), ("primary", "base16"), ("secondary", "base17")) if v in b}
    colors["ansi"] = _ansi(colors, b.get("base11", colors["bg_alt"]), bright)
    return complete(colors), fixes


def from_image(image: Path, scheme: str = "dark") -> dict[str, Any]:
    h0, (h1, h2, h3), vivid, lightness = extract.hues(extract.pixels(image))
    dark = scheme == "dark" or (scheme == "auto" and lightness < 0.5)
    tint = 0.18
    accent_s = max(0.6, min(0.85, 0.55 + vivid * 0.3))

    def layer(l: float, s: float = tint) -> str:
        return from_hls(h0, l if dark else 1 - l, s)

    def tone(h: float, l: float, s: float = accent_s) -> str:
        return from_hls(h, l if dark else 1 - l + 0.1, s)

    colors = {
        "bg": layer(0.09), "bg_alt": layer(0.07), "surface": layer(0.15), "overlay": layer(0.25),
        "fg": layer(0.88, 0.35), "fg_muted": layer(0.74, 0.25), "fg_subtle": layer(0.45, 0.2),
        "primary": tone(h1, 0.70), "secondary": tone(h2, 0.72), "accent": tone(h3, 0.72),
        "error": tone(0.98, 0.70, 0.75), "warning": tone(0.11, 0.66, 0.7), "success": tone(0.27, 0.62, 0.5),
    }
    colors["selection"] = mix(colors["bg"], colors["primary"], 0.3)
    enforce(colors)
    return complete(colors)


HYBRID_KEYS = ("primary", "secondary", "accent", "border_active")


def wallpaper_colors(image: Path, mode: str, theme_colors: dict[str, Any], scheme: str, cache: Path) -> dict[str, Any]:
    digest = hashlib.sha256(image.read_bytes()).hexdigest()[:16]
    cached = cache / f"{digest}-{scheme}.json"
    if cached.exists():
        generated = json.loads(cached.read_text())
    else:
        generated = from_image(image, scheme)
        cache.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(generated, indent=2) + "\n")
    if mode == "wallpaper":
        return generated
    # hybrid: the theme's backgrounds and text, the wallpaper's accents.
    merged = dict(theme_colors)
    for key in HYBRID_KEYS:
        merged[key] = generated[key]
        # A theme's hand-picked text color for this background no longer applies to the new one.
        merged.pop(f"on_{key}", None)
    merged["selection"] = mix(merged["bg"], merged["primary"], 0.3)
    merged["ansi"] = list(merged["ansi"])
    for index, key in ((4, "primary"), (5, "secondary"), (6, "accent"), (12, "primary"), (13, "secondary"), (14, "accent")):
        merged["ansi"][index] = merged[key]
    enforce(merged)
    return merged
