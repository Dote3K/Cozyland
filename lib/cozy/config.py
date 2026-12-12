import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import CozyError


@dataclass
class UserConfig:
    theme: str = "tokyonight"
    vars: dict[str, Any] = field(default_factory=dict)
    components: dict[str, Any] = field(default_factory=dict)
    modules: dict[str, Any] = field(default_factory=dict)


def read_toml(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as err:
        raise CozyError(f"{path}: {err}") from err


def load_user_config(path: Path) -> UserConfig:
    if not path.exists():
        return UserConfig()
    data = read_toml(path)
    return UserConfig(
        theme=data.get("theme", UserConfig.theme),
        vars=data.get("vars", {}),
        components=data.get("components", {}),
        modules=data.get("modules", {}),
    )
