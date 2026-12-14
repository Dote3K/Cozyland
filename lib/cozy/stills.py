import hashlib
import shutil
import subprocess
from pathlib import Path

from . import CozyError

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_SUFFIXES = {".mp4", ".webm", ".mkv", ".mov"}
WALLPAPER_SUFFIXES = IMAGE_SUFFIXES | {".gif"} | VIDEO_SUFFIXES


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_SUFFIXES


def is_animated(path: Path) -> bool:
    return path.suffix.lower() == ".gif" or is_video(path)


def still(path: Path, cache: Path) -> Path:
    # hyprlock, the palette and previews need one frame of a moving wallpaper; it is cut once per file.
    if not is_animated(path):
        return path
    stat = path.stat()
    key = hashlib.sha256(f"{path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}".encode()).hexdigest()[:20]
    target = cache / "stills" / f"{key}.png"
    if target.exists():
        return target
    if not shutil.which("ffmpeg"):
        raise CozyError("ffmpeg is needed to show animated wallpapers; install: sudo pacman -S ffmpeg")
    target.parent.mkdir(parents=True, exist_ok=True)
    # A second in, a video is past any fade from black; a GIF's first frame is its poster.
    seek = ["-ss", "1"] if is_video(path) else []
    for attempt in (seek, []):
        done = subprocess.run(["ffmpeg", "-v", "error", "-y", *attempt, "-i", str(path), "-frames:v", "1", str(target)],
                              capture_output=True)
        if done.returncode == 0 and target.exists():
            return target
    raise CozyError(f"could not read a frame from {path}")
