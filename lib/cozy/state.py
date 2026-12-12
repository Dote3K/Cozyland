from typing import Any

import tomlkit

from .paths import Paths


def load(paths: Paths) -> dict[str, Any]:
    path = paths.state / "state.toml"
    return tomlkit.parse(path.read_text()).unwrap() if path.exists() else {}


def update(paths: Paths, section: str, key: str, value: Any) -> None:
    path = paths.state / "state.toml"
    doc = tomlkit.parse(path.read_text()) if path.exists() else tomlkit.document()
    if section not in doc:
        doc[section] = tomlkit.table()
    doc[section][key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(tomlkit.dumps(doc))
    tmp.replace(path)
