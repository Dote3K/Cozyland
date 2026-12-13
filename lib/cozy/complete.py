import argparse
from pathlib import Path

from .config import load_user_config, read_toml
from .paths import Paths

PALETTES = {"theme": "colors from the theme", "wallpaper": "colors from the wallpaper",
            "hybrid": "theme colors, accents from the wallpaper"}


def _dirs(paths: Paths, *parts: str) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for base in paths.search:
        root = base.joinpath(*parts)
        if root.is_dir():
            for child in sorted(root.iterdir()):
                if child.is_dir():
                    found.setdefault(child.name, child)
    return found


def commands() -> list[str]:
    from .cli import parser

    sub = next(a for a in parser()._actions if isinstance(a, argparse._SubParsersAction))
    helps = {choice.dest: choice.help for choice in sub._choices_actions}
    return [f"{name}\t{helps[name]}" for name in sub.choices if name in helps and helps[name] != argparse.SUPPRESS]


def themes(paths: Paths) -> list[str]:
    rows = []
    for name, directory in _dirs(paths, "themes").items():
        if (directory / "theme.toml").exists():
            rows.append(f"{name}\t{read_toml(directory / 'theme.toml').get('meta', {}).get('name', name)}")
    return rows


def _impl_dir(paths: Paths, role: str) -> Path | None:
    role_dir = _dirs(paths, "components").get(role)
    if role_dir is None:
        return None
    meta = read_toml(role_dir / "role.toml") if (role_dir / "role.toml").exists() else {}
    impl = load_user_config(paths.user_config).components.get(role, {}).get("impl", meta.get("default"))
    return _dirs(paths, "components", role).get(str(impl))


def set_keys(paths: Paths) -> list[str]:
    rows = ["theme\tcolor theme", "palette\twhere colors come from"]
    for role in _dirs(paths, "components"):
        impls = [n for n, d in _dirs(paths, "components", role).items() if (d / "impl.toml").exists()]
        if len(impls) > 1:
            rows.append(f"components.{role}.impl\twhich program fills the {role} role")
        impl = _impl_dir(paths, role)
        if impl is not None and len(_dirs(paths, "components", role, impl.name, "styles")) > 1:
            rows.append(f"components.{role}.style\tlook of the {role}")
    return rows


def set_values(paths: Paths, key: str) -> list[str]:
    if key == "theme":
        return themes(paths)
    if key == "palette":
        return [f"{k}\t{v}" for k, v in PALETTES.items()]
    parts = key.split(".")
    if len(parts) == 3 and parts[0] == "components":
        role, field = parts[1], parts[2]
        if field == "impl":
            return [n for n, d in _dirs(paths, "components", role).items() if (d / "impl.toml").exists()] + ["none"]
        if field == "style" and (impl := _impl_dir(paths, role)) is not None:
            return list(_dirs(paths, "components", role, impl.name, "styles"))
    return []


def modules(paths: Paths) -> list[str]:
    return [name for name, d in _dirs(paths, "modules").items() if (d / "module.toml").exists()]


def actions(paths: Paths) -> list[str]:
    from .actions import load

    try:
        return sorted(load(paths))
    except Exception:
        return []


def modes(paths: Paths) -> list[str]:
    from .modes import available

    return ["list", "restore", *(f"{name}\t{spec.get('label', name)}" for name, spec in sorted(available(paths).items()))]


def wallpapers(paths: Paths) -> list[str]:
    from . import wallpaper

    keywords = ["fetch\tdownload the theme's wallpapers", "restore\tshow the saved wallpaper",
                "next\tnext wallpaper", "prev\tprevious wallpaper"]
    theme = load_user_config(paths.user_config).theme
    return keywords + [str(p) for p in wallpaper.images(theme)]


def reset_files(paths: Paths) -> list[str]:
    from . import reset

    return [f"{name}\t{state}" for name, state in reset.status(paths)]


def menu_sections(paths: Paths) -> list[str]:
    from .menu import Menu

    return [item.label.lower() for item in Menu(paths).root() if item.children]


def candidates(paths: Paths, what: str, words: list[str]) -> list[str]:
    simple = {
        "themes": themes, "set-keys": set_keys, "modules": modules, "actions": actions, "modes": modes,
        "wallpapers": wallpapers, "reset-files": reset_files, "menu-sections": menu_sections,
    }
    if what == "commands":
        return commands()
    if what == "set-values":
        return set_values(paths, words[0]) if words else []
    return simple[what](paths) if what in simple else []
