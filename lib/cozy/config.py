import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import CozyError
from .paths import Paths


@dataclass
class UserConfig:
    theme: str = "tokyonight"
    vars: dict[str, Any] = field(default_factory=dict)
    components: dict[str, Any] = field(default_factory=dict)
    modules: dict[str, Any] = field(default_factory=dict)
    palette: str = "theme"
    aur_helper: str = ""


PALETTES = ("theme", "wallpaper", "hybrid")


def read_toml(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as err:
        raise CozyError(f"{path}: {err}") from err


def load_user_config(path: Path) -> UserConfig:
    if not path.exists():
        return UserConfig()
    data = read_toml(path)
    if data.get("palette", "theme") not in PALETTES:
        raise CozyError(f"{path}: palette must be one of {', '.join(PALETTES)}, got {data['palette']!r}")
    return UserConfig(
        theme=data.get("theme", UserConfig.theme),
        vars=data.get("vars", {}),
        components=data.get("components", {}),
        modules=data.get("modules", {}),
        palette=data.get("palette", UserConfig.palette),
        aur_helper=data.get("aur_helper", UserConfig.aur_helper),
    )


def load_icons(paths: Paths) -> dict[str, str]:
    icons_file = paths.dots / "core" / "icons.toml"
    icons = read_toml(icons_file) if icons_file.exists() else {}
    if (paths.config / "icons.toml").exists():
        icons.update(read_toml(paths.config / "icons.toml"))
    return icons
