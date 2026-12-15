import shutil
import subprocess
import time

from . import state
from .config import load_icons
from .paths import Paths


def welcome(paths: Paths) -> None:
    if state.load(paths).get("session", {}).get("welcomed"):
        return
    if not shutil.which("notify-send"):
        return
    # Give the notification daemon time to start, or D-Bus would launch it without cozy's config.
    time.sleep(4)
    icons = load_icons(paths)
    body = "\n".join([
        f"{icons.get('keyboard', '')}  SUPER + /   all keybinds",
        f"{icons.get('menu', '')}  SUPER + Space   cozy menu",
        f"{icons.get('apps', '')}  SUPER + A   apps",
        f"{icons.get('terminal', '')}  SUPER + T   terminal",
    ])
    subprocess.run(["notify-send", "-a", "cozyland", "-t", "15000", "Welcome to cozyland", body], capture_output=True)
    state.update(paths, "session", "welcomed", True)
