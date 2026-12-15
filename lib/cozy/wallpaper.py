import hashlib
import json
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from . import CozyError, state, stills
from .config import load_user_config
from .paths import Paths



def pictures_dir() -> Path:
    if shutil.which("xdg-user-dir"):
        found = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True).stdout.strip()
        if found and Path(found) != Path.home():
            return Path(found)
    return Path.home() / "Pictures"


def theme_dir(theme: str) -> Path:
    return pictures_dir() / "Wallpapers" / theme


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(entry: dict[str, Any], target: Path) -> None:
    import urllib.request

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".download-", delete=False) as tmp:
        try:
            with urllib.request.urlopen(entry["url"], timeout=60) as response:
                shutil.copyfileobj(response, tmp)
            tmp.close()
            if _sha256(Path(tmp.name)) != entry["sha256"]:
                raise CozyError(f"{entry['name']}: checksum mismatch, refusing to keep it")
            Path(tmp.name).chmod(0o644)
            Path(tmp.name).replace(target)
        except OSError as err:
            raise CozyError(f"{entry['name']}: download failed: {err}") from err
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def fetch(theme_name: str, theme: dict[str, Any], only: str | None = None) -> list[Path]:
    fetched = []
    for entry in theme.get("wallpapers", []):
        if only and entry["name"] != only:
            continue
        target = theme_dir(theme_name) / entry["name"]
        if target.exists():
            continue
        _download(entry, target)
        fetched.append(target)
    return fetched


def images(theme_name: str) -> list[Path]:
    folder = theme_dir(theme_name)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in stills.WALLPAPER_SUFFIXES)


def _actions(paths: Paths) -> dict[str, str]:
    actions_file = paths.build / "actions.json"
    return json.loads(actions_file.read_text()) if actions_file.exists() else {}


def _command(paths: Paths, image: Path) -> str:
    actions = _actions(paths)
    if "wallpaper.set" not in actions:
        raise CozyError("no wallpaper component is active")
    if not stills.is_video(image):
        return actions["wallpaper.set"].replace("{path}", shlex.quote(str(image)))
    if "wallpaper.video" not in actions:
        raise CozyError("the wallpaper component cannot play videos")
    if not shutil.which("mpvpaper"):
        raise CozyError("video wallpapers need mpvpaper; install: sudo pacman -S mpvpaper")
    # The still fades in with the usual transition, so the screen is never empty while mpv starts.
    still = actions["wallpaper.set"].replace("{path}", shlex.quote(str(stills.still(image, paths.cache))))
    return f"{still}; {actions['wallpaper.video'].replace('{path}', shlex.quote(str(image)))}"


def _link(paths: Paths, name: str, target: Path) -> None:
    link = paths.state / name
    staging = paths.state / f".{name}.next"
    staging.unlink(missing_ok=True)
    staging.symlink_to(target)
    staging.replace(link)


def _link_current(paths: Paths, image: Path) -> None:
    # Stable paths for apps that cannot follow the wallpaper themselves: hyprlock wants a still picture,
    # the login screen can play the original.
    _link(paths, "wallpaper", stills.still(image, paths.cache))
    _link(paths, "wallpaper-source", image)


def _follow(paths: Paths) -> None:
    # Detached so the picker closes right away; the desktop recolors (and the login screen follows) a moment later.
    if load_user_config(paths.user_config).palette != "theme":
        command = [str(paths.dots / "bin" / "cozy"), "apply"]
    elif "login.sync" in (actions := _actions(paths)):
        command = ["sh", "-c", actions["login.sync"]]
    else:
        return
    subprocess.Popen(command, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def show(paths: Paths, theme_name: str, image: Path, attempts: int = 20) -> None:
    command = _command(paths, image)
    # Right after login the daemon may still be starting.
    for _ in range(attempts):
        if subprocess.run(command, shell=True, capture_output=True).returncode == 0:
            state.update(paths, "wallpaper", theme_name, str(image))
            _link_current(paths, image)
            _follow(paths)
            return
        time.sleep(0.25)
    raise CozyError(f"could not set wallpaper {image}")


def current_theme(paths: Paths) -> tuple[str, dict[str, Any]]:
    from .apply import load_theme

    name = load_user_config(paths.user_config).theme
    return name, load_theme(paths, name)


def restore(paths: Paths) -> Path:
    name, theme = current_theme(paths)
    saved = state.load(paths).get("wallpaper", {}).get(name)
    if saved and Path(saved).exists():
        image = Path(saved)
    else:
        default = theme.get("wallpaper", {}).get("default")
        available = images(name)
        if default and not (theme_dir(name) / default).exists():
            fetch(name, theme, only=default)
            available = images(name)
        if default and (theme_dir(name) / default).exists():
            image = theme_dir(name) / default
        elif available:
            image = available[0]
        else:
            raise CozyError(f"theme {name} has no wallpapers; put images in {theme_dir(name)}")
    show(paths, name, image)
    return image


def step(paths: Paths, offset: int) -> Path:
    name, theme = current_theme(paths)
    available = images(name)
    if len(available) < 2 and theme.get("wallpapers"):
        fetch(name, theme)
        available = images(name)
    if not available:
        raise CozyError(f"no wallpapers in {theme_dir(name)}")
    saved = state.load(paths).get("wallpaper", {}).get(name)
    index = available.index(Path(saved)) if saved and Path(saved) in available else -1
    image = available[(index + offset) % len(available)]
    show(paths, name, image)
    return image


def set_path(paths: Paths, image: Path) -> Path:
    if not image.is_file():
        raise CozyError(f"{image} is not a file")
    name, _ = current_theme(paths)
    show(paths, name, image.resolve())
    return image
