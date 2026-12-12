import os
import secrets
import shutil
import time
from pathlib import Path

LINK = "build"
PREFIX = "build."


def create(state: Path) -> Path:
    state.mkdir(parents=True, exist_ok=True)
    target = state / f"{PREFIX}{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"
    target.mkdir()
    return target


def builds(state: Path) -> list[Path]:
    return sorted(p for p in state.glob(PREFIX + "*") if p.is_dir() and not p.is_symlink())


def current(state: Path) -> Path | None:
    link = state / LINK
    return link.resolve() if link.is_symlink() and link.exists() else None


def previous(state: Path) -> Path | None:
    active = current(state)
    if active is None:
        return None
    older = [b for b in builds(state) if b.name < active.name]
    return older[-1] if older else None


def activate(state: Path, target: Path) -> None:
    staging = state / f".{LINK}.next"
    if staging.is_symlink() or staging.exists():
        staging.unlink()
    staging.symlink_to(target.name)
    os.replace(staging, state / LINK)


def prune(state: Path, keep: int = 2) -> None:
    active = current(state)
    others = [b for b in builds(state) if b != active]
    for stale in others[: max(0, len(others) - (keep - 1))]:
        shutil.rmtree(stale, ignore_errors=True)
