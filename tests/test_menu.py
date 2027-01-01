import json
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from cozy import stills
from cozy.menu import UP, Item, Menu
from cozy.paths import Paths

ROOT = Path(__file__).resolve().parents[1]


class WallpaperMenuTest(unittest.TestCase):
    def test_more_are_offered_only_for_a_shipped_theme_with_one_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = Paths(dots=ROOT, config=root / "config", state=root / "state", cache=root / "cache", hypr_config=root / "hypr")
            for theme, count, offered in (("tokyonight", 1, True), ("tokyonight", 2, False), ("my-own", 1, False)):
                images = [root / f"{n}.png" for n in range(count)]
                with (patch("cozy.menu.load_actions", return_value={}), patch("cozy.menu.wallpaper.images", return_value=images),
                      patch("cozy.menu.stills.thumb", side_effect=lambda path, _cache: path),
                      patch("cozy.menu.load_user_config") as config):
                    config.return_value.theme = theme
                    labels = [item.label for item in Menu(paths).wallpapers()]
                self.assertEqual("Download more" in labels, offered, (theme, count))


class PagingTest(unittest.TestCase):
    def command(self, count: int, grid: bool) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "grid.rasi").write_text("listview {\n\tcolumns: 3;\n\tlines: 2;\n}\n")
            paths = Paths(dots=ROOT, config=root, state=root, cache=root, hypr_config=root)
            actions = {"launcher.dmenu": "rofi -dmenu", "launcher.grid": f"rofi -dmenu -theme {root}/grid.rasi"}
            with patch("cozy.menu.load_actions", return_value=actions), patch("cozy.menu.subprocess.run") as run:
                run.return_value.returncode = 1
                Menu(paths).choose([Item(str(n)) for n in range(count)], "", grid=grid)
                return run.call_args[0][0][2]

    def test_arrows_come_with_the_second_page(self) -> None:
        for count, grid, paged in ((6, True, False), (7, True, True), (12, False, False), (13, False, True)):
            self.assertEqual("button-next" in self.command(count, grid), paged, (count, grid))


class ThumbTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_any_shape_becomes_a_small_wide_picture_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "tall.png"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=900x1200", "-frames:v", "1", str(source)], check=True)
            made = stills.thumb(source, Path(tmp) / "cache")
            shape = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(made)],
                                   capture_output=True, text=True).stdout.strip()
            self.assertEqual(shape, "640,360")
            before = made.stat().st_mtime_ns
            self.assertEqual(stills.thumb(source, Path(tmp) / "cache").stat().st_mtime_ns, before)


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
        label = self.item(self.menu().settings(), "Update system packages").label
        self.assertTrue(any("updates" in s and "--refresh" in s for s in self.spawned))
        self.assertEqual(label, "Update system packages", "no count before a check has succeeded")

    def test_a_day_old_count_is_not_shown(self) -> None:
        import os
        import time

        from cozy import updates

        if not updates.available():
            self.skipTest("checkupdates not installed")
        self.paths.cache.mkdir(parents=True)
        cache = self.paths.cache / "updates"
        cache.write_text("0\n")
        old = time.time() - updates.SHOW_AGE - 60
        os.utime(cache, (old, old))
        self.assertEqual(self.item(self.menu().settings(), "Update system packages").label, "Update system packages")

    def test_a_failed_check_writes_nothing(self) -> None:
        import subprocess
        from unittest import mock

        from cozy import updates

        failed = subprocess.CompletedProcess(["checkupdates"], 1, "", "==> ERROR: Cannot fetch updates")
        with mock.patch("cozy.updates.subprocess.run", return_value=failed):
            self.assertIsNone(updates.refresh(self.paths))
        self.assertFalse((self.paths.cache / "updates").exists())

    def test_emoji_show_only_the_glyph_and_search_by_name(self) -> None:
        from cozy.menu import EMOJI

        if not EMOJI.exists():
            self.skipTest("rofi-emoji not installed")
        items = self.menu().emoji()
        grin = next(i for i in items if i.meta.startswith("grinning face "))
        self.assertEqual(grin.label, "\U0001f600")
        self.assertNotIn("Smileys", grin.meta)
        self.assertFalse(any("skin tone" in i.meta for i in items))
        self.assertEqual(len({i.meta for i in items}), len(items))


if __name__ == "__main__":
    unittest.main()
