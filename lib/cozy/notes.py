import shutil
import subprocess
import textwrap
import time
from pathlib import Path

PREVIEW_LINES = 3
PREVIEW_WIDTH = 52


def notes_dir() -> Path:
    # One markdown file per note in the user's Documents, easy to read, edit, sync and back up.
    documents = Path.home() / "Documents"
    if shutil.which("xdg-user-dir"):
        found = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, text=True).stdout.strip()
        if found and Path(found) != Path.home():
            documents = Path(found)
    return documents / "Notes"


def load() -> list[tuple[Path, str]]:
    folder = notes_dir()
    if not folder.is_dir():
        return []
    notes = []
    for path in sorted(folder.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
        text = path.read_text().strip()
        if not text:
            # Clearing a note in the editor and saving deletes it.
            path.unlink()
            continue
        notes.append((path, text))
    return notes


def new_path() -> Path:
    folder = notes_dir()
    folder.mkdir(parents=True, exist_ok=True)
    base = time.strftime("%Y%m%d-%H%M%S")
    path, n = folder / f"{base}.md", 1
    while path.exists():
        path, n = folder / f"{base}-{n}.md", n + 1
    return path


def add(text: str) -> Path:
    path = new_path()
    path.write_text(text.strip() + "\n")
    return path


def preview(text: str) -> str:
    # Long lines wrap instead of being cut, so a one-line note still shows its first few lines.
    lines = [part for line in text.splitlines() for part in textwrap.wrap(line, PREVIEW_WIDTH) or [""]]
    shown = lines[:PREVIEW_LINES]
    if len(lines) > PREVIEW_LINES:
        shown[-1] += " …"
    return "\n".join(shown)
