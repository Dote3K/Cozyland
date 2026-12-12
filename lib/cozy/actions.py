import json
import os
import shlex

from . import CozyError
from .paths import Paths


def load(paths: Paths) -> dict[str, str]:
    path = paths.build / "actions.json"
    if not path.exists():
        raise CozyError("no active build: run cozy apply")
    return json.loads(path.read_text())


def run(paths: Paths, name: str, extra: list[str] | None = None) -> int:
    actions = load(paths)
    if name not in actions:
        raise CozyError(f"action {name} is not available")
    command = " ".join([actions[name], *map(shlex.quote, extra or [])])
    os.execvp("sh", ["sh", "-c", command])
