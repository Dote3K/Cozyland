import subprocess
from pathlib import Path

from .. import CozyError
from .model import hls

SAMPLE = 64


def pixels(image: Path) -> list[tuple[int, int, int]]:
    try:
        raw = subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-i", str(image), "-frames:v", "1",
             "-vf", f"scale={SAMPLE}:{SAMPLE}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as err:
        raise CozyError(f"cannot read colors from {image}: {err}") from err
    return [tuple(raw[i:i + 3]) for i in range(0, len(raw) - 2, 3)]


def _pick(bins: list[float], count: int, fallback: int) -> list[int]:
    picked = []
    for i in sorted(range(len(bins)), key=lambda i: bins[i], reverse=True):
        if bins[i] <= 0 or len(picked) == count:
            break
        if all(min(abs(i - j), 36 - abs(i - j)) >= 4 for j in picked):
            picked.append(i)
    while len(picked) < count:
        picked.append(((picked[-1] if picked else fallback) + 6) % 36)
    return picked


def hues(pixels: list[tuple[int, int, int]]) -> tuple[float, list[float], float, float]:
    # Two histograms: the overall cast tints the backgrounds, while accents come from the vivid pixels
    # only, so a few neon signs win over a large dark-blue sky.
    tint, vivid = [0.0] * 36, [0.0] * 36
    total_l = 0.0
    for r, g, b in pixels:
        h, l, s = hls(f"#{r:02x}{g:02x}{b:02x}")
        total_l += l
        chroma = s * (1 - abs(2 * l - 1))
        index = int(h * 36) % 36
        tint[index] += chroma
        if 0.3 <= l <= 0.85 and s >= 0.35:
            vivid[index] += chroma * chroma
    base = _pick(tint, 1, 22)[0]
    accents = _pick(vivid, 3, base) if any(vivid) else _pick(tint, 3, base)
    strength = min(1.0, sum(vivid) / max(1, len(pixels)) * 8)
    return (base + 0.5) / 36, [(i + 0.5) / 36 for i in accents], strength, total_l / max(1, len(pixels))
