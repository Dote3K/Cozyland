import json
import re
import shlex
import subprocess

from . import CozyError
from .actions import load
from .paths import Paths

MODS = [(64, "SUPER"), (4, "CTRL"), (8, "ALT"), (1, "SHIFT")]
KEYS = {
    "mouse:272": "LMB", "mouse:273": "RMB", "mouse_down": "Scroll ↓", "mouse_up": "Scroll ↑",
    "slash": "/", "comma": ",", "period": ".", "Delete": "Del", "Escape": "Esc",
    "left": "←", "right": "→", "up": "↑", "down": "↓", "Print": "PrtSc",
}
CATEGORY = re.compile(r"^\[(?P<cat>[^\]]+)\]\s*(?P<text>.*)$")


def _keys(bind: dict) -> str:
    mods = [name for bit, name in MODS if bind["modmask"] & bit]
    key = bind["key"]
    key = KEYS.get(key, KEYS.get(key.lower(), key.removeprefix("XF86")))
    return " + ".join(mods + [key])


def rows() -> list[str]:
    result = subprocess.run(["hyprctl", "binds", "-j"], capture_output=True, text=True)
    if result.returncode != 0:
        raise CozyError("hyprctl binds failed; is Hyprland running?")
    grouped: dict[str, list[tuple[str, str]]] = {}
    for bind in json.loads(result.stdout):
        description = bind.get("description") or f"{bind['dispatcher']} {bind['arg']}".strip()
        match = CATEGORY.match(description)
        category, text = (match["cat"], match["text"]) if match else ("Other", description)
        grouped.setdefault(category, []).append((_keys(bind), text))
    width = max((len(k) for binds in grouped.values() for k, _ in binds), default=0) + 3
    return [f"{category:<11}{keys:<{width}}{text}" for category, binds in grouped.items() for keys, text in binds]


def show(paths: Paths, icon: str) -> int:
    actions = load(paths)
    if "launcher.dmenu" not in actions:
        print("\n".join(rows()))
        return 0
    command = f"{actions['launcher.dmenu']} -no-custom -p {shlex.quote(icon)}"
    subprocess.run(command, shell=True, input="\n".join(rows()), text=True, capture_output=True)
    return 0
