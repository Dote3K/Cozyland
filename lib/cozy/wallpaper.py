import hashlib
import json
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from . import CozyError, pacman, state, stills
from .config import load_user_config
from .paths import Paths

PAPERS = "https://api.github.com/repos/Dote3K/cozypapers/contents"


def pictures_dir() -> Path:
    if shutil.which("xdg-user-dir"):
        found = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True).stdout.strip()
        if found and Path(found) != Path.home():
            return Path(found)
    return Path.home() / "Pictures"


def theme_dir(theme: str) -> Path:
    return pictures_dir() / "Wallpapers" / theme


def _blob_sha(path: Path) -> str:
    h = hashlib.sha1(f"blob {path.stat().st_size}\0".encode())
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def online(theme_name: str) -> list[dict[str, Any]]:
    import urllib.error
    import urllib.request
    from urllib.parse import quote

    try:
        with urllib.request.urlopen(f"{PAPERS}/{quote(theme_name)}", timeout=30) as response:
            listing = json.load(response)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return []
        raise CozyError(f"cannot list the wallpapers of {theme_name}: {err}") from err
    except (OSError, ValueError) as err:
        raise CozyError(f"cannot list the wallpapers of {theme_name}: {err}") from err
    return [item for item in listing
            if item.get("type") == "file" and Path(item["name"]).suffix.lower() in stills.WALLPAPER_SUFFIXES]


def _download(item: dict[str, Any], target: Path) -> None:
    import urllib.request

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".download-", delete=False) as tmp:
        try:
            with urllib.request.urlopen(item["download_url"], timeout=60) as response:
                shutil.copyfileobj(response, tmp)
            tmp.close()
            if _blob_sha(Path(tmp.name)) != item["sha"]:
                raise CozyError(f"{item['name']}: checksum mismatch, refusing to keep it")
            Path(tmp.name).chmod(0o644)
            Path(tmp.name).replace(target)
        except OSError as err:
            raise CozyError(f"{item['name']}: download failed: {err}") from err
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def is_default(name: str) -> bool:
    return name.startswith("default")


def fetch(theme_name: str, only_default: bool = False) -> list[Path]:
    fetched = []
    for item in online(theme_name):
        target = theme_dir(theme_name) / item["name"]
        if (only_default and not is_default(item["name"])) or target.exists():
            continue
        _download(item, target)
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
        raise CozyError(f"video wallpapers need mpvpaper; install: {pacman.install_command(paths, 'mpvpaper')}")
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


def _first(theme_name: str) -> Path | None:
    available = images(theme_name)
    return next((p for p in available if is_default(p.name)), available[0] if available else None)


def prepare(paths: Paths) -> None:
    # Before the first login nothing has set a wallpaper, yet the login screen already shows one.
    image = _first(current_theme(paths)[0])
    if image and not (paths.state / "wallpaper").exists():
        _link_current(paths, image)


def restore(paths: Paths) -> Path:
    name, _ = current_theme(paths)
    saved = state.load(paths).get("wallpaper", {}).get(name)
    if saved and Path(saved).exists():
        image = Path(saved)
    else:
        if not any(is_default(p.name) for p in images(name)) and (paths.dots / "themes" / name).is_dir():
            fetch(name, only_default=True)
        image = _first(name)
        if image is None:
            raise CozyError(f"theme {name} has no wallpapers; put images in {theme_dir(name)}")
    show(paths, name, image)
    return image


def step(paths: Paths, offset: int) -> Path:
    name, _ = current_theme(paths)
    available = images(name)
    if len(available) < 2 and (paths.dots / "themes" / name).is_dir():
        fetch(name)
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
