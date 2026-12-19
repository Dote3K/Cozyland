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
spec = importlib.util.spec_from_file_location("cc_system", APP / "system.py")
system = importlib.util.module_from_spec(spec)
# A __pycache__ beside the app would land in the dots and trip the no-hex-literal scan.
sys.dont_write_bytecode, saved = True, sys.dont_write_bytecode
spec.loader.exec_module(system)
sys.dont_write_bytecode = saved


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
