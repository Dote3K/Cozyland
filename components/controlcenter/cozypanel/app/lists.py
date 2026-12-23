# Turns what NetworkManager, BlueZ and PipeWire report into rows for a page. No I/O, so it can be tested alone.
from dataclasses import dataclass

NM = "org.freedesktop.NetworkManager"
PSK, EAP, SAE, OWE = 0x100, 0x200, 0x400, 0x800 | 0x1000
PRIVACY = 0x1


@dataclass(frozen=True)
class Item:
    key: str
    glyph: str
    title: str
    detail: str = ""
    active: bool = False
    tip: str = ""
    failed: bool = False


@dataclass(frozen=True)
class Network:
    ssid: str
    strength: int
    security: str
    path: str
    saved: str = ""
    active: bool = False


def security(ap: dict) -> str:
    flags = ap.get("WpaFlags", 0) | ap.get("RsnFlags", 0)
    # Networks offering several kinds are joined with the one every card supports; NetworkManager still upgrades it.
    if flags & PSK:
        return "wpa-psk"
    if flags & SAE:
        return "sae"
    if flags & EAP:
        return "enterprise"
    if flags & OWE:
        return "owe"
    return "wep" if ap.get("Flags", 0) & PRIVACY else ""


def bars(strength: int) -> int:
    return 4 if strength >= 75 else 3 if strength >= 50 else 2 if strength >= 25 else 1


def wifi_device(objects: dict) -> str:
    return next((path for path, ifaces in sorted(objects.items()) if f"{NM}.Device.Wireless" in ifaces), "")


def networks(objects: dict, device: str, saved: dict[str, str]) -> list[Network]:
    radio = objects.get(device, {}).get(f"{NM}.Device.Wireless", {})
    current, best = radio.get("ActiveAccessPoint", "/"), {}
    for path in radio.get("AccessPoints", []):
        ap = objects.get(path, {}).get(f"{NM}.AccessPoint")
        ssid = bytes(ap.get("Ssid", [])).decode(errors="replace").strip("\0") if ap else ""
        if not ssid:
            continue
        found = Network(ssid, ap.get("Strength", 0), security(ap), path, saved.get(ssid, ""), path == current)
        # One row per name: a house with three access points is still one network.
        if ssid not in best or (found.active, found.strength) > (best[ssid].active, best[ssid].strength):
            best[ssid] = found
    # Sorted by bars rather than raw strength, which wobbles and would keep the rows jumping.
    return sorted(best.values(), key=lambda n: (not n.active, not n.saved, -bars(n.strength), n.ssid.lower()))


def wifi_settings(network: Network, password: str) -> dict[str, dict[str, str]]:
    if network.security in ("", "owe"):
        return {}
    if network.security == "wep":
        return {"802-11-wireless-security": {"key-mgmt": "none", "wep-key0": password}}
    return {"802-11-wireless-security": {"key-mgmt": network.security, "psk": password}}


def password_ok(kind: str, password: str) -> bool:
    return len(password) >= 8 if kind == "wpa-psk" else bool(password)


@dataclass(frozen=True)
class Device:
    path: str
    name: str
    kind: str
    paired: bool
    connected: bool
    battery: int | None = None


KINDS = (("headset", "headphones"), ("headphone", "headphones"), ("audio", "speaker"), ("phone", "phone"),
         ("keyboard", "keyboard"), ("mouse", "mouse"), ("tablet", "mouse"), ("gaming", "gaming"),
         ("computer", "laptop"), ("video", "monitor"))


def device_glyph(name: str) -> str:
    return next((glyph for word, glyph in KINDS if word in name), "bluetooth")


def bluetooth_devices(objects: dict, adapter: str) -> list[Device]:
    found = []
    for path, ifaces in objects.items():
        device = ifaces.get("org.bluez.Device1")
        if not device or device.get("Adapter") != adapter:
            continue
        paired, connected = device.get("Paired", False), device.get("Connected", False)
        # Strangers that send only an address are noise: nobody can tell which one is theirs.
        if not (paired or connected or device.get("Name")) or device.get("Blocked"):
            continue
        battery = ifaces.get("org.bluez.Battery1", {}).get("Percentage")
        found.append(Device(path, device.get("Alias") or device.get("Name") or device.get("Address", ""),
                            device_glyph(device.get("Icon", "")), paired, connected, battery))
    return sorted(found, key=lambda d: (not d.connected, not d.paired, d.name.lower()))


@dataclass(frozen=True)
class Port:
    device: str
    port: str
    title: str
    detail: str
    kind: str
    active: bool


def audio_ports(entries: list[dict], default: str) -> list[Port]:
    found = []
    for entry in entries:
        # A monitor records what another output plays; as a microphone choice it only confuses.
        if entry["name"].endswith(".monitor"):
            continue
        name = entry.get("description") or entry["name"]
        ports = [p for p in entry.get("ports", []) if p.get("availability") != "not available"]
        current = entry.get("active_port")
        chosen = entry["name"] == default
        if not ports:
            found.append(Port(entry["name"], "", name, "", name.lower(), chosen))
        for port in ports:
            title = port.get("description") or name
            found.append(Port(entry["name"], port["name"], title, name, port.get("type", title).lower(),
                              chosen and port["name"] == current))
    return found


def port_glyph(kind: str, source: bool) -> str:
    if "head" in kind:
        return "headphones"
    if "hdmi" in kind or "displayport" in kind or "tv" in kind:
        return "monitor"
    if "bluetooth" in kind:
        return "bluetooth"
    return "mic" if source else "speaker"
