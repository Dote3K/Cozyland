# What each page lists and what a click on a row does. A source only listens and scans while its page is open.
import json
from collections.abc import Callable

from gi.repository import Gio, GLib

import lists
from lists import NM, Item
from services import SYSTEM, call, prop, proxy, run

BLUEZ = "org.bluez"
SETTLE = 300


def managed(name: str, path: str, done: Callable[[dict], None]) -> None:
    root = proxy(SYSTEM, name, path, "org.freedesktop.DBus.ObjectManager")
    if root:
        call(root, "GetManagedObjects", None, lambda reply: done(reply.unpack()[0] if reply else {}))
    else:
        done({})


class Source:
    title = ""
    action = ""
    key = ""
    off = ""
    empty = ""

    def __init__(self, services) -> None:
        self.services = services
        self.changed: Callable[[], None] = lambda: None
        self.opened = False
        self.queued = False
        self.items: list[Item] | None = None
        self.busy = ""
        self.failed: tuple[str, str] = ("", "")
        self.asking = ""

    def open(self, changed: Callable[[], None]) -> None:
        self.changed, self.opened, self.items, self.failed, self.asking = changed, True, None, ("", ""), ""
        self.start()
        self.refresh()

    def close(self) -> None:
        self.opened = False
        self.changed = lambda: None
        self.stop()

    def on(self) -> bool:
        return True

    def turn_on(self) -> None:
        pass

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def refresh(self) -> None:
        pass

    def choose(self, key: str) -> None:
        pass

    def answer(self, text: str) -> None:
        pass

    def queue(self, *_args) -> None:
        # Scans report every device on its own; read once after they settle.
        if not self.queued:
            self.queued = True
            GLib.timeout_add(SETTLE, self.settle)

    def settle(self) -> bool:
        self.queued = False
        if self.opened:
            self.refresh()
        return False

    def fail(self, key: str, text: str) -> None:
        self.busy = ""
        self.failed = (key, text)
        self.queue()

    def note(self, key: str, plain: str) -> str:
        return "Connecting…" if key == self.busy else self.failed[1] if key == self.failed[0] else plain


class Signals:
    # Every signal of one system service, for as long as a page needs them.
    def __init__(self, name: str, heard: Callable) -> None:
        self.name, self.heard, self.id = name, heard, 0
        self.bus: Gio.DBusConnection | None = None

    def start(self) -> None:
        if not self.id:
            self.bus = Gio.bus_get_sync(SYSTEM, None)
            self.id = self.bus.signal_subscribe(self.name, None, None, None, None, Gio.DBusSignalFlags.NONE, self.heard)

    def stop(self) -> None:
        if self.id:
            self.bus.signal_unsubscribe(self.id)
            self.id = 0


