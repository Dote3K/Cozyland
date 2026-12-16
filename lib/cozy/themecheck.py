import re
from pathlib import Path
from typing import Any

from . import CozyError
from .color.model import contrast
from .color.scheme import CONTRAST
from .tokens import resolve_tokens

SHADERS = Path(__file__).resolve().parents[2] / "hypr" / "shaders"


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
    shader = tokens["deco"]["shader"]
    if shader != "none" and not (SHADERS / f"{shader}.frag").is_file():
        problems.append(f"deco.shader {shader!r} has no hypr/shaders/{shader}.frag")
    if not theme.get("meta", {}).get("name"):
        problems.append("missing meta.name")
    return problems


def shipped(dots: Path) -> list[Path]:
    return sorted(p.parent for p in (dots / "themes").glob("*/theme.toml"))
