# Live system state. Each source talks D-Bus or listens for events and pushes changes into the Hub, so the
# panel is already current when it opens and a click never waits on a command-line tool.
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

from gi.repository import Gio, GLib

import system

SYSTEM, SESSION = Gio.BusType.SYSTEM, Gio.BusType.SESSION
NM = "org.freedesktop.NetworkManager"
SINK, SOURCE = "@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"


class Hub:
    def __init__(self) -> None:
        self.state: dict = {}
        self.listeners: list[Callable[[set[str]], None]] = []

    def set(self, **values) -> None:
        changed = {k for k, v in values.items() if k not in self.state or self.state[k] != v}
        if changed:
            self.state.update(values)
            for listener in self.listeners:
                listener(changed)


def proxy(bus: Gio.BusType, name: str, path: str, iface: str, start: bool = False) -> Gio.DBusProxy | None:
    flags = Gio.DBusProxyFlags.NONE if start else Gio.DBusProxyFlags.DO_NOT_AUTO_START
    try:
        return Gio.DBusProxy.new_for_bus_sync(bus, flags, None, name, path, iface, None)
    except GLib.Error:
        return None


def prop(p: Gio.DBusProxy, key: str, default=None):
    value = p.get_cached_property(key)
    return value.unpack() if value is not None else default


def call(p: Gio.DBusProxy, method: str, args: GLib.Variant | None = None,
         done: Callable[[GLib.Variant | None], None] | None = None, timeout: int = 3000) -> None:
    def finish(source, result) -> None:
        try:
            reply = source.call_finish(result)
        except GLib.Error:
            reply = None
        if done:
            done(reply)

    p.call(method, args, Gio.DBusCallFlags.NONE, timeout, None, finish)


def set_prop(p: Gio.DBusProxy, key: str, value: GLib.Variant, done: Callable[[bool], None] | None = None) -> None:
    call(p, "org.freedesktop.DBus.Properties.Set", GLib.Variant("(ssv)", (p.get_interface_name(), key, value)),
         lambda reply: done and done(reply is not None))


def run(args: list[str], done: Callable[[str], None] | None = None) -> None:
    flags = Gio.SubprocessFlags.STDERR_SILENCE | (Gio.SubprocessFlags.STDOUT_PIPE if done else Gio.SubprocessFlags.STDOUT_SILENCE)
    try:
        process = Gio.Subprocess.new(args, flags)
    except GLib.Error:
        if done:
            done("")
        return

    def finish(source, result) -> None:
        try:
            _ok, out, _err = source.communicate_utf8_finish(result)
        except GLib.Error:
            out = ""
        done(out or "")

    if done:
        process.communicate_utf8_async(None, None, finish)
    else:
        process.wait_async(None, None, None)


def watch_owner(p: Gio.DBusProxy, read: Callable[[], None]) -> None:
    p.connect("g-properties-changed", lambda *_: read())
    p.connect("notify::g-name-owner", lambda *_: read())


class Network:
    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.active: dict[str, Gio.DBusProxy | None] = {}
        self.nm = proxy(SYSTEM, NM, "/org/freedesktop/NetworkManager", NM)
        if not self.nm or not self._has_wifi():
            self.nm = None
            hub.set(wifi=None)
            return
        watch_owner(self.nm, self.read)
        self.read()

    def _has_wifi(self) -> bool:
        for path in prop(self.nm, "Devices", []):
            device = proxy(SYSTEM, NM, path, f"{NM}.Device")
            if device and prop(device, "DeviceType") == 2:
                return True
        return False

    def read(self) -> None:
        if not self.nm.get_name_owner():
            self.hub.set(wifi=None)
            return
        paths = prop(self.nm, "ActiveConnections", [])
        self.active = {path: self.active.get(path) or proxy(SYSTEM, NM, path, f"{NM}.Connection.Active") for path in paths}
        name = next((prop(c, "Id", "") for c in self.active.values() if c and prop(c, "Type") == "802-11-wireless"), "")
        self.hub.set(wifi=(bool(prop(self.nm, "WirelessEnabled")), name))

    def toggle(self, on: bool) -> None:
        self.hub.set(wifi=(on, ""))
        set_prop(self.nm, "WirelessEnabled", GLib.Variant("b", on), lambda ok: ok or self.read())


