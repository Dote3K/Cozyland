import argparse
import sys
from pathlib import Path

from . import CozyError, hypr
from .paths import Paths, default_paths


def cmd_apply(paths: Paths, args: argparse.Namespace) -> int:
    from .apply import apply

    result = apply(paths, dry_run=args.dry_run)
    for warning in result.warnings:
        print(f"cozy: warning: {warning}", file=sys.stderr)
    if result.warnings:
        hypr.notify(f"{len(result.warnings)} warning(s): " + "; ".join(result.warnings), error=False)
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

    return run(paths, args.name, args.args)


def cmd_keybinds(paths: Paths, args: argparse.Namespace) -> int:
    from . import keybinds

    if args.print:
        print("\n".join(keybinds.rows()))
        return 0
    from .config import read_toml

    return keybinds.show(paths, read_toml(paths.dots / "core" / "icons.toml").get("keyboard", "keys"))


def cmd_wallpaper(paths: Paths, args: argparse.Namespace) -> int:
    from pathlib import Path

    from . import wallpaper

    if args.what == "fetch":
        name, _ = wallpaper.current_theme(paths)
        for path in wallpaper.fetch(name):
            print(f"cozy: downloaded {path}")
        wallpaper.prepare(paths)
        print(f"cozy: wallpapers for {name} are in {wallpaper.theme_dir(name)}")
        return 0
    if args.what == "restore":
        image = wallpaper.restore(paths)
    elif args.what in ("next", "prev"):
        image = wallpaper.step(paths, 1 if args.what == "next" else -1)
    else:
        image = wallpaper.set_path(paths, Path(args.what).expanduser())
    print(f"cozy: wallpaper {image}")
    return 0


def cmd_theme(paths: Paths, args: argparse.Namespace) -> int:
    from .apply import load_theme
    from .config import load_user_config
    from .themecheck import check

    names = sorted({p.parent.name for base in paths.search for p in (base / "themes").glob("*/theme.toml")})
    if args.what == "import":
        return _import_theme(paths, args)
    if args.what == "list":
        current = load_user_config(paths.user_config).theme
        for name in names:
            print(("* " if name == current else "  ") + name)
        return 0
    failed = False
    for name in [args.name] if args.name else names:
        problems = check(load_theme(paths, name), shipped=(paths.dots / "themes" / name / "theme.toml").exists())
        failed |= bool(problems)
        print(f"{'✗' if problems else '✓'} {name}" + "".join(f"\n    {p}" for p in problems))
    return 1 if failed else 0


def _import_theme(paths: Paths, args: argparse.Namespace) -> int:
    import re

    import tomlkit

    from .apply import load_theme
    from .color.scheme import parse_base16
    from .tokens import theme_from_base16
    from .config import UserConfig

    if not args.name:
        raise CozyError("usage: cozy theme import <scheme.yaml> [--as NAME]")
    source = Path(args.name).expanduser()
    if not source.is_file():
        raise CozyError(f"{source} is not a file")
    theme, fixes = theme_from_base16(parse_base16(source.read_text()), load_theme(paths, UserConfig.theme))
    slug = args.as_name or re.sub(r"[^a-z0-9]+", "-", theme["meta"]["name"].lower()).strip("-")
    target = paths.config / "themes" / slug / "theme.toml"
    if target.exists() and not args.force:
        raise CozyError(f"{target} exists; pass --force to replace it")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(tomlkit.dumps(theme))
    print(f"cozy: imported {theme['meta']['name']} as {slug} ({target})")
    for fix in fixes:
        print(f"  contrast fix: {fix}")
    from .wallpaper import theme_dir

    print(f"  wallpapers: put images in {theme_dir(slug)}")
    print(f"  use it: cozy set theme {slug}")
    return 0


