import os
from dataclasses import dataclass
from pathlib import Path


def _xdg(var: str, default: str) -> Path:
    value = os.environ.get(var)
    return Path(value) if value else Path.home() / default


@dataclass(frozen=True)
class Paths:
    dots: Path
    config: Path
    state: Path
    cache: Path
    hypr_config: Path

    @property
    def search(self) -> list[Path]:
        return [self.config, self.dots]

    @property
    def user_config(self) -> Path:
        return self.config / "cozyland.toml"

    @property
    def build(self) -> Path:
        return self.state / "build"

    def find(self, *parts: str) -> Path | None:
        for base in self.search:
            candidate = base.joinpath(*parts)
            if candidate.exists():
                return candidate
        return None


def default_paths() -> Paths:
    config_home = _xdg("XDG_CONFIG_HOME", ".config")
    return Paths(
        dots=Path(__file__).resolve().parents[2],
        config=config_home / "cozyland",
        state=_xdg("XDG_STATE_HOME", ".local/state") / "cozyland",
        cache=_xdg("XDG_CACHE_HOME", ".cache") / "cozyland",
        hypr_config=config_home / "hypr",
    )
