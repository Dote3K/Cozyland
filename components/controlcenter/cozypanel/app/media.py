# MPRIS players over D-Bus. GLib ships the D-Bus client, so no playerctl is needed.
import hashlib
import threading
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

from gi.repository import Gio, GLib

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"


class Player:
    def __init__(self, bus: Gio.DBusConnection, name: str, changed: Callable[[], None]) -> None:
        self.name = name
        self.proxy = Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.NONE, None, name, PATH, PLAYER, None)
        self.proxy.connect("g-properties-changed", lambda *_: changed())
        identity = Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.NONE, None, name, PATH, "org.mpris.MediaPlayer2", None)
        value = identity.get_cached_property("Identity")
        self.identity = value.unpack() if value else name.removeprefix(PREFIX).split(".")[0]

    def _prop(self, key: str, default=None):
        value = self.proxy.get_cached_property(key)
        return value.unpack() if value is not None else default

    @property
    def metadata(self) -> dict:
        return self._prop("Metadata", {}) or {}

    @property
    def title(self) -> str:
        return self.metadata.get("xesam:title", "") or ""

    @property
    def artist(self) -> str:
        return ", ".join(self.metadata.get("xesam:artist", []) or [])

    @property
    def art_url(self) -> str:
        return self.metadata.get("mpris:artUrl", "") or ""

    @property
    def length(self) -> int:
        return int(self.metadata.get("mpris:length", 0) or 0)

    @property
    def playing(self) -> bool:
        return self._prop("PlaybackStatus") == "Playing"

    def position(self) -> int:
        # Position is never announced through PropertiesChanged, so it has to be asked for.
        try:
            reply = self.proxy.get_connection().call_sync(
                self.name, PATH, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (PLAYER, "Position")),
                GLib.VariantType("(v)"), Gio.DBusCallFlags.NONE, 500, None)
            return int(reply.unpack()[0])
        except GLib.Error:
            return 0

    def call(self, method: str) -> None:
        self.proxy.call(method, None, Gio.DBusCallFlags.NONE, -1, None, None, None)


class Players:
    def __init__(self, changed: Callable[[], None]) -> None:
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.changed = changed
        self.players: dict[str, Player] = {}
        self.current = 0
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                                  "/org/freedesktop/DBus", None, Gio.DBusSignalFlags.NONE, self._owner_changed)
        reply = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames",
                                   None, GLib.VariantType("(as)"), Gio.DBusCallFlags.NONE, -1, None)
        for name in reply.unpack()[0]:
            if name.startswith(PREFIX):
                self._add(name)

    def _add(self, name: str) -> None:
        try:
            self.players[name] = Player(self.bus, name, self.changed)
        except GLib.Error:
            pass

    def _owner_changed(self, _bus, _sender, _path, _iface, _signal, params) -> None:
        name, old, new = params.unpack()
        if not name.startswith(PREFIX):
            return
        if new and name not in self.players:
            self._add(name)
        elif not new:
            self.players.pop(name, None)
        self.changed()

    def active(self) -> Player | None:
        players = list(self.players.values())
        if not players:
            return None
        self.current %= len(players)
        return players[self.current]

    def cycle(self, step: int) -> None:
        if self.players:
            self.current = (self.current + step) % len(self.players)
            self.changed()


def art_path(url: str, cache: Path, done: Callable[[str | None], None]) -> None:
    # Local files come as file:// URLs; remote covers are fetched once in the background and kept.
    if not url:
        done(None)
        return
    if url.startswith("file://"):
        done(urllib.parse.unquote(url.removeprefix("file://")))
        return
    if not url.startswith(("http://", "https://")):
        done(None)
        return
    target = cache / hashlib.sha256(url.encode()).hexdigest()[:24]
    if target.exists():
        done(str(target))
        return

    def fetch() -> None:
        try:
            cache.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(url, timeout=5) as response:
                target.write_bytes(response.read(4 * 1024 * 1024))
            GLib.idle_add(done, str(target))
        except (OSError, ValueError):
            GLib.idle_add(done, None)

    threading.Thread(target=fetch, daemon=True).start()
