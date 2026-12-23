#!/usr/bin/env python3
# Feeds the lock screen the current track for as long as hyprlock runs. It never starts or stops the lock itself,
# so a failure here costs the music, not the lock.
import hashlib
import os
import select
import signal
import struct
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zlib
from html import escape
from pathlib import Path

FORMAT = "{{status}}\x1f{{title}}\x1f{{artist}}\x1f{{mpris:artUrl}}"
WIDTH = 34
SIZE = 512
LIMIT = 8 * 1024 * 1024


def shorten(text: str, width: int = WIDTH) -> str:
    # hyprlock neither cuts long text nor treats it as plain: labels are Pango markup.
    text = " ".join(text.split())
    return escape(text if len(text) <= width else text[: width - 1].rstrip() + "…", quote=False)


def parse(line: str) -> dict[str, str]:
    status, title, artist, art = (line.rstrip("\n").split("\x1f") + [""] * 4)[:4]
    if status not in ("Playing", "Paused") or not (title or artist):
        return {}
    return {"status": status, "title": shorten(title or artist), "artist": shorten(artist if title else ""), "art": art}


def handles(status: str, number: int) -> bool:
    caught = next((line.split()[1] for line in status.splitlines() if line.startswith("SigCgt:")), "0")
    return bool(int(caught, 16) >> (number - 1) & 1)


def find_lock(patience: float = 10) -> int | None:
    end = time.monotonic() + patience
    while time.monotonic() < end:
        found = subprocess.run(["pgrep", "-n", "-x", "-u", str(os.getuid()), "hyprlock"], capture_output=True, text=True).stdout
        try:
            # Before hyprlock installs its handler, the signal that refreshes labels would kill it.
            if found and handles(Path(f"/proc/{int(found)}/status").read_text(), signal.SIGUSR2):
                return int(found)
        except OSError:
            pass
        time.sleep(0.1)
    return None


def blank(path: Path) -> None:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(5))) + chunk(b"IEND", b""))


def cover(url: str, folder: Path) -> Path | None:
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib

    # A new name for each cover, as hyprlock keeps showing a path it has already loaded.
    target = folder / f"cover-{hashlib.sha1(url.encode()).hexdigest()[:12]}.png"
    if target.exists():
        return target
    try:
        if url.startswith("file://"):
            data = Path(urllib.parse.unquote(urllib.parse.urlparse(url).path)).read_bytes()
        elif url.startswith("https://"):
            with urllib.request.urlopen(url, timeout=5) as response:
                data = response.read(LIMIT)
        else:
            return None
        loader = GdkPixbuf.PixbufLoader()
        loader.write(data)
        loader.close()
        picture = loader.get_pixbuf()
        side = min(picture.get_width(), picture.get_height())
        square = picture.new_subpixbuf((picture.get_width() - side) // 2, (picture.get_height() - side) // 2, side, side)
        for old in folder.glob("cover-*.png"):
            old.unlink()
        square.scale_simple(SIZE, SIZE, GdkPixbuf.InterpType.BILINEAR).savev(str(target), "png", [], [])
    except (OSError, ValueError, GLib.Error):
        return None
    return target


def write(folder: Path, track: dict[str, str], icons: dict[str, str], art: Path | None) -> None:
    playing = track.get("status") == "Playing"
    values = {
        "title": track.get("title", ""), "artist": track.get("artist", ""),
        "prev": icons["prev"] if track else "", "next": icons["next"] if track else "",
        "play": icons["pause" if playing else "play"] if track else "", "art": str(art or folder / "blank.png"),
    }
    for name, value in values.items():
        (folder / name).write_text(value)


def main() -> None:
    folder = Path(sys.argv[1])
    icons = dict(zip(("prev", "play", "pause", "next"), sys.argv[2:6]))
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    blank(folder / "blank.png")
    lock = find_lock()
    if not lock:
        return
    ended = os.pidfd_open(lock)
    player = subprocess.Popen(["playerctl", "--follow", "metadata", "--format", FORMAT], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL)
    try:
        while True:
            ready, _, _ = select.select([ended, player.stdout], [], [])
            if ended in ready:
                return
            data = os.read(player.stdout.fileno(), 65536)
            if not data:
                return
            # Several lines can arrive for one track change; only the last one counts.
            track = parse(data.decode(errors="replace").splitlines()[-1])
            write(folder, track, icons, None)
            signal.pidfd_send_signal(ended, signal.SIGUSR2)
            if track.get("art") and (art := cover(track["art"], folder)):
                write(folder, track, icons, art)
                signal.pidfd_send_signal(ended, signal.SIGUSR2)
    except ProcessLookupError:
        pass
    finally:
        player.terminate()
        for path in folder.iterdir():
            if path.name != "blank.png":
                path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
