# The login avatar lives in AccountsService, which is where SDDM reads it; a user may change their own
# without root. AccountsService rejects files over 1 MB, so the image is cropped and scaled first.
import getpass
import shutil
import subprocess
import sys
from pathlib import Path

from .paths import Paths

ACCOUNTS = "org.freedesktop.Accounts"
SIZE = 512
PICKER = Path(__file__).parent / "tools" / "pick_image.py"


class AvatarError(Exception):
    pass


def _busctl(*args: str) -> str:
    result = subprocess.run(["busctl", "--system", "call", ACCOUNTS, *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise AvatarError(result.stderr.strip() or "AccountsService did not answer")
    return result.stdout


def _user_path() -> str:
    out = _busctl("/org/freedesktop/Accounts", ACCOUNTS, "FindUserByName", "s", getpass.getuser())
    return out.split('"')[1]


def _set_icon(path: str) -> None:
    _busctl(_user_path(), f"{ACCOUNTS}.User", "SetIconFile", "s", path)


def square(image: Path, target: Path) -> Path:
    if not shutil.which("ffmpeg"):
        raise AvatarError("ffmpeg not found; install it with: sudo pacman -S --needed ffmpeg")
    target.parent.mkdir(parents=True, exist_ok=True)
    crop = f"crop='min(iw,ih)':'min(iw,ih)',scale={SIZE}:{SIZE}"
    result = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(image), "-vf", crop, "-frames:v", "1",
                             str(target)], capture_output=True, text=True)
    if result.returncode != 0 or not target.exists():
        raise AvatarError(f"could not read {image.name} as an image")
    return target


def set_image(paths: Paths, image: Path) -> None:
    _set_icon(str(square(image, paths.cache / "avatar.png")))


def reset() -> None:
    # An empty name tells AccountsService to drop the icon, so SDDM falls back to its default face.
    _set_icon("")


def pick() -> Path | None:
    start = Path.home() / "Pictures"
    result = subprocess.run([sys.executable, str(PICKER), "Choose an avatar", str(start if start.is_dir() else Path.home())],
                            capture_output=True, text=True)
    chosen = result.stdout.strip()
    return Path(chosen) if result.returncode == 0 and chosen else None