class Wifi(Source):
    title, action, key = "Wi-Fi", "network.settings", "wifi"
    off, empty = "Wi-Fi is off", "No networks found"
    ACTIVATED, NEED_AUTH, FAILED = 100, 60, 120
    BAD_SECRETS = (7, 8)
    PATIENCE = 120

    def __init__(self, services) -> None:
        super().__init__(services)
        self.nm = services.network.nm
        self.signals = Signals(NM, self.signal)
        self.device = ""
        self.saved: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.networks: dict[str, lists.Network] = {}
        # The connection made for the attempt under way: a wrong password must not stay behind as a saved network.
        self.made = ""
        self.attempt = 0

    def on(self) -> bool:
        return bool((self.services.hub.state.get("wifi") or (False,))[0])

    def turn_on(self) -> None:
        self.services.network.toggle(True)

    def start(self) -> None:
        self.names = {}
        self.signals.start()
        self.scan()

    def stop(self) -> None:
        if not self.busy:
            self.signals.stop()

    def scan(self) -> None:
        radio = self.device and proxy(SYSTEM, NM, self.device, f"{NM}.Device.Wireless")
        if radio:
            call(radio, "RequestScan", GLib.Variant("(a{sv})", ({},)))

    def refresh(self) -> None:
        managed(NM, "/org/freedesktop", self.found)

    def found(self, objects: dict) -> None:
        first = not self.device
        self.device = lists.wifi_device(objects)
        if first and self.device:
            self.scan()
        paths = [path for path, ifaces in objects.items() if f"{NM}.Settings.Connection" in ifaces]
        self.names = {path: name for path, name in self.names.items() if path in paths}
        waiting = [path for path in paths if path not in self.names]
        if not waiting:
            self.show(objects)
        for path in waiting:
            self.read_name(path, waiting, objects)

    def read_name(self, path: str, waiting: list[str], objects: dict) -> None:
        def done(reply: GLib.Variant | None) -> None:
            wireless = reply.unpack()[0].get("802-11-wireless", {}) if reply else {}
            self.names[path] = bytes(wireless.get("ssid", [])).decode(errors="replace")
            waiting.remove(path)
            if not waiting:
                self.show(objects)

        connection = proxy(SYSTEM, NM, path, f"{NM}.Settings.Connection")
        if connection:
            call(connection, "GetSettings", None, done)
        else:
            done(None)

    def show(self, objects: dict) -> None:
        self.saved = {name: path for path, name in self.names.items() if name}
        found = lists.networks(objects, self.device, self.saved)
        self.networks = {network.ssid: network for network in found}
        self.items = [self.item(network) for network in found]
        self.changed()

    def item(self, network: lists.Network) -> Item:
        joined = network.active and network.ssid != self.busy
        plain = "Connected" if joined else "Saved" if network.saved else "Secured" if network.security else "Open"
        return Item(network.ssid, f"wifi_{lists.bars(network.strength)}", network.ssid, self.note(network.ssid, plain),
                    joined, "Disconnect" if joined else "Connect", network.ssid == self.failed[0])

    def choose(self, key: str) -> None:
        network = self.networks.get(key)
        if not network or self.busy:
            return
        self.failed = ("", "")
        if network.active:
            self.disconnect()
        elif network.saved:
            self.begin(network)
            call(self.nm, "ActivateConnection", GLib.Variant("(ooo)", (network.saved, self.device, "/")),
                 lambda reply: reply or self.fail(key, "Could not connect"), 30000)
        elif network.security == "enterprise":
            # These need a certificate or an identity, which the connection editor asks for properly.
            self.services.actions.run(self.action)
        elif network.security in ("", "owe"):
            self.join(network, "")
        else:
            self.asking = key
            self.changed()

    def answer(self, text: str) -> None:
        network = self.networks.get(self.asking)
        if network and lists.password_ok(network.security, text):
            self.asking = ""
            self.join(network, text)

    def begin(self, network: lists.Network) -> int:
        self.busy, self.made, self.failed = network.ssid, "", ("", "")
        self.attempt += 1
        self.queue()
        self.changed()
        GLib.timeout_add_seconds(self.PATIENCE, self.expire, self.attempt)
        return self.attempt

    def expire(self, attempt: int) -> bool:
        if self.busy and attempt == self.attempt:
            self.fail(self.busy, "Could not connect")
            self.finish()
        return False

    def join(self, network: lists.Network, password: str) -> None:
        attempt = self.begin(network)
        settings = {section: {key: GLib.Variant("s", value) for key, value in values.items()}
                    for section, values in lists.wifi_settings(network, password).items()}

        def done(reply: GLib.Variant | None) -> None:
            if not reply:
                self.fail(network.ssid, "Could not connect")
                return
            path = reply.unpack()[0]
            if attempt == self.attempt and self.busy:
                self.made = path
            elif self.failed[0] == network.ssid:
                self.forget(path)

        # Long enough for someone without the right to add networks to type an administrator's password.
        call(self.nm, "AddAndActivateConnection", GLib.Variant("(a{sa{sv}}oo)", (settings, self.device, network.path)),
             done, 120000)

    def disconnect(self) -> None:
        for path, active in self.services.network.active.items():
            if active and prop(active, "Type") == "802-11-wireless":
                call(self.nm, "DeactivateConnection", GLib.Variant("(o)", (path,)), lambda _reply: self.queue())

    def forget(self, path: str) -> None:
        connection = proxy(SYSTEM, NM, path, f"{NM}.Settings.Connection")
        if connection:
            call(connection, "Delete", None, lambda _reply: self.queue())

    def signal(self, _bus, _sender, path: str, iface: str, name: str, params: GLib.Variant) -> None:
        if iface == f"{NM}.Device" and name == "StateChanged" and path == self.device and self.busy:
            new, _old, reason = params.unpack()
            bad = reason in self.BAD_SECRETS
            if new == self.ACTIVATED:
                self.busy = ""
                self.finish()
            elif new == self.FAILED or (new == self.NEED_AUTH and bad and self.made):
                key, made = self.busy, self.made
                self.fail(key, "Wrong password" if bad else "Could not connect")
                if made:
                    self.forget(made)
                    self.asking = key if bad and self.opened else ""
                self.finish()
        self.queue()

    def finish(self) -> None:
        self.made = ""
        self.changed()
        if not self.opened:
            self.signals.stop()


