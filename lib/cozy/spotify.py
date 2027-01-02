import configparser
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import CozyError, inject
from .paths import Paths

THEME = "cozyland"
SETTINGS = {"current_theme": THEME, "color_scheme": THEME, "inject_css": "1", "replace_colors": "1", "inject_theme_js": "1"}
FIX = "run: cozy spotify fix"
# Set while `fix` works, so the refresh that every apply runs does not complain about the half-done state.
BUSY = "COZY_SPOTIFY_FIX"

# Fetched rather than shipped, so its fixes for new Spotify versions arrive without waiting for a cozyland release.
REPO, FOLDER = "spicetify/spicetify-themes", "Sleek"
# The colors cozy's color.ini fills in; a version without them would lose the theme's colors.
HOOKS = ("--spice-nav-active", "--spice-main-secondary", "--spice-playback-bar")
CORNER = re.compile(r"(border-radius:\s*)8px")
# Sleek turns the first line of a page header into a small badge; on artist pages that line is the artist's name.
BADGE = ".main-entityHeader-headerText > span:first-child"


def _config_file(paths: Paths) -> Path:
    return Path(os.environ.get("SPICETIFY_CONFIG") or paths.config.parent / "spicetify") / "config-xpui.ini"


def _setting(paths: Paths, key: str) -> str:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.read(_config_file(paths))
    return parser.get("Setting", key, fallback="").strip()


def _apps(paths: Paths) -> Path | None:
    root = _setting(paths, "spotify_path")
    return Path(root) / "Apps" if root and (Path(root) / "Apps").is_dir() else None


def _spicetify(*args: str) -> tuple[bool, str]:
    result = subprocess.run(["spicetify", "-n", *args], capture_output=True, text=True)
    text = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout + result.stderr).replace("\r", "\n")
    notes = [line.strip() for line in text.splitlines() if re.match(r"\s*(error|fatal|warning|info)\b", line)]
    return result.returncode == 0, "\n".join(f"  {line}" for line in notes[-6:])


def _get(url: str, accept: str = "*/*") -> str:
    import urllib.request

    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "cozyland"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode()


def _update_sleek(paths: Paths) -> str | None:
    folder = paths.state / "sleek"
    css, mark = folder / "user.css", folder / "commit"
    current = mark.read_text().strip() if css.is_file() and mark.is_file() else ""
    try:
        latest = json.loads(_get(f"https://api.github.com/repos/{REPO}/commits?path={FOLDER}&per_page=1"))[0]["sha"]
        if latest == current:
            return None
        text = _get(f"https://raw.githubusercontent.com/{REPO}/{latest}/{FOLDER}/user.css")
    except (OSError, ValueError, LookupError, TypeError) as err:
        problem = f"cannot download the Sleek theme: {err}"
    else:
        lost = [hook for hook in HOOKS if hook not in text]
        problem = f"Sleek {latest[:7]} no longer has {', '.join(lost)}, which cozy's colors need" if lost else ""
    if problem:
        if not css.is_file():
            raise CozyError(problem)
        print(f"cozy: warning: {problem}; keeping the current version", file=sys.stderr)
        return None
    folder.mkdir(parents=True, exist_ok=True)
    mark.unlink(missing_ok=True)
    css.write_text(text)
    mark.write_text(latest + "\n")
    if not current:
        return f"downloaded Sleek {latest[:7]}"
    return f"updated Sleek: https://github.com/{REPO}/compare/{current[:7]}...{latest[:7]}"


def compose(paths: Paths) -> None:
    sleek = paths.state / "sleek" / "user.css"
    if not sleek.is_file():
        raise CozyError(f"the Sleek theme is not downloaded yet; {FIX}")
    ours, theme = paths.build / "spotify", paths.state / "spotify"
    theme.mkdir(parents=True, exist_ok=True)
    texts = {name: (ours / name).read_text() for name in ("color.ini", "user.css", "theme.js")}
    css = CORNER.sub(r"\1var(--cozy-rounding)", sleek.read_text())
    css = css.replace(BADGE, f"{BADGE}:not(.main-entityHeader-title)")
    texts["user.css"] = css + "\n" + texts["user.css"]
    for name, text in texts.items():
        if not (theme / name).exists() or (theme / name).read_text() != text:
            (theme / name).write_text(text)


def status(paths: Paths) -> str | None:
    apps = _apps(paths)
    if apps is None or _setting(paths, "current_theme") != THEME:
        return f"Spotify does not use the cozy theme yet; {FIX}"
    # A Spotify update puts its packed originals back next to, or instead of, the patched folders.
    if (apps / "xpui.spa").exists() or not (apps / "xpui" / "colors.css").exists():
        return f"Spotify was updated and lost the cozy theme; {FIX}"
    return None


