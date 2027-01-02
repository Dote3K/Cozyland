import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from . import CozyError, build, hypr, pacman
from .apply import plan
from .paths import Paths

OK, WARN, FAIL = "✓", "!", "✗"


def _run(*cmd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True)


def packages(paths: Paths) -> list[str]:
    lines = (paths.dots / "packages" / "base.txt").read_text().splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def missing_packages(names: list[str]) -> list[str]:
    return _run("pacman", "-T", *names).stdout.split()


def check_hyprland(paths: Paths) -> tuple[str, str]:
    found = hypr.version()
    if found is None:
        return FAIL, "Hyprland is not installed"
    if not found.startswith("0.57."):
        return WARN, f"Hyprland {found} (cozyland targets 0.57)"
    return OK, f"Hyprland {found}"


def check_packages(paths: Paths) -> tuple[str, str]:
    missing = missing_packages(packages(paths))
    if missing:
        return FAIL, f"missing packages, install with:\n    {pacman.install_command(paths, *missing)}"
    return OK, "all base packages installed"


def check_session(paths: Paths) -> tuple[str, str]:
    if _run("systemctl", "is-enabled", "sddm.service").stdout.strip() != "enabled":
        return WARN, "SDDM is not enabled: sudo systemctl enable sddm"
    if _run("systemctl", "--user", "is-active", "graphical-session.target").stdout.strip() != "active":
        return WARN, 'not in a uwsm session: pick "Hyprland (uwsm-managed)" in SDDM'
    return OK, "SDDM and uwsm session"


def check_login(paths: Paths) -> tuple[str, str]:
    from . import sddm

    if not (paths.build / "sddm").is_dir():
        return OK, "login screen: cozy theme off"
    problem = sddm.status()
    return (WARN, problem) if problem else (OK, "login screen follows the cozy theme")


def check_spotify(paths: Paths) -> tuple[str, str]:
    from . import spotify

    if not (paths.build / "spotify").is_dir():
        return OK, "Spotify theme: module off"
    problem = spotify.status(paths)
    return (WARN, problem) if problem else (OK, "Spotify follows the cozy theme")


def check_install(paths: Paths) -> tuple[str, str]:
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    link = data_home / "cozyland"
    if not link.exists() or link.resolve() != paths.dots:
        return FAIL, f"{link} does not point to {paths.dots}: run install.sh"
    entry = paths.hypr_config / "hyprland.lua"
    if not entry.exists() or "cozyland/hypr/init" not in entry.read_text():
        return FAIL, f"{entry} does not load cozyland: run install.sh"
    if shutil.which("cozy") is None:
        return WARN, "cozy is not on PATH (expected ~/.local/bin/cozy)"
    return OK, "dots, Hyprland entry point and cozy command installed"


def check_config(paths: Paths) -> tuple[str, str]:
    try:
        p = plan(paths)
    except CozyError as err:
        return FAIL, str(err)
    if p.warnings:
        return WARN, "config warnings:\n" + "\n".join(f"    {w}" for w in p.warnings)
    return OK, f"config valid, theme {p.theme}, {len(p.units)} components and modules"


def check_build(paths: Paths) -> tuple[str, str]:
    active = build.current(paths.state)
    if active is None:
        return FAIL, "no active build: run cozy apply"
    return OK, f"active build {active.name}"


def check_services(paths: Paths) -> tuple[str, str]:
    from . import services

    names = list(services.read(build.current(paths.state)))
    if not names:
        return OK, "no services"
    if not hypr.in_session():
        return OK, f"{len(names)} services (not in a Hyprland session, not checked)"
    down = [n for n in names if not services.is_active(n)]
    if down:
        units = " ".join(services.unit_name(n) for n in down)
        return FAIL, f"services not running: {', '.join(down)}\n    see: journalctl --user -u {units.split()[0]}"
    return OK, f"{len(names)} services running"


CHECKS: list[Callable[[Paths], tuple[str, str]]] = [
    check_hyprland, check_packages, check_session, check_login, check_spotify, check_install, check_config, check_build, check_services,
]


def run(paths: Paths) -> int:
    failed = False
    for check in CHECKS:
        mark, message = check(paths)
        failed |= mark == FAIL
        print(f"{mark} {message}")
    return 1 if failed else 0
