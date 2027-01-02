import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .luaser import to_lua

RESULT_MARKER = "======== Config parsing result:"


def in_session() -> bool:
    return bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")) and shutil.which("hyprctl") is not None


def version() -> str | None:
    if shutil.which("Hyprland") is None:
        return None
    result = subprocess.run(["Hyprland", "--version"], capture_output=True, text=True)
    first = result.stdout.split()
    return first[1] if len(first) > 1 else None


def verify(dots: Path, build_dir: Path) -> list[str]:
    entry = (
        f"COZY_BUILD = {to_lua(str(build_dir))}\n"
        f"require({to_lua(str(dots / 'hypr' / 'init'))})\n"
        'assert(not Cozy.fallback, "cozyland: the new build was not loaded")\n'
    )
    with tempfile.TemporaryDirectory(prefix="cozy-verify-") as tmp:
        config = Path(tmp) / "hyprland.lua"
        config.write_text(entry)
        result = subprocess.run(
            ["Hyprland", "--verify-config", "-c", str(config)],
            capture_output=True, text=True, cwd="/", timeout=60,
            # Hyprland refuses to start without one, and a chroot of a new install has none.
            env={**os.environ, "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR") or tmp},
        )
    if result.returncode == 0:
        return []
    report = (result.stdout + result.stderr).split(RESULT_MARKER)[-1]
    return [line for line in report.splitlines() if line.strip()] or ["Hyprland --verify-config failed"]


def reload() -> bool:
    if not in_session():
        return False
    subprocess.run(["hyprctl", "reload"], capture_output=True)
    return True


def notify(message: str, error: bool = False) -> None:
    if not in_session():
        return
    if shutil.which("notify-send"):
        urgency = "critical" if error else "normal"
        subprocess.run(["notify-send", "-a", "cozyland", "-u", urgency, "cozyland", message], capture_output=True)
    else:
        subprocess.run(["hyprctl", "notify", "3" if error else "1", "6000", "0", f"cozyland: {message}"], capture_output=True)
