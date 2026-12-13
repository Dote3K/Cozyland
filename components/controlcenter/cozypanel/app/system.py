# Reads and changes system state. Plain functions over files and small commands, so they run off the
# GTK thread and can be tested without a display.
import json
import os
import pwd
import re
import shutil
import subprocess
from pathlib import Path

BACKLIGHT = Path("/sys/class/backlight")
BLUETOOTH = Path("/sys/class/bluetooth")
POWER_SUPPLY = Path("/sys/class/power_supply")


def run(*args: str, timeout: float = 2.0) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def spawn(command: str) -> None:
    subprocess.Popen(command, shell=True, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Actions:
    def __init__(self, cozy: str, actions_file: Path) -> None:
        self.cozy = cozy
        self.file = actions_file

    def available(self) -> set[str]:
        try:
            return set(json.loads(self.file.read_text()))
        except (OSError, ValueError):
            return set()

    def run(self, name: str) -> None:
        spawn(f"{self.cozy} action {name}")


def user() -> tuple[str, str]:
    name = os.environ.get("USER") or pwd.getpwuid(os.getuid()).pw_name
    try:
        full = pwd.getpwnam(name).pw_gecos.split(",")[0]
    except KeyError:
        full = ""
    return name, full or name


def avatar() -> str | None:
    for path in (Path.home() / ".face", Path.home() / ".face.icon", Path(f"/var/lib/AccountsService/icons/{user()[0]}")):
        if path.is_file():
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


def parse_wpctl(text: str) -> tuple[int, bool] | None:
    match = re.search(r"Volume:\s*([\d.]+)", text)
    if not match:
        return None
    return round(float(match.group(1)) * 100), "[MUTED]" in text


def volume(target: str) -> tuple[int, bool] | None:
    return parse_wpctl(run("wpctl", "get-volume", target))


def set_volume(target: str, percent: int) -> None:
    run("wpctl", "set-volume", "-l", "1.0", target, f"{max(0, min(100, percent)) / 100:.2f}")


def has_backlight() -> bool:
    return BACKLIGHT.is_dir() and any(BACKLIGHT.iterdir())


def parse_brightnessctl(text: str) -> int | None:
    # device,class,current,percent,max
    parts = text.strip().split(",")
    if len(parts) < 4 or not parts[3].endswith("%"):
        return None
    return int(parts[3].rstrip("%"))


def brightness() -> int | None:
    return parse_brightnessctl(run("brightnessctl", "-m", "-c", "backlight"))


def set_brightness(percent: int) -> None:
    # Never fully black: a screen at 0% looks broken and cannot show the slider to undo it.
    run("brightnessctl", "-q", "-c", "backlight", "set", f"{max(1, min(100, percent))}%")


def wifi() -> tuple[bool, str] | None:
    radio = run("nmcli", "radio", "wifi").strip()
    if radio not in ("enabled", "disabled"):
        return None
    name = ""
    for line in run("nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active").splitlines():
        conn, _, kind = line.rpartition(":")
        if kind == "802-11-wireless":
            name = conn.replace("\\:", ":")
            break
    return radio == "enabled", name


def set_wifi(on: bool) -> None:
    run("nmcli", "radio", "wifi", "on" if on else "off", timeout=5)


def bluetooth() -> bool | None:
    if not (BLUETOOTH.is_dir() and any(BLUETOOTH.iterdir())) or not shutil.which("bluetoothctl"):
        return None
    return "Powered: yes" in run("bluetoothctl", "show")


def set_bluetooth(on: bool) -> None:
    run("bluetoothctl", "power", "on" if on else "off", timeout=5)


def dnd() -> bool | None:
    out = run("swaync-client", "-D").strip()
    return {"true": True, "false": False}.get(out)


def modes(cozy: str) -> dict[str, bool]:
    states = {}
    for line in run(cozy, "mode", "list").splitlines():
        parts = line.split(None, 2)
        if len(parts) >= 2 and parts[0] in ("on", "off"):
            states[parts[1]] = parts[0] == "on"
    return states


def power_profiles() -> tuple[str, list[str]] | None:
    if not shutil.which("powerprofilesctl"):
        return None
    listing = run("powerprofilesctl", "list")
    names = re.findall(r"^\*?\s*([\w-]+):\s*$", listing, re.M)
    current = next(iter(re.findall(r"^\*\s*([\w-]+):\s*$", listing, re.M)), "")
    return (current, names) if names else None


def next_profile(current: str, names: list[str]) -> str:
    return names[(names.index(current) + 1) % len(names)] if current in names else names[0]


def set_profile(name: str) -> None:
    run("powerprofilesctl", "set", name)


class Caffeine:
    # A logind idle inhibitor: hypridle honours it, and it ends with this process.
    def __init__(self) -> None:
        self.process: subprocess.Popen | None = None

    @property
    def on(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def toggle(self) -> None:
        if self.on:
            self.process.terminate()
            self.process = None
        else:
            self.process = subprocess.Popen(
                ["systemd-inhibit", "--what=idle", "--who=cozyland", "--why=Keep the screen on", "sleep", "infinity"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
