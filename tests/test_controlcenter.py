import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cozy.apply import plan, render
from cozy.paths import Paths

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "components" / "controlcenter" / "cozypanel" / "app"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"cc_{name}", APP / f"{name}.py")
    module = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    # A __pycache__ beside the app would land in the dots and trip the no-hex-literal scan.
    sys.dont_write_bytecode, saved = True, sys.dont_write_bytecode
    spec.loader.exec_module(module)
    sys.dont_write_bytecode = saved
    return module


system = load("system")
lists = load("lists")


class SystemParsingTest(unittest.TestCase):
    def test_wpctl(self) -> None:
        self.assertEqual(system.parse_wpctl("Volume: 0.62\n"), (62, False))
        self.assertEqual(system.parse_wpctl("Volume: 0.35 [MUTED]\n"), (35, True))
        self.assertIsNone(system.parse_wpctl(""))

    def test_brightness_never_goes_black(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp)
            (device / "brightness").write_text("128\n")
            (device / "max_brightness").write_text("255\n")
            self.assertEqual(system.brightness(device), 50)
            self.assertEqual(system.brightness_raw(device, 0), 3)
            self.assertEqual(system.brightness_raw(device, 100), 255)

    def test_avatar_follows_sddm_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            faces, home, icons = root / "faces", root / "home", root / "icons"
            for d in (faces, home, icons):
                d.mkdir()
            self.assertIsNone(system.avatar("", "me", faces, home, icons))
            (faces / ".face.icon").write_bytes(b"x")
            self.assertEqual(system.avatar(str(home / ".face"), "me", faces, home, icons), str(faces / ".face.icon"))
            (home / ".face.icon").write_bytes(b"x")
            self.assertEqual(system.avatar("", "me", faces, home, icons), str(home / ".face.icon"))
            (icons / "me").write_bytes(b"x")
            self.assertEqual(system.avatar("", "me", faces, home, icons), str(icons / "me"))
            icon = root / "accounts-icon"
            icon.write_bytes(b"x")
            self.assertEqual(system.avatar(str(icon), "me", faces, home, icons), str(icon))

    def test_modes_and_clock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.toml"
            self.assertEqual(system.modes(state), {})
            state.write_text("[modes]\nnightlight = true\n")
            self.assertEqual(system.modes(state), {"nightlight": True})
        self.assertEqual(system.clock(92_000_000), "1:32")
        self.assertEqual(system.clock(3_723_000_000), "1:02:03")

    def test_cpu_and_memory(self) -> None:
        before = system.cpu_times("cpu  100 0 100 800 0 0 0 0 0 0\n")
        after = system.cpu_times("cpu  150 0 150 900 0 0 0 0 0 0\n")
        self.assertEqual(system.cpu_percent(before, after), 50)
        self.assertEqual(system.cpu_percent(after, after), 0)
        self.assertEqual(system.memory_percent("MemTotal: 1000 kB\nMemFree: 100 kB\nMemAvailable: 250 kB\n"), 75)

    def test_uptime(self) -> None:
        self.assertEqual(system.uptime("59.0 1.0"), "up 0m")
        self.assertEqual(system.uptime("3700.5 1.0"), "up 1h 1m")
        self.assertEqual(system.uptime("90000 1.0"), "up 1d 1h")

    def test_battery_absent_on_desktops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(system.battery(Path(tmp)))
            bat = Path(tmp) / "BAT0"
            bat.mkdir()
            (bat / "capacity").write_text("86\n")
            (bat / "status").write_text("Charging\n")
            self.assertEqual(system.battery(Path(tmp)), (86, "Charging"))

    def test_battery_note_shows_time_left(self) -> None:
        self.assertEqual(system.battery_note("Discharging", 11520, 0), "3h 12m")
        self.assertEqual(system.battery_note("Discharging", 2700, 0), "45m")
        self.assertEqual(system.battery_note("Charging", 0, 3900), "1h 5m")
        self.assertEqual(system.battery_note("Charging", 0, 0), "")
        self.assertEqual(system.battery_note("Full", 0, 0), "")
        self.assertEqual(system.battery_glyph("Charging"), "battery_charging")
        self.assertEqual(system.battery_glyph("Not charging"), "plugged")
        self.assertEqual(system.battery_glyph("Discharging"), "battery_full")

    def test_drain_estimates_from_the_charge_drop(self) -> None:
        drain = system.Drain()
        drain.add(0, "Discharging", 3125000)
        drain.add(30, "Discharging", 3115000)
        self.assertEqual(drain.seconds_left(), 0)
        drain.add(74, "Discharging", 3104000)
        self.assertEqual(drain.seconds_left(), 10938)
        drain.add(100, "Charging", 3110000)
        self.assertEqual(drain.seconds_left(), 0)

    def test_drain_forgets_old_samples(self) -> None:
        drain = system.Drain()
        for minute in range(30):
            drain.add(minute * 60, "Discharging", 3000000 - minute * (6000 if minute < 20 else 12000))
        self.assertLessEqual(drain.samples[-1][0] - drain.samples[0][0], drain.WINDOW + 60)

    def test_weather_from_open_meteo(self) -> None:
        data = {
            "current": {"temperature_2m": 18.4, "apparent_temperature": 16.6, "relative_humidity_2m": 72,
                        "weather_code": 2, "is_day": 1},
            "daily": {"temperature_2m_max": [23.2], "temperature_2m_min": [14.8]},
        }
        day = system.weather(data, "Hanoi")
        self.assertEqual((day["kind"], day["temp"], day["feels"], day["high"], day["low"], day["summary"]),
                         ("partly", "18°", "17°", "23°", "15°", "Partly cloudy"))
        data["current"]["is_day"] = 0
        self.assertEqual(system.weather(data, "Hanoi")["kind"], "partly_night")
        data["current"]["weather_code"] = 65
        self.assertEqual(system.weather(data, "Hanoi")["kind"], "pouring")
        self.assertIsNone(system.weather({}, "Hanoi"))

    def test_weather_hours_are_optional(self) -> None:
        data = {"current": {"temperature_2m": 18, "apparent_temperature": 18, "relative_humidity_2m": 70, "weather_code": 0},
                "daily": {"temperature_2m_max": [23], "temperature_2m_min": [15]}}
        self.assertEqual(system.weather(data, "")["hours"], [])
        data["hourly"] = {"time": ["2026-12-13T21:00", "2026-12-13T22:00"], "temperature_2m": [17.6, None]}
        self.assertEqual(system.weather(data, "")["hours"], [("21", 18)])

    def test_place_labels(self) -> None:
        found = system.places({"results": [
            {"name": "Hanoi", "admin1": "Hanoi", "country": "Vietnam", "latitude": 21.02, "longitude": 105.84},
            {"name": "Hanoi", "admin1": "Hanoi", "country": "Vietnam", "latitude": 21.0, "longitude": 105.8},
            {"name": "Broken"},
        ]})
        self.assertEqual(found, [{"name": "Hanoi", "label": "Hanoi, Vietnam", "latitude": 21.02, "longitude": 105.84}])
        self.assertEqual(system.places({}), [])

    def test_player_choice(self) -> None:
        choose = system.choose_player
        # Following whoever started playing last when nothing is picked.
        self.assertEqual(choose([("a", True), ("b", True)], None, False, ["b", "a"]), ("b", None, False))
        self.assertEqual(choose([("a", False), ("b", False)], None, False, ["b"]), ("b", None, False))
        # A picked paused player stays, so it can be resumed while another plays.
        self.assertEqual(choose([("a", False), ("b", True)], "a", False, ["b"]), ("a", "a", False))
        self.assertEqual(choose([("a", True), ("b", True)], "a", False, ["b", "a"]), ("a", "a", True))
        # Once it stops after playing, control falls back to the one still playing.
        self.assertEqual(choose([("a", False), ("b", True)], "a", True, ["a", "b"]), ("b", None, False))
        # With nothing else playing it keeps control.
        self.assertEqual(choose([("a", False), ("b", False)], "a", True, ["a"]), ("a", "a", True))
        # A picked player that went away gives control back too.
        self.assertEqual(choose([("b", False)], "a", True, ["b"]), ("b", None, False))
        self.assertEqual(choose([], "a", True, []), (None, None, False))

    def test_profiles_cycle(self) -> None:
        names = ["power-saver", "balanced", "performance"]
        self.assertEqual(system.next_profile("performance", names), "power-saver")
        self.assertEqual(system.next_profile("unknown", names), "power-saver")


