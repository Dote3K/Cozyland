import re
from pathlib import Path
from typing import Any

from . import CozyError
from .colors import contrast
from .tokens import resolve_tokens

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
PINNED = re.compile(r"/[0-9a-f]{40}/")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
IMAGE = re.compile(r"\.(png|jpe?g|webp)$")


def check(theme: dict[str, Any], shipped: bool = True) -> list[str]:
    try:
        tokens = resolve_tokens(theme, {})
    except CozyError as err:
        return [str(err)]
    problems = []
    c = tokens["colors"]
    for fg, bg, minimum in CONTRAST:
        ratio = contrast(c[fg], c[bg])
        if ratio < minimum:
            problems.append(f"contrast {fg} on {bg} is {ratio:.2f}, needs {minimum}")
    if contrast(c["fg_subtle"], c["bg"]) >= contrast(c["fg_muted"], c["bg"]):
        problems.append("fg_subtle must be dimmer than fg_muted")
    if not theme.get("meta", {}).get("name"):
        problems.append("missing meta.name")
    wallpapers = theme.get("wallpapers", [])
    # A user's own theme may rely on images they drop into the wallpaper folder themselves.
    if not wallpapers and shipped:
        problems.append("no [[wallpapers]]")
    names = [w.get("name", "") for w in wallpapers]
    if len(set(names)) != len(names):
        problems.append("wallpaper names must be unique")
    for w in wallpapers:
        name = w.get("name", "?")
        if not IMAGE.search(name):
            problems.append(f"wallpaper {name}: name needs an image extension")
        if not PINNED.search(w.get("url", "")):
            problems.append(f"wallpaper {name}: url must be pinned to a commit sha")
        if not SHA256.match(w.get("sha256", "")):
            problems.append(f"wallpaper {name}: sha256 missing or malformed")
        if not w.get("source"):
            problems.append(f"wallpaper {name}: missing source (repo it came from)")
    default = theme.get("wallpaper", {}).get("default")
    if (default or wallpapers) and default not in names:
        problems.append(f"wallpaper.default {default!r} is not one of the theme's wallpapers")
    return problems


def shipped(dots: Path) -> list[Path]:
    return sorted(p.parent for p in (dots / "themes").glob("*/theme.toml"))
