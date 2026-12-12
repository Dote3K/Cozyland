import argparse
import sys

from . import CozyError, hypr
from .paths import Paths, default_paths


def cmd_apply(paths: Paths, args: argparse.Namespace) -> int:
    from .apply import apply

    result = apply(paths, dry_run=args.dry_run)
    for warning in result.warnings:
        print(f"cozy: warning: {warning}", file=sys.stderr)
    if result.warnings:
        hypr.notify(f"{len(result.warnings)} warning(s), run cozy doctor", error=True)
    if result.build is None:
        print("cozy: build is valid (dry run, nothing changed)")
        return 0
    print(f"cozy: applied {result.build.name}" + ("" if hypr.in_session() else " (not in a Hyprland session, reload skipped)"))
    for change in result.changes:
        print(f"cozy: {change}")
    return 0


def cmd_rollback(paths: Paths, args: argparse.Namespace) -> int:
    from .apply import rollback

    target = rollback(paths)
    print(f"cozy: rolled back to {target.name}")
    return 0


def cmd_action(paths: Paths, args: argparse.Namespace) -> int:
    from .actions import run

    return run(paths, args.name)


def cmd_doctor(paths: Paths, args: argparse.Namespace) -> int:
    from .doctor import run

    return run(paths)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="cozy", description="Manage the cozyland Hyprland desktop.")
    sub = root.add_subparsers(dest="command", required=True, metavar="<command>")
    p_apply = sub.add_parser("apply", help="render the config and reload the desktop")
    p_apply.add_argument("--dry-run", action="store_true", help="validate without changing anything")
    p_apply.set_defaults(func=cmd_apply)
    sub.add_parser("rollback", help="switch back to the previous build").set_defaults(func=cmd_rollback)
    p_action = sub.add_parser("action", help="run a named action, e.g. launcher.drun")
    p_action.add_argument("name")
    p_action.set_defaults(func=cmd_action)
    sub.add_parser("doctor", help="check that everything cozyland needs is in place").set_defaults(func=cmd_doctor)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.func(default_paths(), args)
    except CozyError as err:
        print(f"cozy: {err}", file=sys.stderr)
        hypr.notify(str(err).splitlines()[0], error=True)
        return 1
