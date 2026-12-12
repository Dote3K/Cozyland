import re
import subprocess
from dataclasses import dataclass

FIELD = re.compile(r"(?<!\\):")


@dataclass
class Network:
    ssid: str
    signal: int
    secure: bool
    active: bool
    known: bool


def _nmcli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["nmcli", *args], capture_output=True, text=True)


def _fields(line: str) -> list[str]:
    # Terse output escapes ':' inside values as '\:'.
    return [part.replace("\\:", ":").replace("\\\\", "\\") for part in FIELD.split(line)]


def enabled() -> bool:
    return _nmcli("radio", "wifi").stdout.strip() == "enabled"


def set_enabled(on: bool) -> None:
    _nmcli("radio", "wifi", "on" if on else "off")


def known() -> set[str]:
    out = _nmcli("-t", "-f", "NAME,TYPE", "connection", "show").stdout
    return {f[0] for f in map(_fields, out.splitlines()) if len(f) == 2 and f[1] == "802-11-wireless"}


def networks(rescan: bool = False) -> list[Network]:
    out = _nmcli("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                 "--rescan", "yes" if rescan else "auto").stdout
    saved = known()
    best: dict[str, Network] = {}
    for fields in map(_fields, out.splitlines()):
        if len(fields) != 4 or not fields[1]:
            continue
        in_use, ssid, signal, security = fields
        net = Network(ssid, int(signal or 0), security not in ("", "--"), in_use == "*", ssid in saved)
        current = best.get(ssid)
        # Several access points can share one name: keep the strongest, but never lose the active flag.
        if current is None or net.active or (net.signal > current.signal and not current.active):
            best[ssid] = net
    return sorted(best.values(), key=lambda n: (not n.active, -n.signal))


def connect(net: Network, password: str | None = None) -> tuple[bool, str]:
    if net.known and password is None:
        result = _nmcli("connection", "up", "id", net.ssid)
    else:
        args = ["device", "wifi", "connect", net.ssid]
        if password:
            args += ["password", password]
        result = _nmcli(*args)
    message = (result.stdout or result.stderr).strip().splitlines()
    return result.returncode == 0, message[-1] if message else ""


def disconnect(net: Network) -> None:
    _nmcli("connection", "down", "id", net.ssid)


def forget(net: Network) -> None:
    _nmcli("connection", "delete", "id", net.ssid)