def refresh(paths: Paths) -> None:
    if os.environ.get(BUSY):
        return
    if problem := status(paths):
        raise CozyError(problem)
    compose(paths)
    done, notes = _spicetify("refresh")
    if not done:
        raise CozyError(f"spicetify could not update Spotify's theme; {FIX}\n{notes}")


def update(paths: Paths) -> list[str]:
    if problem := status(paths):
        raise CozyError(problem)
    change = _update_sleek(paths)
    if change is None:
        return []
    compose(paths)
    done, notes = _spicetify("apply")
    if not done:
        raise CozyError(f"spicetify could not update Spotify's theme; {FIX}\n{notes}")
    return [change, "reopen Spotify to finish"]


def _take_ownership(root: Path) -> bool:
    apps = root / "Apps"
    folders = [root, apps, *(p for p in apps.iterdir() if p.is_dir())]
    if all(os.access(folder, os.W_OK) for folder in folders):
        return False
    if not sys.stdin.isatty():
        raise CozyError("patching Spotify needs sudo once; run in a terminal: cozy spotify fix")
    user = getpass.getuser()
    steps = [["chown", user, str(root)], ["chown", "-R", user, str(apps)]]
    print("cozy: spicetify has to write into Spotify's folder; cozy runs this with sudo (enter your password):")
    for step in steps:
        print(f"    {' '.join(step)}")
    if any(subprocess.run(["sudo", *step]).returncode != 0 for step in steps):
        raise CozyError("sudo failed; Spotify was not changed")
    return True


def _configure(paths: Paths) -> None:
    file = _config_file(paths)
    if all(_setting(paths, key) == value for key, value in SETTINGS.items()):
        return
    backup = file.with_name(f"{file.name}.bak.{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.copy2(file, backup)
    inject.record(paths.state / "touched.toml", file, backup)
    done, notes = _spicetify("config", *(part for pair in SETTINGS.items() for part in pair))
    if not done:
        raise CozyError(f"spicetify refused the cozy settings\n{notes}")


def _restart() -> bool:
    if subprocess.run(["pgrep", "-x", "spotify"], capture_output=True).returncode != 0:
        return False
    subprocess.run(["pkill", "-x", "spotify"])
    for _ in range(50):
        if subprocess.run(["pgrep", "-x", "spotify"], capture_output=True).returncode != 0:
            break
        time.sleep(0.1)
    subprocess.Popen(["uwsm-app", "--", "spotify"], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def fix(paths: Paths) -> list[str]:
    from . import settings
    from .apply import apply

    if not shutil.which("spicetify"):
        raise CozyError("spicetify is not installed; it is only in the AUR, as spicetify-cli")
    if not _config_file(paths).exists():
        _spicetify("config")
    apps = _apps(paths)
    if apps is None:
        raise CozyError("spicetify cannot find Spotify; install it, then run this again")
    prefs = Path(_setting(paths, "prefs_path") or paths.config.parent / "spotify" / "prefs")
    if not prefs.is_file():
        # spicetify only needs the file to be there, and Spotify fills it in on its first start.
        prefs.parent.mkdir(parents=True, exist_ok=True)
        prefs.touch()
    changes = []
    if _take_ownership(apps.parent):
        changes.append(f"you now own {apps.parent}")
    os.environ[BUSY] = "1"
    if not (paths.build / "spotify").is_dir():
        settings.set_module(paths, "spotify", True)
        for warning in apply(paths).warnings:
            print(f"cozy: warning: {warning}", file=sys.stderr)
        if not (paths.build / "spotify").is_dir():
            raise CozyError("the spotify module could not be turned on; see the warning above")
        changes.append("turned on the spotify module")
    if change := _update_sleek(paths):
        changes.append(change)
    compose(paths)
    _configure(paths)
    updated = (apps / "xpui.spa").exists()
    done, notes = (False, "") if updated else _spicetify("apply")
    if not done:
        print("cozy: patching Spotify, this takes a few seconds")
        done, notes = _spicetify("backup", "apply")
    if not done:
        raise CozyError(f"spicetify could not patch Spotify; it may need an update for this Spotify version\n{notes}")
    changes.append("patched Spotify with the cozy theme" if updated else "Spotify uses the cozy theme")
    if _restart():
        changes.append("restarted Spotify")
    return changes