def cmd_color(paths: Paths, args: argparse.Namespace) -> int:
    from .apply import current_tokens, load_theme
    from .color import report, roles, scheme
    from .color.model import contrast
    from .config import load_user_config
    from .tokens import resolve_tokens

    ansi = sys.stdout.isatty()
    if args.what == "contrast":
        if len(args.args) != 2:
            raise CozyError("usage: cozy color contrast <color> <color>")
        a, b = ("#" + v.lstrip("#").lower() for v in args.args)
        ratio = contrast(a, b)
        print(f"{report.swatch(a, ansi)}{report.swatch(b, ansi)}{a} on {b}: {ratio:.2f} ({report.grade(ratio)})")
        return 0
    config = load_user_config(paths.user_config)
    warnings: list[str] = []
    if args.what == "image":
        if len(args.args) != 1 or not Path(args.args[0]).expanduser().is_file():
            raise CozyError("usage: cozy color image <image file> [--mode wallpaper|hybrid]")
        theme = load_theme(paths, config.theme)
        shade = theme.get("gtk", {}).get("scheme", "dark")
        colors = scheme.wallpaper_colors(Path(args.args[0]).expanduser(), args.mode, theme["colors"], shade, paths.cache / "palette")
        tokens = resolve_tokens({**theme, "colors": colors}, config.vars)
        print(f"colors from {args.args[0]} ({args.mode}); nothing was applied\n")
        sections = ["colors", "syntax"]
    else:
        tokens = current_tokens(paths, config, warnings)
        print(f"theme {config.theme}, palette {config.palette}; last column is contrast against bg\n")
        sections = args.args or ["colors", "syntax", "ui"]
    c = tokens["colors"]
    views = {"colors": c, "syntax": roles.syntax(c), "ui": roles.ui(c), "base16": roles.base16(c)}
    unknown = [s for s in sections if s not in views]
    if unknown:
        raise CozyError(f"unknown section {unknown[0]!r}; choose from: {', '.join(views)}")
    print("\n\n".join(report.table(name, views[name], c["bg"], ansi) for name in sections))
    for warning in warnings:
        print(f"cozy: warning: {warning}", file=sys.stderr)
    return 0


def cmd_updates(paths: Paths, args: argparse.Namespace) -> int:
    from . import updates

    if not updates.available():
        raise CozyError("checkupdates not found; install pacman-contrib")
    count = updates.refresh(paths) if args.refresh or updates.stale(paths) else updates.cached(paths, updates.MAX_AGE)
    if count is None:
        raise CozyError("could not check for updates (offline?)")
    print(count)
    return 0


def cmd_avatar(paths: Paths, args: argparse.Namespace) -> int:
    from . import avatar
    from .hypr import notify

    try:
        if args.reset:
            avatar.reset()
            notify("Avatar reset to the default")
            return 0
        image = Path(args.image).expanduser() if args.image else avatar.pick()
        if image is None:
            return 1
        avatar.set_image(paths, image)
    except avatar.AvatarError as err:
        notify(f"Avatar not changed: {err}", error=True)
        raise CozyError(str(err)) from err
    notify(f"Avatar set from {image.name}")
    return 0


def cmd_sddm(paths: Paths, args: argparse.Namespace) -> int:
    from . import sddm, settings

    if args.what == "setup":
        changes = sddm.setup(paths, args.yes)
    elif args.what == "sync":
        changes = sddm.sync(paths)
        if not changes and not args.quiet and (problem := sddm.status()):
            raise CozyError(problem)
    elif args.what == "preview":
        sddm.preview(paths)
        return 0
    else:
        if args.value == "desktop":
            value = "desktop"
        else:
            chosen = Path(args.value).expanduser() if args.value else sddm.pick()
            if chosen is None:
                return 1
            value = str(chosen.resolve())
        sddm.wallpaper(paths, value)
        settings.set_value(paths, "components.login.options.wallpaper", value)
        return cmd_apply(paths, argparse.Namespace(dry_run=False))
    if not args.quiet:
        for change in changes or ["login screen is up to date"]:
            print(f"cozy: {change}")
    return 0


def cmd_spotify(paths: Paths, args: argparse.Namespace) -> int:
    from . import spotify

    if args.what == "refresh":
        spotify.refresh(paths)
        return 0
    changes = spotify.fix(paths) if args.what == "fix" else spotify.update(paths)
    for change in changes or ["Sleek is up to date"]:
        print(f"cozy: {change}")
    return 0


def cmd_mode(paths: Paths, args: argparse.Namespace) -> int:
    from . import modes

    if args.name == "list":
        current = modes.active(paths)
        for name, spec in sorted(modes.available(paths).items()):
            print(f"{'on ' if current.get(name) else 'off'}  {name}  {spec.get('label', '')}")
        return 0
    if args.name == "restore":
        modes.restore(paths)
        return 0
    on = modes.set_mode(paths, args.name, args.value)
    print(f"cozy: {args.name} {'on' if on else 'off'}")
    return 0


