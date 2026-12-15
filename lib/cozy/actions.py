import json
import os
import re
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


SHELL = re.compile(r"[|&;<>()$`\\]")


def inline(actions: dict[str, str], cozy: str) -> dict[str, str]:
    # `cozy action x` costs a Python start per keypress; a plain command can stand in its place, args and all.
    call = re.compile(re.escape(cozy) + r" action ([\w.]+)")

    def swap(match: re.Match[str]) -> str:
        target = actions.get(match.group(1))
        return target if target and not SHELL.search(target) and not call.search(target) else match.group(0)

    return {name: call.sub(swap, command) for name, command in actions.items()}
