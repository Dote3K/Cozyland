import argparse
import os
import subprocess
import sys

from . import CozyError, migrate
from .paths import Paths


def _git(paths: Paths, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(paths.dots), *args], capture_output=True, text=True)


def pull(paths: Paths) -> str | None:
    if _git(paths, "rev-parse", "--is-inside-work-tree").returncode != 0:
        raise CozyError(f"{paths.dots} is not a git checkout, so it cannot update itself; "
                        "clone the repo again and run its install.sh")
    upstream = _git(paths, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if upstream.returncode != 0:
        print("cozy: this checkout tracks no remote branch, skipping git pull")
        return None
    before = _git(paths, "rev-parse", "HEAD").stdout.strip()
    print(f"cozy: pulling {upstream.stdout.strip()}")
    if subprocess.run(["git", "-C", str(paths.dots), "pull", "--ff-only", "--quiet"]).returncode != 0:
        raise CozyError("git pull --ff-only failed (local changes or a branch that diverged); nothing was changed")
    after = _git(paths, "rev-parse", "HEAD").stdout.strip()
    if before == after:
        print("cozy: already up to date")
        return None
    print(_git(paths, "log", "--oneline", "--no-decorate", f"{before}..{after}").stdout.rstrip())
    return before


def finish(paths: Paths) -> int:
    from .doctor import run as doctor

    for name in migrate.run_pending(paths):
        print(f"cozy: ran migration {name}")
    print("cozy: checking the installation")
    healthy = doctor(paths) == 0
    if not healthy:
        # apply still runs: a unit with a missing package disables itself with a warning.
        print("cozy: some checks failed; see above (install missing packages with pacman, cozy never does it)")
    from .cli import cmd_apply

    code = cmd_apply(paths, argparse.Namespace(dry_run=False))
    if (paths.build / "spotify").is_dir():
        from . import spotify

        try:
            for change in spotify.update(paths):
                print(f"cozy: {change}")
        except CozyError as err:
            print(f"cozy: warning: {err}", file=sys.stderr)
    return code


def update(paths: Paths, resumed: bool = False) -> int:
    if not resumed and pull(paths) is not None:
        # This process still runs the old code; migrations and apply must come from the new checkout.
        cozy = str(paths.dots / "bin" / "cozy")
        # execv drops anything still buffered, such as the list of new commits when output is piped.
        sys.stdout.flush()
        os.execv(sys.executable, [sys.executable, cozy, "update", "--resume"])
    return finish(paths)
