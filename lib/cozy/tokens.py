import re
from typing import Any

from . import CozyError
from .color import scheme
from .color.model import luminance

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

# A theme's character beyond its colors. Optional, so older and imported themes keep the reference look.
DECO_DEFAULTS: dict[str, Any] = {
    "border_style": "gradient",
    "border_angle": 45,
    "blur_size": 6,
    "blur_passes": 3,
    "blur_style": "kawase",
    "shadow_range": 12,
    "shadow_opacity": 0.6,
    "panel_opacity": 1.0,
    "animation": "smooth",
    "shader": "none",
}
CHOICES = {
    "border_style": ("solid", "gradient", "animated"),
    "animation": ("smooth", "snappy", "bouncy", "gentle"),
    # Hyprland's blur variants that stay still; the animated ones cost GPU all the time.
    "blur_style": ("kawase", "frost", "acrylic", "haze"),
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
    deco = tokens.get("deco", {})
    for key, allowed in CHOICES.items():
        if key in deco and deco[key] not in allowed:
            problems.append(f"deco.{key} must be one of {', '.join(allowed)}, got {deco[key]!r}")
    if "panel_opacity" in deco and not 0 < deco["panel_opacity"] <= 1:
        problems.append("deco.panel_opacity must be above 0 and at most 1")
    if "shadow_color" in deco and not (isinstance(deco["shadow_color"], str) and HEX.match(deco["shadow_color"])):
        problems.append("deco.shadow_color must be #rrggbb")
    if problems:
        raise CozyError("invalid theme tokens:\n" + "\n".join(f"  {p}" for p in problems))


def resolve_tokens(theme: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(overrides) - set(NAMESPACES))
    if unknown:
        raise CozyError(f"[vars] has unknown sections: {', '.join(unknown)} (allowed: {', '.join(NAMESPACES)})")
    tokens = {ns: dict(theme.get(ns, {})) for ns in NAMESPACES}
    tokens = deep_merge(tokens, overrides)
    tokens["deco"] = {**DECO_DEFAULTS, **tokens["deco"]}
    validate(tokens)
    scheme.derive(tokens["colors"])
    tokens["deco"].setdefault("shadow_color", tokens["colors"]["bg_alt"])
    return tokens


def theme_from_base16(source: dict[str, str], template: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    colors, fixes = scheme.from_base16(source)
    dark = luminance(colors["bg"]) < 0.5
    gtk = dict(template.get("gtk", {}))
    gtk.update(scheme="dark" if dark else "light", theme="adw-gtk3-dark" if dark else "adw-gtk3",
               icons="Papirus-Dark" if dark else "Papirus-Light")
    meta = {"name": source.get("name") or source.get("scheme") or "Imported", "source": "base16"}
    if source.get("author"):
        meta["author"] = source["author"]
    theme = {"meta": meta, "colors": colors, "deco": dict(template.get("deco", {})),
             "font": dict(template.get("font", {})), "gtk": gtk}
    return theme, fixes
