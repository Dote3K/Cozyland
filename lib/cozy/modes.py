import json
import subprocess
from pathlib import Path
from typing import Any

from . import CozyError, hypr, state
from .luaser import to_lua_module
from .paths import Paths


def available(paths: Paths) -> dict[str, dict[str, Any]]:
    path = paths.build / "modes.json"
    return json.loads(path.read_text()) if path.exists() else {}


def active(paths: Paths) -> dict[str, bool]:
    return {k: bool(v) for k, v in state.load(paths).get("modes", {}).items()}


def write_lua(paths: Paths) -> None:
    # Hyprland reads this on every (re)load, so a mode survives `hyprctl reload` and login.
    target = paths.state / "modes.lua"
    paths.state.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(to_lua_module({k: True for k, v in active(paths).items() if v}))
    tmp.replace(target)


def _run(command: str | None) -> None:
    if command:
        subprocess.run(command, shell=True, capture_output=True)


def set_mode(paths: Paths, name: str, value: str = "toggle") -> bool:
    modes = available(paths)
    if name not in modes:
        raise CozyError(f"unknown mode {name!r}, available: {', '.join(sorted(modes)) or 'none'}")
    on = not active(paths).get(name, False) if value == "toggle" else value == "on"
    state.update(paths, "modes", name, on)
    write_lua(paths)
    _run(modes[name].get("on" if on else "off"))
    hypr.reload()
    hypr.notify(f"{modes[name].get('label', name)} {'on' if on else 'off'}")
    return on


def restore(paths: Paths) -> None:
    write_lua(paths)
    modes = available(paths)
    for name, on in active(paths).items():
        if on and name in modes:
            _run(modes[name].get("on"))
