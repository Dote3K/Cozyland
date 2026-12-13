import importlib.util
from pathlib import Path

from . import CozyError
from .paths import Paths


def available(paths: Paths) -> list[Path]:
    return sorted((paths.dots / "migrations").glob("*.py"))


def _marker(paths: Paths, migration: Path) -> Path:
    return paths.state / "migrations" / migration.stem


def pending(paths: Paths) -> list[Path]:
    return [m for m in available(paths) if not _marker(paths, m).exists()]


def mark(paths: Paths, migration: Path) -> None:
    marker = _marker(paths, migration)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


def mark_all(paths: Paths) -> int:
    # A fresh install already has the current layout, so nothing written for older ones may run on it.
    todo = pending(paths)
    for migration in todo:
        mark(paths, migration)
    return len(todo)


def run_pending(paths: Paths) -> list[str]:
    done = []
    for migration in pending(paths):
        spec = importlib.util.spec_from_file_location(f"cozy_migration_{migration.stem.replace('-', '_')}", migration)
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
            module.migrate(paths)
        except Exception as err:
            # Later migrations may rely on this one, so stop here and retry it on the next update.
            raise CozyError(f"migration {migration.name} failed: {err}\n"
                            f"  finished before it: {', '.join(done) or 'none'}; run cozy update again once fixed") from err
        mark(paths, migration)
        done.append(migration.stem)
    return done