def cmd_set(paths: Paths, args: argparse.Namespace) -> int:
    from . import settings

    settings.set_value(paths, args.key, settings.parse_value(args.value))
    return cmd_apply(paths, argparse.Namespace(dry_run=False))


def cmd_module(paths: Paths, args: argparse.Namespace) -> int:
    from . import settings

    settings.set_module(paths, args.name, args.state == "enable")
    return cmd_apply(paths, argparse.Namespace(dry_run=False))


def cmd_menu(paths: Paths, args: argparse.Namespace) -> int:
    from . import menu

    return menu.run(paths, args.section)


def cmd_reset(paths: Paths, args: argparse.Namespace) -> int:
    from . import reset

    if args.file is None:
        for name, state in reset.status(paths):
            print(f"{state:<8} {name}")
        return 0
    backup = reset.reset(paths, args.file)
    print(f"cozy: restored {args.file}" + (f", previous version saved as {backup}" if backup else ""))
    if args.file == "cozyland.toml":
        return cmd_apply(paths, argparse.Namespace(dry_run=False))
    return 0


def cmd_startup(paths: Paths, args: argparse.Namespace) -> int:
    from . import modes, startup
    from .apply import finish_pending

    modes.restore(paths)
    finish_pending(paths)
    startup.welcome(paths)
    return 0


def cmd_doctor(paths: Paths, args: argparse.Namespace) -> int:
    from .doctor import run

    return run(paths)


def cmd_update(paths: Paths, args: argparse.Namespace) -> int:
    from .update import update

    return update(paths, resumed=args.resume)


def cmd_migrations(paths: Paths, args: argparse.Namespace) -> int:
    from . import migrate

    if args.what == "mark-done":
        print(f"cozy: marked {migrate.mark_all(paths)} migration(s) as done")
        return 0
    todo = set(migrate.pending(paths))
    for migration in migrate.available(paths):
        print(f"{'pending' if migration in todo else 'done':<8} {migration.stem}")
    return 0


