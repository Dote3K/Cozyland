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
    # Saves a Python start per keypress.
    call = re.compile(re.escape(cozy) + r" action ([\w.]+)")

    def swap(match: re.Match[str]) -> str:
        target = actions.get(match.group(1))
        return target if target and not SHELL.search(target) and not call.search(target) else match.group(0)

    return {name: call.sub(swap, command) for name, command in actions.items()}


def inline_json(text: str, actions: dict[str, str], cozy: str) -> str:
    # Only a call that ends its string is replaced, so nothing after it can bind to the inserted command.
    call = re.compile(r'"((?:[^"\\]*; )?)' + re.escape(cozy) + r' action ([\w.]+)"')

    def swap(match: re.Match[str]) -> str:
        target = actions.get(match.group(2))
        return f'"{match.group(1)}{json.dumps(target, ensure_ascii=False)[1:-1]}"' if target else match.group(0)

    return call.sub(swap, text)
