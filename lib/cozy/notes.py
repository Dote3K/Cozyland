import shutil
import subprocess
from pathlib import Path


def notes_file() -> Path:
    # Plain markdown in the user's Documents, one note per line, so it is easy to read, edit and back up.
    documents = Path.home() / "Documents"
    if shutil.which("xdg-user-dir"):
        found = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, text=True).stdout.strip()
        if found and Path(found) != Path.home():
            documents = Path(found)
    return documents / "Notes" / "notes.md"


def load() -> list[str]:
    path = notes_file()
    if not path.exists():
        return []
    return [line[2:] for line in path.read_text().splitlines() if line.startswith("- ")]


def _save(notes: list[str]) -> None:
    path = notes_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(f"- {note}\n" for note in notes))
    tmp.replace(path)


def add(text: str) -> None:
    text = " ".join(text.split())
    if text:
        _save([text, *load()])


def delete(index: int) -> None:
    notes = load()
    if 0 <= index < len(notes):
        del notes[index]
        _save(notes)
