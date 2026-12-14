import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import tomlkit

from .paths import Paths

MARKER_TEXT = "cozyland: the next line is managed by `cozy apply`"
MARKER = f"# {MARKER_TEXT}"


def ensure_line(file: Path, line: str, touched: Path, marker: str = MARKER, replaces: str | None = None) -> bool:
    if file.exists():
        lines = file.read_text().splitlines()
        # For apps whose last setting wins: the user's own line is swapped for cozy's in place.
        match = next((i for i, text in enumerate(lines) if re.match(replaces, text)), None) if replaces else None
        if marker in lines[:-1]:
            at = lines.index(marker) + 1
            if lines[at] == line:
                return False
            lines[at] = line
        elif match is not None and lines[match] == line:
            # Apps that rewrite their config drop the marker; the setting itself is still cozy's.
            return False
        else:
            backup = file.with_name(f"{file.name}.bak.{time.strftime('%Y%m%d-%H%M%S')}")
            shutil.copy2(file, backup)
            _record(touched, file, backup)
            if match is not None:
                lines[match:match + 1] = [marker, line]
            else:
                # At the top, so the user's own settings below still win.
                lines[0:0] = [marker, line, ""]
        file.write_text("\n".join(lines) + "\n")
    else:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"{marker}\n{line}\n")
        _record(touched, file, None)
    return True


def ensure_link(file: Path, source: Path, touched: Path) -> bool:
    if file.is_symlink() and Path(file.readlink()) == source:
        return False
    backup = None
    if file.exists() or file.is_symlink():
        backup = file.with_name(f"{file.name}.bak.{time.strftime('%Y%m%d-%H%M%S')}")
        file.rename(backup)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.symlink_to(source)
    _record(touched, file, backup)
    return True


def _record(touched: Path, file: Path, backup: Path | None) -> None:
    doc = tomlkit.parse(touched.read_text()) if touched.exists() else tomlkit.document()
    entry = tomlkit.table()
    entry["added"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    if backup is not None:
        entry["backup"] = str(backup)
    doc[str(file)] = entry
    touched.parent.mkdir(parents=True, exist_ok=True)
    touched.write_text(tomlkit.dumps(doc))


def apply_all(paths: Paths, injects: list[dict[str, Any]]) -> list[str]:
    changes = []
    for spec in injects:
        file = Path(spec["file"]).expanduser()
        if spec.get("link"):
            if ensure_link(file, Path(spec["source"]), paths.state / "touched.toml"):
                changes.append(f"linked {file} to the build")
            continue
        marker = spec.get("comment", "# {}").format(MARKER_TEXT)
        if ensure_line(file, spec["line"], paths.state / "touched.toml", marker, spec.get("replaces")):
            changes.append(f"linked theme into {file}")
        if spec.get("reload"):
            subprocess.run(spec["reload"], shell=True, capture_output=True)
    return changes
