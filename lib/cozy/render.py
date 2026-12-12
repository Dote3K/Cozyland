import colorsys
from pathlib import Path
from typing import Any

import jinja2

from .colors import mix, nearest_accent, to_hex, to_rgb


def _rgba(color: str, alpha: float = 1.0) -> str:
    r, g, b = to_rgb(color)
    return f"rgba({r}, {g}, {b}, {alpha})"


def _hypr(color: str, alpha: float = 1.0) -> str:
    return f"rgba({color.lstrip('#')}{round(alpha * 255):02x})"


def _shift(color: str, percent: float) -> str:
    r, g, b = (c / 255 for c in to_rgb(color))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = max(0.0, min(1.0, l + percent / 100))
    return to_hex(tuple(c * 255 for c in colorsys.hls_to_rgb(h, l, s)))


def environment() -> jinja2.Environment:
    env = jinja2.Environment(
        undefined=jinja2.StrictUndefined,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,
    )
    env.filters.update(
        hex=lambda c: c,
        strip=lambda c: c.lstrip("#"),
        rgba=_rgba,
        rgb=lambda c: ", ".join(str(v) for v in to_rgb(c)),
        hypr=_hypr,
        lighten=lambda c, p: _shift(c, p),
        darken=lambda c, p: _shift(c, -p),
        mix=lambda c, other, ratio: mix(c, other, ratio),
        accent_name=nearest_accent,
    )
    return env


def render_string(env: jinja2.Environment, text: str, context: dict[str, Any], name: str = "<string>") -> str:
    try:
        return env.from_string(text).render(context)
    except jinja2.TemplateError as err:
        line = getattr(err, "lineno", None)
        where = f"{name}:{line}" if line else name
        raise RenderError(f"{where}: {err}") from err


class RenderError(Exception):
    pass


def render_tree(env: jinja2.Environment, sources: list[Path], target: Path, context: dict[str, Any]) -> None:
    # Later sources replace same-named files from earlier ones: impl templates, then style, then user.
    files: dict[Path, Path] = {}
    appends: dict[str, list[Path]] = {}
    for source in sources:
        if not source.is_dir():
            continue
        for path in sorted(p for p in source.rglob("*") if p.is_file()):
            rel = path.relative_to(source)
            if rel.name == "preview.png":
                continue
            if rel.stem == "user" and rel.parent == Path("."):
                appends.setdefault(rel.suffix, []).append(path)
                continue
            files[rel] = path
    for rel, path in files.items():
        out = target / (rel.with_suffix("") if rel.suffix == ".j2" else rel)
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            out.write_bytes(path.read_bytes())
            continue
        rendered = render_string(env, text, context, str(path))
        for extra in appends.get(out.suffix, []):
            rendered += "\n" + extra.read_text()
        out.write_text(rendered)