class DeviceListTest(unittest.TestCase):
    NM = "org.freedesktop.NetworkManager"

    def networks(self, *points: tuple[str, int, int], active: int = -1, saved: dict | None = None) -> list:
        objects = {f"/ap/{i}": {f"{self.NM}.AccessPoint": {"Ssid": list(name.encode()), "Strength": strength,
                                                           "Flags": 1 if flags else 0, "RsnFlags": flags}}
                   for i, (name, strength, flags) in enumerate(points)}
        objects["/dev"] = {f"{self.NM}.Device.Wireless": {
            "AccessPoints": [f"/ap/{i}" for i in range(len(points))], "ActiveAccessPoint": f"/ap/{active}"}}
        return lists.networks(objects, lists.wifi_device(objects), saved or {})

    def test_networks_show_once_with_the_joined_one_first(self) -> None:
        found = self.networks(("Home", 90, 0x100), ("Home", 30, 0x100), ("", 99, 0), ("Cafe", 80, 0), ("Work", 20, 0x100),
                              active=1, saved={"Work": "/saved/1"})
        self.assertEqual([(n.ssid, n.strength, n.active) for n in found],
                         [("Home", 30, True), ("Work", 20, False), ("Cafe", 80, False)])

    def test_order_ignores_small_changes_in_strength(self) -> None:
        first = [n.ssid for n in self.networks(("A", 55, 0), ("B", 60, 0))]
        self.assertEqual(first, [n.ssid for n in self.networks(("A", 60, 0), ("B", 55, 0))])

    def test_security_kinds(self) -> None:
        kinds = [lists.security({"Flags": 1, "RsnFlags": flags}) for flags in (0x500, 0x400, 0x200, 0x800, 0)]
        self.assertEqual(kinds, ["wpa-psk", "sae", "enterprise", "owe", "wep"])
        self.assertEqual(lists.security({}), "")

    def test_passwords_go_where_networkmanager_expects_them(self) -> None:
        secret = {n.security: lists.wifi_settings(n, "12345678") for n in
                  self.networks(("a", 1, 0x100), ("b", 1, 0x400), ("c", 1, 0))}
        self.assertEqual(secret["wpa-psk"]["802-11-wireless-security"], {"key-mgmt": "wpa-psk", "psk": "12345678"})
        self.assertEqual(secret["sae"]["802-11-wireless-security"]["key-mgmt"], "sae")
        self.assertEqual(secret[""], {})
        self.assertFalse(lists.password_ok("wpa-psk", "short"))
        self.assertTrue(lists.password_ok("sae", "short"))

    def test_bluetooth_hides_nameless_strangers(self) -> None:
        def device(**values) -> dict:
            return {"org.bluez.Device1": {"Adapter": "/hci0", "Alias": values.get("Name", "AA-BB"), **values}}

        objects = {"/1": device(Name="Phone", Icon="phone"), "/2": device(), "/3": device(Name="Mouse", Paired=True),
                   "/4": {**device(Name="Buds", Paired=True, Connected=True, Icon="audio-headset"),
                          "org.bluez.Battery1": {"Percentage": 70}},
                   "/5": {"org.bluez.Device1": {"Adapter": "/hci1", "Name": "Other", "Alias": "Other"}}}
        found = lists.bluetooth_devices(objects, "/hci0")
        self.assertEqual([(d.name, d.kind, d.battery) for d in found],
                         [("Buds", "headphones", 70), ("Mouse", "bluetooth", None), ("Phone", "phone", None)])

    def test_audio_ports_skip_monitors_and_unplugged_jacks(self) -> None:
        ports = [{"name": "spk", "description": "Speakers", "type": "Speaker", "availability": "availability unknown"},
                 {"name": "hp", "description": "Headphones", "type": "Headphones", "availability": "not available"}]
        found = lists.audio_ports([{"name": "card", "description": "Card", "ports": ports, "active_port": "spk"},
                                   {"name": "card.monitor", "description": "Monitor of Card", "ports": []},
                                   {"name": "virtual", "description": "Virtual", "ports": [], "active_port": None}], "card")
        self.assertEqual([(p.title, p.detail, p.active) for p in found], [("Speakers", "Card", True), ("Virtual", "", False)])
        self.assertEqual([lists.port_glyph(p.kind, False) for p in found], ["speaker", "speaker"])


