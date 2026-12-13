import re
from typing import Any

from . import CozyError
from .colors import contrast, mix

NAMESPACES = ("colors", "deco", "font", "gtk", "nvim")

REQUIRED = {
    "colors": (
        "bg", "bg_alt", "surface", "overlay", "fg", "fg_muted", "fg_subtle",
        "primary", "secondary", "accent", "error", "warning", "success",
        "border_active", "border_inactive", "ansi",
    ),
    "deco": (
        "border_size", "rounding", "gaps_in", "gaps_out",
        "active_opacity", "inactive_opacity", "blur", "shadow",
    ),
    "font": ("ui", "mono", "size"),
    "gtk": ("scheme", "theme", "icons", "cursor", "cursor_size"),
}

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _check_colors(colors: dict[str, Any]) -> list[str]:
    problems = []
    for name, value in colors.items():
        values = value if isinstance(value, list) else [value]
        bad = [v for v in values if not (isinstance(v, str) and HEX.match(v))]
        if bad:
            problems.append(f"colors.{name} must be #rrggbb, got {bad[0]!r}")
    if isinstance(colors.get("ansi"), list) and len(colors["ansi"]) != 16:
        problems.append(f"colors.ansi needs 16 colors, got {len(colors['ansi'])}")
    return problems


def validate(tokens: dict[str, Any]) -> None:
    problems = [
        f"missing {ns}.{key}"
        for ns, keys in REQUIRED.items()
        for key in keys
        if key not in tokens.get(ns, {})
    ]
    problems += _check_colors(tokens.get("colors", {}))
    if problems:
        raise CozyError("invalid theme tokens:\n" + "\n".join(f"  {p}" for p in problems))


def derive(tokens: dict[str, Any]) -> None:
    c = tokens["colors"]
    c.setdefault("info", c["accent"])
    c.setdefault("selection", mix(c["bg"], c["primary"], 0.3))
    for name in ("primary", "secondary", "accent", "error"):
        c.setdefault(f"on_{name}", max((c["bg"], c["fg"]), key=lambda fg: contrast(fg, c[name])))
    border = c["border_active"]
    c["border_active_first"] = border[0] if isinstance(border, list) else border


def resolve_tokens(theme: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(overrides) - set(NAMESPACES))
    if unknown:
        raise CozyError(f"[vars] has unknown sections: {', '.join(unknown)} (allowed: {', '.join(NAMESPACES)})")
    tokens = {ns: dict(theme.get(ns, {})) for ns in NAMESPACES}
    tokens = deep_merge(tokens, overrides)
    validate(tokens)
    derive(tokens)
    return tokens
