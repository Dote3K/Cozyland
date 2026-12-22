import configparser
import getpass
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

# Fetched to the user's machine and never shipped: the theme has no license.
HAZY = "Astromations/Hazy"
# What cozy's tokens and script hook into; a version without them would lose the theme's colors.
HAZY_FILES = {"app.css": ("--backdrop:", "--button-border:", "var(--image_url)"), "hazy.js": ("--image_url",)}
WHITE = re.compile(r"rgba?\(\s*255[\s,]+255[\s,]+255\s*[,/]\s*([\d.]+%?)\s*\)")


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


def _update_hazy(paths: Paths) -> str | None:
    folder = paths.state / "hazy"
    mark = folder / "commit"
    have = all((folder / name).is_file() for name in HAZY_FILES)
    current = mark.read_text().strip() if have and mark.is_file() else ""
    try:
        latest = _get(f"https://api.github.com/repos/{HAZY}/commits/HEAD", "application/vnd.github.sha").strip()
        if latest == current:
            return None
        texts = {name: _get(f"https://raw.githubusercontent.com/{HAZY}/{latest}/{name}") for name in HAZY_FILES}
    except (OSError, ValueError) as err:
        problem = f"cannot download the Hazy theme: {err}"
    else:
        lost = [hook for name, hooks in HAZY_FILES.items() for hook in hooks if hook not in texts[name]]
        problem = f"Hazy {latest[:7]} no longer has {', '.join(lost)}, which cozy's colors need" if lost else ""
    if problem:
        if not have:
            raise CozyError(problem)
        print(f"cozy: warning: {problem}; keeping the current version", file=sys.stderr)
        return None
    folder.mkdir(parents=True, exist_ok=True)
    mark.unlink(missing_ok=True)
    for name, text in texts.items():
        (folder / name).write_text(text)
    mark.write_text(latest + "\n")
    if not current:
        return f"downloaded Hazy {latest[:7]}"
    return f"updated Hazy: https://github.com/{HAZY}/compare/{current[:7]}...{latest[:7]}"


def compose(paths: Paths) -> None:
    hazy = paths.state / "hazy"
    if not all((hazy / name).is_file() for name in HAZY_FILES):
        raise CozyError(f"the Hazy theme is not downloaded yet; {FIX}")
    css, script = (hazy / "app.css").read_text(), (hazy / "hazy.js").read_text()
    ours, theme = paths.build / "spotify", paths.state / "spotify"
    theme.mkdir(parents=True, exist_ok=True)
    texts = {
        "color.ini": (ours / "color.ini").read_text(),
        "user.css": WHITE.sub(r"rgba(var(--spice-rgb-text), \1)", css) + "\n" + (ours / "user.css").read_text(),
        "theme.js": script + "\n" + (ours / "theme.js").read_text(),
    }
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
    change = _update_hazy(paths)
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
        raise CozyError("spicetify cannot find Spotify; install it, start it once, then run this again")
    if not Path(_setting(paths, "prefs_path")).is_file():
        raise CozyError("Spotify has no settings yet; start it once, then run this again")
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
    if change := _update_hazy(paths):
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