class PopupPlacementTest(unittest.TestCase):
    def build(self, bar: str, position: str = "top") -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        paths = Paths(dots=ROOT, config=root / "config", state=root / "state", cache=root / "cache",
                      hypr_config=root / "hypr")
        paths.config.mkdir()
        paths.user_config.write_text(f'[components.bar]\nstyle = "{bar}"\noptions = {{ position = "{position}" }}\n')
        with mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": ""}):
            return render(paths, plan(paths, check_packages=lambda names: set()))

    def popup(self, bar: str, position: str = "top") -> tuple[str, str]:
        config = json.loads((self.build(bar, position) / "cozypanel" / "config.json").read_text())
        return config["popup"], config["bar_side"]

    def test_the_bar_says_where_its_button_is(self) -> None:
        for bar, where in (("islands", "end"), ("vertical", "end"), ("capsule", "center")):
            config = json.loads((self.build(bar) / "cozypanel" / "config.json").read_text())
            self.assertEqual(config["bar_button"], where)

    def test_panel_centers_on_the_button_but_stays_on_screen(self) -> None:
        self.assertEqual(system.beside(1000, 1536, 300, 8), (True, 386))
        self.assertEqual(system.beside(1500, 1536, 300, 8), (True, 8))
        self.assertEqual(system.beside(300, 1536, 300, 8), (False, 150))
        self.assertEqual(system.beside(20, 1536, 300, 8), (False, 8))

    def test_only_a_cursor_over_the_bar_moves_the_panel(self) -> None:
        monitor = {"name": "A", "x": 100, "y": 50}
        layers = {"A": {"levels": {"2": [{"namespace": "waybar", "x": 100, "y": 54, "w": 800, "h": 30}]}}}
        self.assertEqual(system.bar_spot({"x": 850, "y": 60}, layers, monitor), (750, 10))
        self.assertIsNone(system.bar_spot({"x": 850, "y": 300}, layers, monitor))
        self.assertIsNone(system.bar_spot({"x": 850, "y": 60}, layers, {**monitor, "name": "B"}))

    def test_tile_grids_fill_their_rectangle_once(self) -> None:
        source = "".join((APP / f"{name}.py").read_text() for name in ("cards", "tiles"))
        for path in (APP.parent / "styles").glob("*/layout.json"):
            layout = json.loads(path.read_text())
            taken = []
            for spec in layout.get("grid", []):
                x, y, w, h = spec["at"]
                taken += [(i, j) for i in range(x, x + w) for j in range(y, y + h)]
                self.assertIn(f'name = "{spec["card"]}"', source, path.parent.name)
            self.assertEqual(len(taken), len(set(taken)), path.parent.name)
            if taken:
                across, down = (max(cell[i] for cell in taken) + 1 for i in (0, 1))
                self.assertEqual(len(taken), across * down, path.parent.name)

    def test_an_early_press_cannot_kill_the_panel(self) -> None:
        self.assertIn("--block-signal=USR1 --block-signal=USR2", (APP.parent / "impl.toml").read_text())
        main = (APP / "main.py").read_text()
        self.assertLess(main.index("SIG_BLOCK"), main.index("import gi"))
        self.assertLess(main.index("signal.SIGUSR2, panel.close_from_outside"), main.index("SIG_UNBLOCK"))

    def test_covers_are_not_subclassed(self) -> None:
        # PyGObject would hand the subclass's do_snapshot to every cover, and none of them would draw.
        for path in APP.glob("*.py"):
            self.assertNotIn("(Cover)", "".join(line for line in path.read_text().splitlines() if line.startswith("class ")))

    def test_every_popup_registers_a_close_command(self) -> None:
        resolved = (self.build("minimal") / "resolved.lua").read_text()
        for namespace, close in (("rofi", "pkill -x rofi"), ("swaync-control-center", "swaync-client -cp"),
                                 ("logout_dialog", "pkill -x wlogout"), ("cozy-controlcenter", "kill-whom=main -s USR2")):
            self.assertIn(f'"{namespace}"', resolved)
            self.assertIn(close, resolved)

    def test_wide_layouts_may_insist_on_the_center(self) -> None:
        layout = json.loads((APP.parent / "styles" / "dashboard" / "layout.json").read_text())
        self.assertEqual(layout["placement"], "edge")

    def test_panel_follows_the_bar(self) -> None:
        self.assertEqual(self.popup("minimal"), ("top", "top"))
        self.assertEqual(self.popup("minimal", "bottom"), ("bottom", "bottom"))
        self.assertEqual(self.popup("taskbar"), ("bottom", "bottom"))
        self.assertEqual(self.popup("vertical"), ("left", "left"))
        self.assertEqual(self.popup("islands"), ("center", "top"))
        self.assertEqual(self.popup("capsule"), ("center", "bottom"))