def cmd_complete(paths: Paths, args: argparse.Namespace) -> int:
    from .complete import candidates

    for line in candidates(paths, args.what, args.words):
        print(line)
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="cozy", description="Manage the cozyland Hyprland desktop.")
    sub = root.add_subparsers(dest="command", required=True, metavar="<command>")
    p_apply = sub.add_parser("apply", help="render the config and reload the desktop")
    p_apply.add_argument("--dry-run", action="store_true", help="validate without changing anything")
    p_apply.set_defaults(func=cmd_apply)
    sub.add_parser("rollback", help="switch back to the previous build").set_defaults(func=cmd_rollback)
    p_action = sub.add_parser("action", help="run a named action, e.g. launcher.drun")
    p_action.add_argument("name")
    p_action.add_argument("args", nargs=argparse.REMAINDER, help="extra arguments appended to the command")
    p_action.set_defaults(func=cmd_action)
    p_keys = sub.add_parser("keybinds", help="show every keybind in the launcher")
    p_keys.add_argument("--print", action="store_true", help="print instead of opening the launcher")
    p_keys.set_defaults(func=cmd_keybinds)
    p_menu = sub.add_parser("menu", help="open the cozyland menu (or one section, e.g. wallpaper)")
    p_menu.add_argument("section", nargs="?")
    p_menu.set_defaults(func=cmd_menu)
    p_reset = sub.add_parser("reset", help="restore one of your config files to the default (keeps a backup)")
    p_reset.add_argument("file", nargs="?", help="e.g. hypr/binds.lua; omit to list files and whether you edited them")
    p_reset.set_defaults(func=cmd_reset)
    sub.add_parser("startup", help=argparse.SUPPRESS).set_defaults(func=cmd_startup)
    p_set = sub.add_parser("set", help="change a setting in cozyland.toml and apply, e.g. components.bar.style minimal")
    p_set.add_argument("key")
    p_set.add_argument("value")
    p_set.set_defaults(func=cmd_set)
    p_module = sub.add_parser("module", help="enable or disable a module and apply")
    p_module.add_argument("state", choices=["enable", "disable"])
    p_module.add_argument("name")
    p_module.set_defaults(func=cmd_module)
    p_mode = sub.add_parser("mode", help="toggle runtime modes such as gaming or nightlight")
    p_mode.add_argument("name", help="list | restore | <mode>")
    p_mode.add_argument("value", nargs="?", default="toggle", choices=["on", "off", "toggle"])
    p_mode.set_defaults(func=cmd_mode)
    p_theme = sub.add_parser("theme", help="list themes, check them against the theme standard, or import a base16 scheme")
    p_theme.add_argument("what", choices=["list", "check", "import"])
    p_theme.add_argument("name", nargs="?", help="theme name, or a base16/base24 scheme file for import")
    p_theme.add_argument("--as", dest="as_name", help="name for the imported theme")
    p_theme.add_argument("--force", action="store_true", help="replace an imported theme of the same name")
    p_theme.set_defaults(func=cmd_theme)
    p_color = sub.add_parser("color", help="show the current colors and roles, colors from an image, or a contrast ratio")
    p_color.add_argument("what", nargs="?", default="show", choices=["show", "image", "contrast"])
    p_color.add_argument("args", nargs="*", help="show: colors | syntax | ui | base16; image: <file>; contrast: <color> <color>")
    p_color.add_argument("--mode", choices=["wallpaper", "hybrid"], default="wallpaper", help="for image: all colors or only accents")
    p_color.set_defaults(func=cmd_color)
    p_av = sub.add_parser("avatar", help="set the login avatar shown by SDDM and the control center")
    p_av.add_argument("image", nargs="?", help="image file; without one a file dialog opens")
    p_av.add_argument("--reset", action="store_true", help="go back to the default avatar")
    p_av.set_defaults(func=cmd_avatar)
    p_sddm = sub.add_parser("sddm", help="set up the SDDM login screen, sync it, preview it or pick its wallpaper")
    p_sddm.add_argument("what", choices=["setup", "sync", "preview", "wallpaper"])
    p_sddm.add_argument("value", nargs="?", help="for wallpaper: desktop, or a picture, GIF or video")
    p_sddm.add_argument("--yes", action="store_true", help="for setup: switch from another login screen without asking")
    p_sddm.add_argument("--quiet", action="store_true", help=argparse.SUPPRESS)
    p_sddm.set_defaults(func=cmd_sddm)
    p_spot = sub.add_parser("spotify", help="theme Spotify through spicetify; fix it after a Spotify update")
    p_spot.add_argument("what", choices=["fix", "update", "refresh"],
                        help="fix: patch Spotify again; update: get the latest Sleek theme; refresh: only resend the colors")
    p_spot.set_defaults(func=cmd_spotify)
    p_upd = sub.add_parser("updates", help="print how many system packages can be updated (cached for 30 minutes)")
    p_upd.add_argument("--refresh", action="store_true", help="check now instead of using the cached count")
    p_upd.set_defaults(func=cmd_updates)
    p_wall = sub.add_parser("wallpaper", help="fetch, restore, cycle or set the wallpaper")
    p_wall.add_argument("what", help="fetch | restore | next | prev | <image path>")
    p_wall.set_defaults(func=cmd_wallpaper)
    sub.add_parser("doctor", help="check that everything cozyland needs is in place").set_defaults(func=cmd_doctor)
    p_update = sub.add_parser("update", help="pull the latest cozyland, run new migrations, check and apply")
    p_update.add_argument("--resume", action="store_true", help=argparse.SUPPRESS)
    p_update.set_defaults(func=cmd_update)
    p_migr = sub.add_parser("migrations", help="list migrations and whether they ran (mark-done: for fresh installs)")
    p_migr.add_argument("what", nargs="?", default="list", choices=["list", "mark-done"])
    p_migr.set_defaults(func=cmd_migrations)
    p_complete = sub.add_parser("complete", help=argparse.SUPPRESS)
    p_complete.add_argument("what")
    p_complete.add_argument("words", nargs="*")
    p_complete.set_defaults(func=cmd_complete)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.func(default_paths(), args)
    except CozyError as err:
        print(f"cozy: {err}", file=sys.stderr)
        hypr.notify(str(err).splitlines()[0], error=True)
        return 1
