# Cheap reads from /proc, /sys and small files. Nothing here spawns a process, so the panel can call these
# right before it shows without a visible delay.
import os
import pwd
import re
import shutil
import tomllib
from pathlib import Path

BACKLIGHT = Path("/sys/class/backlight")
POWER_SUPPLY = Path("/sys/class/power_supply")
SDDM_FACES = Path("/usr/share/sddm/faces")


def user() -> tuple[str, str]:
    name = os.environ.get("USER") or pwd.getpwuid(os.getuid()).pw_name
    try:
        full = pwd.getpwnam(name).pw_gecos.split(",")[0]
    except KeyError:
        full = ""
    return name, full or name


def avatar(icon_file: str = "", name: str = "", faces: Path = SDDM_FACES, home: Path | None = None) -> str | None:
    # The order SDDM itself uses: the AccountsService icon, ~/.face.icon, then the theme's faces.
    name = name or user()[0]
    home = home or Path.home()
    for path in (Path(icon_file) if icon_file else None, home / ".face.icon", faces / f"{name}.face.icon",
                 faces / ".face.icon"):
        if path and path.is_file() and os.access(path, os.R_OK):
            return str(path)
    return None


def uptime(text: str | None = None) -> str:
    seconds = int(float((text or Path("/proc/uptime").read_text()).split()[0]))
    days, rest = divmod(seconds, 86400)
    hours, minutes = divmod(rest // 60, 60)
    if days:
        return f"up {days}d {hours}h"
    return f"up {hours}h {minutes}m" if hours else f"up {minutes}m"


def cpu_times(text: str | None = None) -> tuple[int, int]:
    fields = [int(v) for v in (text or Path("/proc/stat").read_text()).splitlines()[0].split()[1:]]
    idle = fields[3] + (fields[4] if len(fields) > 4 else 0)
    return idle, sum(fields)


def cpu_percent(before: tuple[int, int], after: tuple[int, int]) -> int:
    idle, total = after[0] - before[0], after[1] - before[1]
    return round(100 * (1 - idle / total)) if total > 0 else 0


def memory_percent(text: str | None = None) -> int:
    info = {}
    for line in (text or Path("/proc/meminfo").read_text()).splitlines():
        key, _, value = line.partition(":")
        info[key] = int(value.split()[0])
    return round(100 * (1 - info["MemAvailable"] / info["MemTotal"]))


def disk_percent(path: str = "/") -> int:
    usage = shutil.disk_usage(path)
    return round(100 * usage.used / usage.total)


def battery(root: Path = POWER_SUPPLY) -> tuple[int, str] | None:
    for supply in sorted(root.glob("BAT*")):
        try:
            return int((supply / "capacity").read_text()), (supply / "status").read_text().strip()
        except (OSError, ValueError):
            continue
    return None


def backlight(root: Path = BACKLIGHT) -> Path | None:
    devices = sorted(root.iterdir()) if root.is_dir() else []
    return devices[0] if devices else None


def brightness(device: Path) -> int | None:
    try:
        return round(100 * int((device / "brightness").read_text()) / int((device / "max_brightness").read_text()))
    except (OSError, ValueError, ZeroDivisionError):
        return None


def brightness_raw(device: Path, percent: int) -> int:
    # Never fully black: a screen at 0% looks broken and cannot show the slider to undo it.
    top = int((device / "max_brightness").read_text())
    return max(1, round(top * max(1, min(100, percent)) / 100))


def modes(state_file: Path) -> dict[str, bool]:
    try:
        return {k: bool(v) for k, v in tomllib.loads(state_file.read_text()).get("modes", {}).items()}
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def parse_wpctl(text: str) -> tuple[int, bool] | None:
    match = re.search(r"Volume:\s*([\d.]+)", text)
    if not match:
        return None
    return round(float(match.group(1)) * 100), "[MUTED]" in text


def next_profile(current: str, names: list[str]) -> str:
    return names[(names.index(current) + 1) % len(names)] if current in names else names[0]


def clock(microseconds: int) -> str:
    seconds = max(0, microseconds // 1_000_000)
    hours, rest = divmod(seconds, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


# wttr.in's WorldWeatherOnline condition codes, grouped by the icon that shows them.
WEATHER_CODES = {
    "clear": {113}, "partly": {116}, "cloudy": {119, 122}, "fog": {143, 248, 260},
    "rain": {176, 263, 266, 293, 296, 353}, "pouring": {299, 302, 305, 308, 311, 314, 356, 359},
    "snow": {179, 182, 185, 227, 230, 281, 284, 317, 320, 323, 326, 329, 332, 335, 338, 350, 362, 365, 368,
             371, 374, 377},
    "storm": {200, 386, 389, 392, 395},
}


def weather(data: dict, units: str = "metric", hour: int = 12) -> dict | None:
    try:
        now = data["current_condition"][0]
        today = data["weather"][0]
        area = data.get("nearest_area", [{}])[0]
    except (KeyError, IndexError, TypeError):
        return None
    unit = "F" if units == "imperial" else "C"
    code = int(now.get("weatherCode", 0))
    kind = next((name for name, codes in WEATHER_CODES.items() if code in codes), "cloudy")
    if kind in ("clear", "partly") and not 6 <= hour < 18:
        kind += "_night"
    return {
        "kind": kind,
        "temp": f"{now[f'temp_{unit}']}°",
        "feels": f"{now[f'FeelsLike{unit}']}°",
        "high": f"{today[f'maxtemp{unit}']}°",
        "low": f"{today[f'mintemp{unit}']}°",
        "humidity": f"{now.get('humidity', '')}%",
        "summary": (now.get("weatherDesc") or [{}])[0].get("value", "").strip(),
        "place": (area.get("areaName") or [{}])[0].get("value", ""),
    }
