import functools
import math
import struct
import subprocess
from pathlib import Path

# Ascent and descent in em when the font cannot be read; the common Nerd Font cut.
FALLBACK = (1.02, 0.30)


@functools.cache
def vertical_metrics(family: str) -> tuple[float, float]:
    try:
        path = subprocess.run(["fc-match", "-f", "%{file}", family], capture_output=True, text=True,
                              timeout=5).stdout.strip()
        data = Path(path).read_bytes()
        count = struct.unpack(">H", data[4:6])[0]
        tables = {data[12 + i * 16:16 + i * 16]: struct.unpack(">I", data[20 + i * 16:24 + i * 16])[0]
                  for i in range(count)}
        upem = struct.unpack(">H", data[tables[b"head"] + 18:tables[b"head"] + 20])[0]
        os2 = tables[b"OS/2"]
        if struct.unpack(">H", data[os2 + 62:os2 + 64])[0] & 0x80:
            ascent, descent = struct.unpack(">hh", data[os2 + 68:os2 + 72])
        else:
            ascent, descent = struct.unpack(">hh", data[tables[b"hhea"] + 4:tables[b"hhea"] + 8])
        return ascent / upem, -descent / upem
    except (OSError, subprocess.SubprocessError, KeyError, struct.error, ZeroDivisionError):
        return FALLBACK


def line_height(family: str, points: float) -> int:
    ascent, descent = vertical_metrics(family)
    px = points * 4 / 3
    return math.ceil(px * ascent) + math.ceil(px * descent)


def centered_height(target: float, family: str, points: float) -> int:
    # GTK gives the odd leftover pixel to the bottom, so a height with odd slack lifts the text by half a pixel.
    height = round(target)
    if (height - line_height(family, points)) % 2:
        height += 1
    return height
