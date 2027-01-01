import json
import subprocess
from pathlib import Path
from typing import Any

from . import hypr

MANIFEST = "services.json"


def unit_name(name: str) -> str:
    return f"cozy-{name}.service"


def read(build_dir: Path | None) -> dict[str, dict[str, Any]]:
    if build_dir is None or not (build_dir / MANIFEST).exists():
        return {}
    return json.loads((build_dir / MANIFEST).read_text())


def write(build_dir: Path, services: dict[str, dict[str, Any]]) -> None:
    (build_dir / MANIFEST).write_text(json.dumps(services, indent=2) + "\n")


def _systemctl(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def is_active(name: str) -> bool:
    return _systemctl("is-active", unit_name(name)).stdout.strip() in ("active", "activating", "reloading")


def start(name: str, command: str) -> None:
    subprocess.run(f"uwsm app -s b -t service -p Restart=on-failure -u {unit_name(name)} -- {command}", shell=True, capture_output=True)


def reload(name: str, spec: dict[str, Any]) -> None:
    policy = spec.get("reload", "restart")
    if policy.startswith("command:"):
        if subprocess.run(policy.removeprefix("command:"), shell=True, capture_output=True).returncode == 0:
            return
    _systemctl("restart", unit_name(name))


def sync(old: dict[str, dict[str, Any]], new: dict[str, dict[str, Any]]) -> list[str]:
    if not hypr.in_session():
        return []
    changes = []
    for name in sorted(set(old) - set(new)):
        _systemctl("stop", unit_name(name))
        changes.append(f"stopped {name}")
    for name, spec in new.items():
        if not is_active(name):
            start(name, spec["command"])
            changes.append(f"started {name}")
        elif old.get(name, {}).get("digest") != spec["digest"]:
            if old.get(name, {}).get("command") != spec["command"]:
                # A restart would run the old command again: the unit keeps the one it was made with.
                _systemctl("stop", unit_name(name))
                start(name, spec["command"])
            else:
                reload(name, spec)
            changes.append(f"reloaded {name}")
    return changes
