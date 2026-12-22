# Waybar's own mpris module skips updates from stopped players, so a closed browser tab leaves its title behind.
import json
import sys

from gi.repository import Gio, GLib

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
PROPERTIES = "org.freedesktop.DBus.Properties"
PLAYERCTLD = PREFIX + "playerctld"
METHODS = {"play-pause": "PlayPause", "next": "Next", "previous": "Previous"}


def choose(players: list[dict]) -> dict | None:
    # Players come most recently used first.
    for status in ("Playing", "Paused"):
        for player in players:
            if player["status"] == status and (player["title"] or player["artist"]):
                return player
    return None


def describe(player: dict | None) -> str:
    if not player:
        return json.dumps({"text": "", "alt": "stopped", "class": "stopped", "tooltip": ""})
    state = player["status"].lower()
    parts = [part for part in (player["artist"], player["title"]) if part]
    return json.dumps({"text": player["title"] or player["artist"], "alt": state, "class": state,
                       "tooltip": "  ".join(parts)})


def order(names: list[str], recent: list[str]) -> list[str]:
    names = sorted(n for n in names if n.startswith(PREFIX) and n != PLAYERCTLD)
    return sorted(names, key=lambda n: recent.index(n) if n in recent else len(recent))


def call(bus: Gio.DBusConnection, name: str, path: str, iface: str, method: str, args: GLib.Variant | None = None):
    try:
        reply = bus.call_sync(name, path, iface, method, args, None, Gio.DBusCallFlags.NONE, 1000, None)
        return reply.unpack()
    except GLib.Error:
        return None


def players(bus: Gio.DBusConnection) -> list[dict]:
    recent = call(bus, PLAYERCTLD, PATH, PROPERTIES, "Get",
                  GLib.Variant("(ss)", ("com.github.altdesktop.playerctld", "PlayerNames")))
    names = call(bus, "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames")
    found = []
    for name in order(names[0] if names else [], recent[0] if recent else []):
        reply = call(bus, name, PATH, PROPERTIES, "GetAll", GLib.Variant("(s)", (PLAYER,)))
        if reply:
            data = reply[0].get("Metadata") or {}
            artist = data.get("xesam:artist") or ""
            found.append({"name": name, "status": reply[0].get("PlaybackStatus", ""),
                          "title": str(data.get("xesam:title") or ""),
                          "artist": ", ".join(artist) if isinstance(artist, list) else str(artist)})
    return found


def follow(bus: Gio.DBusConnection) -> None:
    loop = GLib.MainLoop()
    shown = None
    pending = 0

    def show() -> bool:
        nonlocal shown, pending
        pending = 0
        line = describe(choose(players(bus)))
        if line != shown:
            shown = line
            try:
                print(line, flush=True)
            except BrokenPipeError:
                loop.quit()
        return False

    def changed(*_args) -> None:
        # A track change arrives as several signals, some with half the metadata.
        nonlocal pending
        if not pending:
            pending = GLib.timeout_add(100, show)

    def owner_changed(_bus, _sender, _path, _iface, _signal, params) -> None:
        if params.unpack()[0].startswith(PREFIX):
            changed()

    bus.signal_subscribe(None, PROPERTIES, "PropertiesChanged", PATH, None, Gio.DBusSignalFlags.NONE, changed)
    bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged", "/org/freedesktop/DBus",
                         None, Gio.DBusSignalFlags.NONE, owner_changed)
    show()
    loop.run()


def main() -> None:
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    if len(sys.argv) > 1:
        player = choose(players(bus))
        if player:
            call(bus, player["name"], PATH, PLAYER, METHODS[sys.argv[1]])
    else:
        follow(bus)


if __name__ == "__main__":
    main()
