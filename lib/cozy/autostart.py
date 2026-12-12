import subprocess
from pathlib import Path

from . import hypr
from .paths import Paths

MARKER = "X-Cozyland-Managed=true"


def _dir(paths: Paths) -> Path:
    return paths.config.parent / "autostart"


def _unit(entry: str) -> str:
    name = entry.removesuffix(".desktop")
    escaped = subprocess.run(["systemd-escape", name], capture_output=True, text=True).stdout.strip() or name
    return f"app-{escaped}@autostart.service"


def sync(paths: Paths, hidden: list[str]) -> list[str]:
    # A system autostart entry for an app cozy runs as a service would start a second copy;
    # Hidden=true in the user's autostart dir is the XDG way to switch it off for this user.
    folder = _dir(paths)
    changes = []
    for entry in hidden:
        target = folder / entry
        if not target.exists():
            folder.mkdir(parents=True, exist_ok=True)
            target.write_text(f"[Desktop Entry]\nType=Application\nName={entry}\nHidden=true\n{MARKER}\n")
            changes.append(f"hid autostart entry {entry}")
        if hypr.in_session():
            subprocess.run(["systemctl", "--user", "stop", _unit(entry)], capture_output=True)
    if folder.is_dir():
        for path in folder.glob("*.desktop"):
            if path.name not in hidden and MARKER in path.read_text():
                path.unlink()
                changes.append(f"restored autostart entry {path.name}")
    return changes
