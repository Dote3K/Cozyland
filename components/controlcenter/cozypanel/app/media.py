# MPRIS players over D-Bus. GLib ships the D-Bus client, so no playerctl is needed.
import threading
import urllib.parse
import urllib.request
from collections import OrderedDict
from collections.abc import Callable

from gi.repository import Gdk, Gio, GLib

import system

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
# playerctld re-exports whichever player is active; listing it would show every track twice.
PROXIES = {"org.mpris.MediaPlayer2.playerctld"}
NO_TRACK = "/org/mpris/MediaPlayer2/TrackList/NoTrack"


class Player:
    def __init__(self, bus: Gio.DBusConnection, name: str, changed: Callable[[], None]) -> None:
        self.name = name
        self.proxy = Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.NONE, None, name, PATH, PLAYER, None)
        self.proxy.connect("g-properties-changed", lambda *_: changed())
        self.proxy.connect("g-signal", lambda _p, _s, signal, _a: signal == "Seeked" and changed())
        identity = Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.NONE, None, name, PATH, "org.mpris.MediaPlayer2", None)
        value = identity.get_cached_property("Identity")
        self.identity = value.unpack() if value else name.removeprefix(PREFIX).split(".")[0].capitalize()

    def _prop(self, key: str, default=None):
        value = self.proxy.get_cached_property(key)
        return value.unpack() if value is not None else default

    @property
    def metadata(self) -> dict:
        return self._prop("Metadata", {}) or {}

    @property
    def title(self) -> str:
        return str(self.metadata.get("xesam:title", "") or "")

    @property
    def artist(self) -> str:
        artist = self.metadata.get("xesam:artist", []) or []
        return ", ".join(artist) if isinstance(artist, list) else str(artist)

    @property
    def has_media(self) -> bool:
        return bool(self.title or self.artist) and self._prop("PlaybackStatus") in ("Playing", "Paused")

    @property
    def art_url(self) -> str:
        return str(self.metadata.get("mpris:artUrl", "") or "")

    @property
    def length(self) -> int:
        return int(self.metadata.get("mpris:length", 0) or 0)

    @property
    def track(self) -> str:
        return str(self.metadata.get("mpris:trackid", "") or "")

    @property
    def playing(self) -> bool:
        return self._prop("PlaybackStatus") == "Playing"

    @property
    def can_seek(self) -> bool:
        return bool(self._prop("CanSeek", False)) and self.length > 0 and self.track not in ("", NO_TRACK)

    def can(self, what: str) -> bool:
        return bool(self._prop(what, True))

    def position(self, done: Callable[[int], None]) -> None:
        # Position is never announced through PropertiesChanged, so it has to be asked for.
        def finish(bus, result) -> None:
            try:
                done(int(bus.call_finish(result).unpack()[0]))
            except GLib.Error:
                done(0)

        self.proxy.get_connection().call(self.name, PATH, "org.freedesktop.DBus.Properties", "Get",
                                         GLib.Variant("(ss)", (PLAYER, "Position")), GLib.VariantType("(v)"),
                                         Gio.DBusCallFlags.NONE, 500, None, finish)

    def seek(self, microseconds: int) -> None:
        if self.can_seek:
            self.call("SetPosition", GLib.Variant("(ox)", (self.track, microseconds)))

    def call(self, method: str, args: GLib.Variant | None = None) -> None:
        self.proxy.call(method, args, Gio.DBusCallFlags.NONE, -1, None, None)


class Players:
    def __init__(self, changed: Callable[[], None]) -> None:
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.notify = changed
        self.players: dict[str, Player] = {}
        self.chosen: str | None = None
        self.chosen_played = False
        self.recent: list[str] = []
        self.was_playing: set[str] = set()
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                                  "/org/freedesktop/DBus", None, Gio.DBusSignalFlags.NONE, self._owner_changed)
        reply = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames",
                                   None, GLib.VariantType("(as)"), Gio.DBusCallFlags.NONE, -1, None)
        for name in reply.unpack()[0]:
            self._add(name)
        self._track()

    def changed(self) -> None:
        self._track()
        self.notify()

    def _track(self) -> None:
        # Remember who started playing last, so control falls back to the most recent one.
        playing = {p.name for p in self.players.values() if p.playing}
        for name in playing - self.was_playing:
            if name in self.recent:
                self.recent.remove(name)
            self.recent.insert(0, name)
        self.was_playing = playing
        self.recent = [name for name in self.recent if name in self.players]

    def _add(self, name: str) -> None:
        if not name.startswith(PREFIX) or name in PROXIES:
            return
        try:
            self.players[name] = Player(self.bus, name, self.changed)
        except GLib.Error:
            pass

    def _owner_changed(self, _bus, _sender, _path, _iface, _signal, params) -> None:
        name, _old, new = params.unpack()
        if not name.startswith(PREFIX):
            return
        if new and name not in self.players:
            self._add(name)
        elif not new:
            self.players.pop(name, None)
        self.changed()

    def candidates(self) -> list[Player]:
        return [p for p in self.players.values() if p.has_media]

    def active(self) -> Player | None:
        candidates = self.candidates()
        name, self.chosen, self.chosen_played = system.choose_player(
            [(p.name, p.playing) for p in candidates], self.chosen, self.chosen_played, self.recent)
        return self.players.get(name) if name else None

    def choose(self, name: str) -> None:
        player = self.players.get(name)
        if player:
            self.chosen, self.chosen_played = name, player.playing
            self.notify()


# Covers live in memory only, so playing music never writes to disk; a few recent ones are kept for skipping back.
ART: OrderedDict[str, Gdk.Texture] = OrderedDict()
ART_KEEP = 3


def keep_art(url: str | None) -> None:
    for old in [key for key in ART if key != url]:
        del ART[old]


def art(url: str, done: Callable[[Gdk.Texture | None], None]) -> None:
    if url in ART:
        ART.move_to_end(url)
        done(ART[url])
        return
    if url.startswith("file://"):
        try:
            done(Gdk.Texture.new_from_filename(urllib.parse.unquote(url.removeprefix("file://"))))
        except GLib.Error:
            done(None)
        return
    if not url.startswith(("http://", "https://")):
        done(None)
        return

    def keep(data: bytes | None) -> bool:
        texture = None
        if data:
            try:
                texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
            except GLib.Error:
                pass
        if texture:
            ART[url] = texture
            while len(ART) > ART_KEEP:
                ART.popitem(last=False)
        done(texture)
        return False

    def fetch() -> None:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                data = response.read(4 * 1024 * 1024)
        except (OSError, ValueError):
            data = None
        GLib.idle_add(keep, data)

    threading.Thread(target=fetch, daemon=True).start()
