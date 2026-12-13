import shutil
import subprocess
import time

from .paths import Paths

# checkupdates syncs a copy of the package databases (about a second or two), too slow to run on every menu open.
MAX_AGE = 1800
# Past this a count says more about the last successful check than about the system, so it is not shown.
SHOW_AGE = 86400


def _cache(paths: Paths):
    return paths.cache / "updates"


def available() -> bool:
    return shutil.which("checkupdates") is not None


def cached(paths: Paths, max_age: float = SHOW_AGE) -> int | None:
    try:
        if time.time() - _cache(paths).stat().st_mtime > max_age:
            return None
        return int(_cache(paths).read_text())
    except (OSError, ValueError):
        return None


def stale(paths: Paths) -> bool:
    try:
        return time.time() - _cache(paths).stat().st_mtime > MAX_AGE
    except OSError:
        return True


def refresh(paths: Paths) -> int | None:
    result = subprocess.run(["checkupdates"], capture_output=True, text=True)
    # Exit 2 means nothing to update; anything else but 0 is a failure (offline, locked database).
    if result.returncode not in (0, 2):
        return None
    count = len(result.stdout.splitlines()) if result.returncode == 0 else 0
    _cache(paths).parent.mkdir(parents=True, exist_ok=True)
    _cache(paths).write_text(f"{count}\n")
    return count