class Bluetooth(Source):
    title, action, key = "Bluetooth", "bluetooth.settings", "bluetooth"
    off, empty = "Bluetooth is off", "No devices found"

    def __init__(self, services) -> None:
        super().__init__(services)
        self.adapter = services.bluetooth.adapter
        self.signals = Signals(BLUEZ, self.queue)
        self.devices: dict[str, lists.Device] = {}
        self.scanning = False

    def on(self) -> bool:
        return bool(self.services.hub.state.get("bluetooth"))

    def turn_on(self) -> None:
        self.services.bluetooth.toggle(True)

    def start(self) -> None:
        self.signals.start()
        self.scan(True)

    def stop(self) -> None:
        self.signals.stop()
        self.scan(False)

    def scan(self, on: bool) -> None:
        if on == self.scanning or (on and not self.on()):
            return
        self.scanning = on
        call(self.adapter, "StartDiscovery" if on else "StopDiscovery")

    def refresh(self) -> None:
        if not self.on():
            self.scanning = False
        elif not self.busy:
            self.scan(True)
        managed(BLUEZ, "/", self.show)

    def show(self, objects: dict) -> None:
        found = lists.bluetooth_devices(objects, self.adapter.get_object_path())
        self.devices = {device.path: device for device in found}
        self.items = [self.item(device) for device in found]
        self.changed()

    def item(self, device: lists.Device) -> Item:
        plain = "Connected" if device.connected else "Saved" if device.paired else "Not paired"
        if device.connected and device.battery is not None:
            plain += f" · {device.battery}%"
        tip = "Disconnect" if device.connected else "Connect" if device.paired else "Pair and connect"
        return Item(device.path, device.kind, device.name, self.note(device.path, plain),
                    device.connected and device.path != self.busy, tip, device.path == self.failed[0])

    def choose(self, key: str) -> None:
        device = self.devices.get(key)
        target = proxy(SYSTEM, BLUEZ, key, "org.bluez.Device1")
        if not device or not target or self.busy:
            return
        self.failed = ("", "")
        if device.connected:
            call(target, "Disconnect", None, lambda _reply: self.queue(), 15000)
            return
        self.busy = key
        # Looking for devices shares the radio and makes a connection slow or fail.
        self.scan(False)
        self.refresh()

        def connected(reply: GLib.Variant | None) -> None:
            if reply is None:
                self.fail(key, "Could not connect")
            else:
                self.busy = ""
                self.queue()

        def paired(reply: GLib.Variant | None) -> None:
            if reply is None:
                self.fail(key, "Could not pair")
                return
            # Trusted devices may reconnect on their own, which is what pairing headphones is for.
            call(target, "org.freedesktop.DBus.Properties.Set",
                 GLib.Variant("(ssv)", ("org.bluez.Device1", "Trusted", GLib.Variant("b", True))))
            call(target, "Connect", None, connected, 30000)

        if device.paired:
            call(target, "Connect", None, connected, 30000)
        else:
            call(target, "Pair", None, paired, 60000)


class Audio(Source):
    action = "audio.settings"

    def __init__(self, services, source: bool) -> None:
        super().__init__(services)
        self.source = source
        self.kind = "source" if source else "sink"
        self.key = "mic" if source else "volume"
        self.title = "Input" if source else "Output"
        self.empty = "No microphones found" if source else "No speakers found"
        self.ports: dict[str, lists.Port] = {}

    def start(self) -> None:
        if self.queue not in self.services.audio.followers:
            self.services.audio.followers.append(self.queue)

    def stop(self) -> None:
        if self.queue in self.services.audio.followers:
            self.services.audio.followers.remove(self.queue)

    def refresh(self) -> None:
        # pactl writes numbers the locale's way, and a decimal comma is not valid JSON.
        pactl = ["env", "LC_NUMERIC=C", "pactl"]
        run([*pactl, f"get-default-{self.kind}"], lambda default: run(
            [*pactl, "-f", "json", "list", f"{self.kind}s"], lambda text: self.show(text, default.strip())))

    def show(self, text: str, default: str) -> None:
        try:
            entries = json.loads(text)
        except ValueError:
            entries = []
        self.ports = {f"{p.device}/{p.port}": p for p in lists.audio_ports(entries, default)}
        self.items = [Item(key, lists.port_glyph(p.kind, self.source), p.title, p.detail, p.active)
                      for key, p in self.ports.items()]
        self.changed()

    def choose(self, key: str) -> None:
        port = self.ports.get(key)
        if not port or port.active:
            return

        def moved(_out: str) -> None:
            if port.port:
                run(["pactl", f"set-{self.kind}-port", port.device, port.port], lambda _out: self.queue())
            else:
                self.queue()

        run(["pactl", f"set-default-{self.kind}", port.device], moved)


def sources(services) -> dict[str, Source]:
    return {source.key: source for source in (Wifi(services), Bluetooth(services), Audio(services, False),
                                              Audio(services, True))}
