import shutil
import subprocess

from .config import load_user_config
from .paths import Paths

HELPERS = ("paru", "yay")


def aur_helper(paths: Paths) -> str | None:
    chosen = load_user_config(paths.user_config).aur_helper
    return next((name for name in (chosen, *HELPERS) if name in HELPERS and shutil.which(name)), None)


def install_command(paths: Paths, *names: str) -> str:
    lines = (paths.dots / "packages" / "aur.txt").read_text().splitlines()
    aur = dict(line.split() for line in lines if line.strip() and not line.startswith("#"))
    picked = []
    for name in names:
        if name in aur and subprocess.run(["pacman", "-Si", name], capture_output=True).returncode:
            name = aur[name]
        picked.append(name)
    return f"{aur_helper(paths) or 'sudo pacman'} -S --needed {' '.join(picked)}"


def upgrade_command(paths: Paths) -> str:
    return f"{aur_helper(paths) or 'sudo pacman'} -Syu"
