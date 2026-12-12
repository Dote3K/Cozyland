import shutil
from pathlib import Path
from typing import Any

from . import CozyError, build, hypr
from .config import load_user_config, read_toml
from .luaser import to_lua_module
from .paths import Paths
from .tokens import deep_merge, resolve_tokens


def load_theme(paths: Paths, name: str) -> dict[str, Any]:
    # A user theme with a shipped name is a partial override, so dots updates still reach it.
    layers = [base / "themes" / name / "theme.toml" for base in reversed(paths.search)]
    found = [path for path in layers if path.exists()]
    if not found:
        searched = ", ".join(str(base / "themes") for base in paths.search)
        raise CozyError(f"theme '{name}' not found (searched {searched})")
    theme: dict[str, Any] = {}
    for path in found:
        theme = deep_merge(theme, read_toml(path))
    return theme


def resolve(paths: Paths) -> dict[str, Any]:
    config = load_user_config(paths.user_config)
    theme = load_theme(paths, config.theme)
    return {
        "theme": config.theme,
        "tokens": resolve_tokens(theme, config.vars),
        "actions": {},
        "services": [],
        "load": [],
    }


def render(paths: Paths, resolved: dict[str, Any]) -> Path:
    target = build.create(paths.state)
    try:
        (target / "resolved.lua").write_text(to_lua_module(resolved))
        errors = hypr.verify(paths.dots, target)
        if errors:
            raise CozyError("the new build failed validation, keeping the current one:\n" + "\n".join(f"  {e}" for e in errors))
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return target


def apply(paths: Paths, dry_run: bool = False) -> Path | None:
    target = render(paths, resolve(paths))
    if dry_run:
        shutil.rmtree(target)
        return None
    build.activate(paths.state, target)
    build.prune(paths.state)
    hypr.reload()
    return target


def rollback(paths: Paths) -> Path:
    target = build.previous(paths.state)
    if target is None:
        raise CozyError("no previous build to roll back to")
    build.activate(paths.state, target)
    hypr.reload()
    return target
