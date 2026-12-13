import json
import tempfile
import tomllib
import unittest
from pathlib import Path

from cozy.menu import UP, Menu
from cozy.paths import Paths

ROOT = Path(__file__).resolve().parents[1]


class SettingsMenuTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.paths = Paths(dots=ROOT, config=root / "config", state=root / "state", cache=root / "cache", hypr_config=root / "hypr")
        self.paths.config.mkdir()
        self.paths.user_config.write_text('theme = "tokyonight"\n')
        self.paths.build.mkdir(parents=True)
        (self.paths.build / "actions.json").write_text(json.dumps({"terminal.run": "kitty -e"}))
        self.spawned: list[str] = []

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def menu(self) -> Menu:
        menu = Menu(self.paths)
        menu.spawn = self.spawned.append
        return menu

    def item(self, items, prefix: str):
        return next(i for i in items if i.label.startswith(prefix))

    def test_cozy_management_sits_under_settings_but_stays_reachable(self) -> None:
        menu = self.menu()
        self.assertNotIn("Modules", [i.label for i in menu.root()])
        self.assertIn("Modules", [i.label for i in self.item(menu.settings(), "Cozyland").children()])
        self.assertIn("modules", menu.sections())

    def power(self):
        return self.item(self.menu().settings(), "Power and screen").children()

    def test_lock_time_sets_dim_and_screen_off_too(self) -> None:
        lock = self.item(self.power(), "Lock screen after")
        self.assertIs(self.item(lock.children(), "10 min").run(), UP)
        options = tomllib.loads(self.paths.user_config.read_text())["components"]["idle"]["options"]
        self.assertEqual(options, {"dim": 300, "lock": 600, "screen_off": 630})
        self.assertTrue(self.spawned[-1].endswith("apply"))
        self.assertIn("10 min", self.item(self.power(), "Lock screen after").label)

    def test_never_turns_the_listeners_off(self) -> None:
        self.item(self.item(self.power(), "Lock screen after").children(), "never").run()
        options = tomllib.loads(self.paths.user_config.read_text())["components"]["idle"]["options"]
        self.assertEqual(options, {"dim": 0, "lock": 0, "screen_off": 0})

    def test_update_entry_shows_the_cached_count(self) -> None:
        from cozy import updates

        if not updates.available():
            self.skipTest("checkupdates not installed")
        self.paths.cache.mkdir(parents=True)
        (self.paths.cache / "updates").write_text("12\n")
        self.assertEqual(self.item(self.menu().settings(), "Update system packages").label, "Update system packages (12)")
        self.assertEqual(self.spawned, [])
        (self.paths.cache / "updates").write_text("0\n")
        self.assertIn("(up to date)", self.item(self.menu().settings(), "Update system packages").label)

    def test_a_stale_count_is_refreshed_in_the_background(self) -> None:
        from cozy import updates

        if not updates.available():
            self.skipTest("checkupdates not installed")
        self.item(self.menu().settings(), "Update system packages")
        self.assertTrue(any("updates" in s and "--refresh" in s for s in self.spawned))


if __name__ == "__main__":
    unittest.main()
