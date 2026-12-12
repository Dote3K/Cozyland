import tomllib
from typing import Any

import tomlkit

from . import CozyError
from .config import read_toml
from .paths import Paths


def _load(paths: Paths) -> tomlkit.TOMLDocument:
    path = paths.user_config
    return tomlkit.parse(path.read_text()) if path.exists() else tomlkit.document()


def _save(paths: Paths, doc: tomlkit.TOMLDocument) -> None:
    path = paths.user_config
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(tomlkit.dumps(doc))
    tmp.replace(path)


def set_value(paths: Paths, dotted: str, value: Any) -> None:
    doc = _load(paths)
    *tables, key = dotted.split(".")
    node: Any = doc
    for name in tables:
        if name not in node:
            node[name] = tomlkit.table()
        node = node[name]
        if not isinstance(node, dict):
            raise CozyError(f"{dotted}: {name} is not a table in cozyland.toml")
    node[key] = value
    _save(paths, doc)


def module_default(paths: Paths, name: str) -> bool:
    manifest = paths.find("modules", name, "module.toml")
    if manifest is None:
        raise CozyError(f"unknown module {name!r}")
    return bool(read_toml(manifest).get("default", False))


def set_module(paths: Paths, name: str, enabled: bool) -> None:
    # Store only the difference from the module's default, as cozyland.toml documents.
    default = module_default(paths, name)
    doc = _load(paths)
    if "modules" not in doc:
        doc["modules"] = tomlkit.table()
    table = doc["modules"]
    for key in ("enable", "disable"):
        items = [n for n in table.get(key, []) if n != name]
        if (key == "enable" and enabled and not default) or (key == "disable" and not enabled and default):
            items.append(name)
        if items:
            table[key] = sorted(items)
        elif key in table:
            del table[key]
    _save(paths, doc)


def parse_value(text: str) -> Any:
    try:
        return tomllib.loads(f"v = {text}")["v"]
    except tomllib.TOMLDecodeError:
        return text
