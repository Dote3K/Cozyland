import os
import shutil
import time
from pathlib import Path

from . import CozyError
from .paths import Paths


def targets(paths: Paths) -> dict[str, tuple[Path, Path]]:
    user = paths.dots / "user"
    files = {f"hypr/{p.name}": (p, paths.hypr_config / p.name) for p in sorted((user / "hypr").glob("*.lua"))}
    nvim = paths.hypr_config.parent / "nvim"
    for p in sorted((user / "nvim").rglob("*.lua")):
        rel = p.relative_to(user / "nvim")
        files[f"nvim/{rel}"] = (p, nvim / rel)
    files["cozyland.toml"] = (user / "cozyland.toml", paths.user_config)
    return files


def _template_text(paths: Paths, name: str, source: Path) -> str:
    text = source.read_text()
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    if name == "hypr/hyprland.lua" and data_home != Path.home() / ".local/share":
        text = text.replace("~/.local/share/cozyland", f"{data_home}/cozyland")
    return text


def status(paths: Paths) -> list[tuple[str, str]]:
    rows = []
    for name, (source, dest) in targets(paths).items():
        if not dest.exists():
            rows.append((name, "missing"))
        elif dest.read_text() == _template_text(paths, name, source):
            rows.append((name, "default"))
        else:
            rows.append((name, "edited"))
    return rows


def reset(paths: Paths, name: str) -> Path | None:
    files = targets(paths)
    if name not in files:
        raise CozyError(f"cannot reset {name!r}; choose one of: {', '.join(files)}")
    source, dest = files[name]
    backup = None
    if dest.exists():
        backup = dest.with_name(f"{dest.name}.bak.{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(dest, backup)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(_template_text(paths, name, source))
    return backup
