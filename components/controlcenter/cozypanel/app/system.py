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
ACCOUNT_ICONS = Path("/var/lib/AccountsService/icons")


def user() -> tuple[str, str]:
    name = os.environ.get("USER") or pwd.getpwuid(os.getuid()).pw_name
    try:
        full = pwd.getpwnam(name).pw_gecos.split(",")[0]
    except KeyError:
        full = ""
    return name, full or name


def avatar(icon_file: str = "", name: str = "", faces: Path = SDDM_FACES, home: Path | None = None,
           icons: Path = ACCOUNT_ICONS) -> str | None:
    # The order SDDM itself uses: the AccountsService icon, ~/.face.icon, then the theme's faces.
    name = name or user()[0]
    home = home or Path.home()
    for path in (Path(icon_file) if icon_file else None, icons / name, home / ".face.icon", faces / f"{name}.face.icon",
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


def battery_charge(root: Path = POWER_SUPPLY) -> int | None:
    for supply in sorted(root.glob("BAT*")):
        for name in ("energy_now", "charge_now"):
            try:
                return int((supply / name).read_text())
            except (OSError, ValueError):
                continue
    return None


class Drain:
    WINDOW = 600

    def __init__(self) -> None:
        self.status = ""
        self.samples: list[tuple[float, int]] = []

    def add(self, when: float, status: str, charge: int) -> None:
        if status != self.status:
            self.status, self.samples = status, []
        self.samples.append((when, charge))
        while len(self.samples) > 2 and when - self.samples[1][0] >= self.WINDOW:
            self.samples.pop(0)

    def seconds_left(self) -> int:
        if self.status != "Discharging" or len(self.samples) < 2:
            return 0
        (start, first), (end, last) = self.samples[0], self.samples[-1]
        if end - start < 60 or first <= last:
            return 0
        return round(last * (end - start) / (first - last))


def duration(seconds: int) -> str:
    hours, minutes = divmod(round(seconds / 60), 60)
    return f"{hours}h {minutes}m" if hours else f"{minutes}m"


def battery_note(status: str, to_empty: int, to_full: int) -> str:
    seconds = to_empty if status == "Discharging" else to_full if status == "Charging" else 0
    return duration(seconds) if seconds else ""


def battery_glyph(status: str) -> str:
    return {"Charging": "battery_charging", "Full": "plugged", "Not charging": "plugged"}.get(status, "battery_full")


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


# WMO weather codes as Open-Meteo reports them: the icon group and a short description.
WEATHER_KINDS = {
    "clear": {0}, "partly": {1, 2}, "cloudy": {3}, "fog": {45, 48},
    "rain": {51, 53, 55, 56, 57, 61, 63, 80, 81}, "pouring": {65, 66, 67, 82},
    "snow": {71, 73, 75, 77, 85, 86}, "storm": {95, 96, 99},
}
WEATHER_TEXT = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Rime fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Rain showers", 81: "Rain showers",
    82: "Violent showers", 85: "Snow showers", 86: "Snow showers", 95: "Thunderstorm", 96: "Thunderstorm, hail",
    99: "Thunderstorm, hail",
}


def weather(data: dict, place: str) -> dict | None:
    try:
        now = data["current"]
        daily = data["daily"]
        code = int(now["weather_code"])
        values = {
            "temp": round(now["temperature_2m"]), "feels": round(now["apparent_temperature"]),
            "high": round(daily["temperature_2m_max"][0]), "low": round(daily["temperature_2m_min"][0]),
        }
        humidity = round(now["relative_humidity_2m"])
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    kind = next((name for name, codes in WEATHER_KINDS.items() if code in codes), "cloudy")
    if kind in ("clear", "partly") and not now.get("is_day", 1):
        kind += "_night"
    hourly = data.get("hourly") or {}
    hours = [(when[11:13], round(value)) for when, value in zip(hourly.get("time", []), hourly.get("temperature_2m", []))
             if value is not None]
    return {"kind": kind, "hours": hours, **{k: f"{v}°" for k, v in values.items()}, "humidity": f"{humidity}%",
            "summary": WEATHER_TEXT.get(code, ""), "place": place}


def places(data: dict) -> list[dict]:
    found = []
    for item in data.get("results", []) or []:
        try:
            parts = [item["name"], item.get("admin1", ""), item.get("country", "")]
            label = ", ".join(dict.fromkeys(p for p in parts if p))
            # A city and its province often share a name; the first (most populous) one is kept.
            if any(place["label"] == label for place in found):
                continue
            found.append({"name": item["name"], "label": label, "latitude": float(item["latitude"]),
                          "longitude": float(item["longitude"])})
        except (KeyError, TypeError, ValueError):
            continue
    return found


def choose_player(players: list[tuple[str, bool]], chosen: str | None, chosen_played: bool,
                  recent: list[str]) -> tuple[str | None, str | None, bool]:
    # A picked player stays in control until it stops after having played while another one plays,
    # or goes away; then control follows whichever started playing last. Returns (active, chosen, played).
    playing = {name: on for name, on in players}
    if chosen in playing:
        if playing[chosen]:
            return chosen, chosen, True
        if not (chosen_played and any(on for name, on in players if name != chosen)):
            return chosen, chosen, chosen_played
    order = {name: i for i, name in enumerate(recent)}
    pool = [name for name, on in players if on] or [name for name, _ in players]
    active = min(pool, key=lambda name: order.get(name, len(order))) if pool else None
    return active, None, False


def beside(spot: float, length: float, size: float, gap: int) -> tuple[bool, int]:
    """Center a panel on `spot` along a screen edge, kept `gap` inside it: (measured from the far end, margin)."""
    far = spot > length / 2
    room = length - spot if far else spot
    return far, max(gap, round(room - size / 2))


def bar_spot(cursor: dict, layers: dict, monitor: dict) -> tuple[float, float] | None:
    """Where on this monitor the cursor is, if it is over the bar."""
    x, y = cursor["x"], cursor["y"]
    for level in layers.get(monitor["name"], {}).get("levels", {}).values():
        for layer in level:
            if (layer["namespace"] == "waybar" and layer["x"] <= x < layer["x"] + layer["w"]
                    and layer["y"] <= y < layer["y"] + layer["h"]):
                return x - monitor["x"], y - monitor["y"]
    return None