class Bluetooth:
    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.adapter = None
        manager = proxy(SYSTEM, "org.bluez", "/", "org.freedesktop.DBus.ObjectManager")
        try:
            objects = manager.call_sync("GetManagedObjects", None, Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
        except (GLib.Error, AttributeError):
            objects = {}
        path = next((p for p, ifaces in sorted(objects.items()) if "org.bluez.Adapter1" in ifaces), None)
        if path:
            self.adapter = proxy(SYSTEM, "org.bluez", path, "org.bluez.Adapter1")
        if not self.adapter:
            hub.set(bluetooth=None)
            return
        watch_owner(self.adapter, self.read)
        self.read()

    def read(self) -> None:
        self.hub.set(bluetooth=bool(prop(self.adapter, "Powered")) if self.adapter.get_name_owner() else None)

    def toggle(self, on: bool) -> None:
        self.hub.set(bluetooth=on)

        def done(ok: bool) -> None:
            # A soft rfkill block refuses Powered; lift it once and try again.
            if not ok and on:
                run(["rfkill", "unblock", "bluetooth"], lambda _out: set_prop(
                    self.adapter, "Powered", GLib.Variant("b", True), lambda ok: ok or self.read()))
            elif not ok:
                self.read()

        set_prop(self.adapter, "Powered", GLib.Variant("b", on), done)


class Dnd:
    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.cc = proxy(SESSION, "org.erikreider.swaync.cc", "/org/erikreider/swaync/cc", "org.erikreider.swaync.cc")
        if not self.cc:
            hub.set(dnd=None)
            return
        self.cc.connect("g-signal", self.signal)
        self.cc.connect("notify::g-name-owner", lambda *_: self.read())
        self.read()

    def read(self) -> None:
        if not self.cc.get_name_owner():
            self.hub.set(dnd=None)
            return
        call(self.cc, "GetDnd", None, lambda reply: self.hub.set(dnd=reply.unpack()[0] if reply else None))

    def signal(self, _proxy, _sender, name: str, params: GLib.Variant) -> None:
        if name in ("Subscribe", "SubscribeV2"):
            self.hub.set(dnd=params.unpack()[1])

    def toggle(self, on: bool) -> None:
        self.hub.set(dnd=on)
        call(self.cc, "SetDnd", GLib.Variant("(b)", (on,)), lambda reply: reply or self.read())


class Profiles:
    CANDIDATES = (("org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles"),
                  ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles"))

    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.p = None
        for name, path in self.CANDIDATES:
            candidate = proxy(SYSTEM, name, path, name)
            if candidate and candidate.get_name_owner():
                self.p = candidate
                break
        if not self.p:
            hub.set(profile=None)
            return
        watch_owner(self.p, self.read)
        self.read()

    def read(self) -> None:
        names = [entry.get("Profile") for entry in prop(self.p, "Profiles", []) if entry.get("Profile")]
        self.hub.set(profile=(prop(self.p, "ActiveProfile", ""), names) if names else None)

    def cycle(self) -> None:
        current, names = self.hub.state["profile"]
        target = system.next_profile(current, names)
        self.hub.set(profile=(target, names))
        set_prop(self.p, "ActiveProfile", GLib.Variant("s", target), lambda ok: ok or self.read())


class Audio:
    EVENT = re.compile(r"on (sink|source|server) #")

    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.queued = False
        self.followers: list[Callable[[], None]] = []
        self.watch()
        self.read()

    def watch(self) -> None:
        try:
            # pdeathsig: the listener dies with the panel even when the panel is killed outright.
            process = Gio.Subprocess.new(["setpriv", "--pdeathsig", "TERM", "pactl", "subscribe"],
                                         Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            return
        stream = Gio.DataInputStream.new(process.get_stdout_pipe())
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.line)

    def line(self, stream: Gio.DataInputStream, result) -> None:
        try:
            text, _length = stream.read_line_finish_utf8(result)
        except GLib.Error:
            text = None
        if text is None:
            # pactl exits when PipeWire restarts; follow the new server.
            GLib.timeout_add_seconds(2, lambda: (self.watch(), self.read(), False)[2])
            return
        if self.EVENT.search(text) and not self.queued:
            self.queued = True
            GLib.timeout_add(40, self.read)
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.line)

    def read(self) -> bool:
        self.queued = False
        run(["wpctl", "get-volume", SINK], lambda out: self.hub.set(volume=system.parse_wpctl(out)))
        run(["wpctl", "get-volume", SOURCE], lambda out: self.hub.set(mic=system.parse_wpctl(out)))
        for follower in self.followers:
            follower()
        return False

    def set_volume(self, key: str, percent: int) -> None:
        current = self.hub.state.get(key)
        if current:
            self.hub.set(**{key: (percent, current[1])})
        run(["wpctl", "set-volume", "-l", "1.0", SINK if key == "volume" else SOURCE, f"{percent / 100:.2f}"])

    def toggle_mute(self, key: str) -> None:
        current = self.hub.state.get(key)
        if current:
            self.hub.set(**{key: (current[0], not current[1])})
        run(["wpctl", "set-mute", SINK if key == "volume" else SOURCE, "toggle"])


class Backlight:
    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.device = system.backlight()
        self.bus = Gio.bus_get_sync(SYSTEM, None) if self.device else None
        self.read()

    def read(self) -> None:
        self.hub.set(brightness=system.brightness(self.device) if self.device else None)

    def set(self, percent: int) -> None:
        self.hub.set(brightness=percent)
        raw = system.brightness_raw(self.device, percent)

        def done(bus, result) -> None:
            try:
                bus.call_finish(result)
            except GLib.Error:
                run(["brightnessctl", "-q", "-d", self.device.name, "set", str(raw)])

        # logind lets the session user set the backlight without root or a helper binary.
        self.bus.call("org.freedesktop.login1", "/org/freedesktop/login1/session/auto", "org.freedesktop.login1.Session",
                      "SetBrightness", GLib.Variant("(ssu)", ("backlight", self.device.name, raw)), None,
                      Gio.DBusCallFlags.NONE, 2000, None, done)


class Account:
    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.name, self.full = system.user()
        self.p = None
        # accounts-daemon is D-Bus activated and often not running when the panel starts.
        accounts = proxy(SYSTEM, "org.freedesktop.Accounts", "/org/freedesktop/Accounts", "org.freedesktop.Accounts", start=True)
        try:
            path = accounts.call_sync("FindUserByName", GLib.Variant("(s)", (self.name,)), Gio.DBusCallFlags.NONE,
                                      1000, None).unpack()[0]
            self.p = proxy(SYSTEM, "org.freedesktop.Accounts", path, "org.freedesktop.Accounts.User", start=True)
        except (GLib.Error, AttributeError):
            pass
        if self.p:
            self.p.connect("g-properties-changed", lambda *_: self.read())
            self.p.connect("g-signal", lambda _p, _s, name, _a: name == "Changed" and self.reload())
        self.read()

    def reload(self) -> None:
        # Older AccountsService only says "Changed" without new values.
        def done(reply: GLib.Variant | None) -> None:
            if reply:
                values = reply.get_child_value(0)
                for i in range(values.n_children()):
                    entry = values.get_child_value(i)
                    self.p.set_cached_property(entry.get_child_value(0).get_string(), entry.get_child_value(1).get_variant())
            self.read()

        call(self.p, "org.freedesktop.DBus.Properties.GetAll", GLib.Variant("(s)", ("org.freedesktop.Accounts.User",)), done)

    def read(self) -> None:
        icon = prop(self.p, "IconFile", "") if self.p else ""
        real = (prop(self.p, "RealName", "") if self.p else "") or self.full
        path = system.avatar(icon, self.name)
        self.hub.set(user=real, avatar=(path, os.stat(path).st_mtime) if path else None)


class Local:
    def __init__(self, hub: Hub, state_file: Path, modes_file: Path, backlight: Backlight) -> None:
        self.hub = hub
        self.state_file = state_file
        self.modes_file = modes_file
        self.backlight = backlight
        self.cpu = system.cpu_times()
        # UPower averages the current over minutes; sysfs alone gives an estimate that jumps every tick.
        self.upower = proxy(SYSTEM, "org.freedesktop.UPower", "/org/freedesktop/UPower/devices/DisplayDevice",
                            "org.freedesktop.UPower.Device")
        # Some firmware (HP) reports no current while on battery, so UPower never has a time; the charge still drops.
        self.drain = system.Drain()
        self.sample()
        GLib.timeout_add_seconds(30, self.sample)

    def sample(self) -> bool:
        battery, charge = system.battery(), system.battery_charge()
        if battery and charge:
            self.drain.add(time.monotonic(), battery[1], charge)
        return True

    def battery_note(self, status: str) -> str:
        times = (prop(self.upower, "TimeToEmpty", 0), prop(self.upower, "TimeToFull", 0)) if self.upower else (0, 0)
        return system.battery_note(status, times[0] or self.drain.seconds_left(), times[1])

    def available_modes(self) -> set[str]:
        try:
            return set(json.loads(self.modes_file.read_text()))
        except (OSError, ValueError):
            return set()

    def tick(self) -> None:
        cpu = system.cpu_times()
        battery = system.battery()
        modes = system.modes(self.state_file)
        available = self.available_modes()
        self.hub.set(
            uptime=system.uptime(), cpu=system.cpu_percent(self.cpu, cpu), memory=system.memory_percent(),
            disk=system.disk_percent(),
            battery=(battery[0], self.battery_note(battery[1]), system.battery_glyph(battery[1])) if battery else None,
            nightlight=modes.get("nightlight", False) if "nightlight" in available else None,
            gaming=modes.get("gaming", False) if "gaming" in available else None,
        )
        self.cpu = cpu
        self.backlight.read()


class Actions:
    def __init__(self, cozy: str, actions_file: Path) -> None:
        self.cozy = cozy
        self.file = actions_file

    def commands(self) -> dict[str, str]:
        try:
            return json.loads(self.file.read_text())
        except (OSError, ValueError):
            return {}

    def run(self, name: str) -> None:
        command = self.commands().get(name)
        if command:
            # A scope of its own, so a lock screen or app outlives a restart of this service.
            run(["systemd-run", "--user", "--scope", "--quiet", "--collect", "sh", "-c", command])

    def mode(self, name: str, on: bool, hub: Hub, local: Local) -> None:
        hub.set(**{name: on})
        run([self.cozy, "mode", name, "on" if on else "off"], lambda _out: local.tick())


class Caffeine:
    # A logind idle inhibitor: hypridle honours it, and it ends with this process.
    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.process: Gio.Subprocess | None = None
        hub.set(caffeine=False)

    def toggle(self, on: bool) -> None:
        if self.process:
            self.process.force_exit()
            self.process = None
        if on:
            self.process = Gio.Subprocess.new(
                ["systemd-inhibit", "--what=idle", "--who=cozyland", "--why=Keep the screen on", "sleep", "infinity"],
                Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
            self.process.wait_async(None, None, None)
        self.hub.set(caffeine=on)


class Weather:
    # Open-Meteo: free, keyless, and searched by name, so nothing is guessed from the network address.
    EVERY = 30 * 60
    FORECAST = "https://api.open-meteo.com/v1/forecast"
    SEARCH = "https://geocoding-api.open-meteo.com/v1/search"

    def __init__(self, hub: Hub, units: str, state_dir: Path) -> None:
        self.hub = hub
        self.units = units
        self.location_file = state_dir / "weather.json"
        self.location = self.load(self.location_file)
        hub.set(weather=None, weather_place=self.location["name"] if self.location else None)
        # Forecasts stay in memory: the daemon lives for the session, so one fetch at login is all it costs.
        GLib.timeout_add_seconds(2, lambda: (self.refresh(), False)[1])
        GLib.timeout_add_seconds(self.EVERY, lambda: (self.refresh(), True)[1])

    @staticmethod
    def load(path: Path) -> dict | None:
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return None

    def key(self) -> str:
        return f"{self.location['latitude']},{self.location['longitude']}|{self.units}" if self.location else ""

    def show(self, data: dict) -> bool:
        if self.location:
            self.hub.set(weather=system.weather(data, self.location["name"]))
        return False

    def set_location(self, place: dict | None) -> None:
        self.location = {k: place[k] for k in ("name", "label", "latitude", "longitude")} if place else None
        try:
            if place:
                self.location_file.write_text(json.dumps(self.location) + "\n")
            else:
                self.location_file.unlink(missing_ok=True)
        except OSError:
            pass
        self.hub.set(weather=None, weather_place=self.location["name"] if self.location else None)
        self.refresh()

    def refresh(self) -> None:
        if not self.location:
            return
        query = {
            "latitude": self.location["latitude"], "longitude": self.location["longitude"], "timezone": "auto",
            "forecast_days": 1, "forecast_hours": 13, "hourly": "temperature_2m", "daily": "temperature_2m_max,temperature_2m_min",
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,is_day",
        }
        if self.units == "imperial":
            query["temperature_unit"] = "fahrenheit"
        key = self.key()

        def done(data: dict | None) -> None:
            if data is not None and key == self.key():
                self.show(data)

        fetch_json(f"{self.FORECAST}?{urllib.parse.urlencode(query)}", done)

    def search(self, text: str, done: Callable[[list[dict]], None]) -> None:
        query = urllib.parse.urlencode({"name": text, "count": 4, "format": "json"})
        fetch_json(f"{self.SEARCH}?{query}", lambda data: done(system.places(data or {})))


def fetch_json(url: str, done: Callable[[dict | None], None]) -> None:
    def work() -> None:
        try:
            with urllib.request.urlopen(url, timeout=10) as response:
                data = json.loads(response.read(1024 * 1024))
        except (OSError, ValueError):
            data = None
        GLib.idle_add(lambda: (done(data), False)[1])

    threading.Thread(target=work, daemon=True).start()


class Services:
    def __init__(self, cozy: str, actions_file: Path, state_dir: Path, units: str) -> None:
        self.hub = Hub()
        self.actions = Actions(cozy, actions_file)
        self.network = Network(self.hub)
        self.bluetooth = Bluetooth(self.hub)
        self.dnd = Dnd(self.hub)
        self.profiles = Profiles(self.hub)
        self.audio = Audio(self.hub)
        self.backlight = Backlight(self.hub)
        self.account = Account(self.hub)
        self.caffeine = Caffeine(self.hub)
        self.weather = Weather(self.hub, units, state_dir)
        self.local = Local(self.hub, state_dir / "state.toml", actions_file.parent / "modes.json", self.backlight)
        self.local.tick()
