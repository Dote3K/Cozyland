import json
import tempfile
import unittest
from pathlib import Path

from cozy.inject import MARKER, apply_all, ensure_copy, ensure_line, ensure_link, ensure_settings
from cozy.paths import Paths


class InjectTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.file = self.root / "kitty" / "kitty.conf"
        self.touched = self.root / "touched.toml"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_creates_missing_file(self) -> None:
        self.assertTrue(ensure_line(self.file, "include a", self.touched))
        self.assertEqual(self.file.read_text(), f"{MARKER}\ninclude a\n")
        self.assertIn(str(self.file), self.touched.read_text())

    def test_prepends_with_backup_then_is_idempotent(self) -> None:
        self.file.parent.mkdir()
        self.file.write_text("font_size 14\n")
        self.assertTrue(ensure_line(self.file, "include a", self.touched))
        self.assertFalse(ensure_line(self.file, "include a", self.touched))
        self.assertEqual(self.file.read_text().splitlines(), [MARKER, "include a", "", "font_size 14"])
        (backup,) = self.file.parent.glob("kitty.conf.bak.*")
        self.assertEqual(backup.read_text(), "font_size 14\n")

    def test_updates_existing_marker_line(self) -> None:
        ensure_line(self.file, "include a", self.touched)
        ensure_line(self.file, "include b", self.touched)
        self.assertEqual(self.file.read_text(), f"{MARKER}\ninclude b\n")


    def test_replaces_a_setting_in_place(self) -> None:
        self.file.parent.mkdir()
        self.file.write_text('a = 1\ncolor_theme = "Default"\nb = 2\n')
        self.assertTrue(ensure_line(self.file, 'color_theme = "cozy"', self.touched, replaces=r"color_theme\s*="))
        self.assertEqual(self.file.read_text().splitlines(), ["a = 1", MARKER, 'color_theme = "cozy"', "b = 2"])
        self.assertFalse(ensure_line(self.file, 'color_theme = "cozy"', self.touched, replaces=r"color_theme\s*="))
        # An app rewriting its config loses the marker but keeps cozy's value: nothing to do, no new backup.
        self.file.write_text('a = 1\ncolor_theme = "cozy"\n')
        self.assertFalse(ensure_line(self.file, 'color_theme = "cozy"', self.touched, replaces=r"color_theme\s*="))
        self.assertEqual(len(list(self.file.parent.glob("kitty.conf.bak.*"))), 1)

    def test_custom_comment_marker(self) -> None:
        ensure_line(self.file, '@import url("a.css");', self.touched, "/* cozy */")
        ensure_line(self.file, '@import url("b.css");', self.touched, "/* cozy */")
        self.assertEqual(self.file.read_text(), '/* cozy */\n@import url("b.css");\n')


class LinkTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.touched = self.root / "touched.toml"
        self.source = self.root / "build" / "app.conf"
        self.source.parent.mkdir()
        self.source.write_text("themed\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_links_missing_file_then_is_idempotent(self) -> None:
        file = self.root / "app" / "app.conf"
        self.assertTrue(ensure_link(file, self.source, self.touched))
        self.assertEqual(file.read_text(), "themed\n")
        self.assertFalse(ensure_link(file, self.source, self.touched))
        self.assertIn(str(file), self.touched.read_text())

    def test_backs_up_a_user_file_before_linking(self) -> None:
        file = self.root / "app.conf"
        file.write_text("mine\n")
        self.assertTrue(ensure_link(file, self.source, self.touched))
        backups = list(self.root.glob("app.conf.bak.*"))
        self.assertEqual([b.read_text() for b in backups], ["mine\n"])
        self.assertIn(str(backups[0]), self.touched.read_text())


class CopyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.touched = self.root / "touched.toml"
        self.source = self.root / "theme.json"
        self.file = self.root / "zed" / "cozyland.json"

    def test_follows_the_build_and_backs_up_once(self) -> None:
        self.file.parent.mkdir()
        self.file.write_text("mine")
        self.source.write_text("one")
        self.assertTrue(ensure_copy(self.file, self.source, self.touched))
        self.assertFalse(ensure_copy(self.file, self.source, self.touched))
        self.source.write_text("two")
        self.assertTrue(ensure_copy(self.file, self.source, self.touched))
        self.assertEqual(self.file.read_text(), "two")
        (backup,) = self.file.parent.glob("*.bak.*")
        self.assertEqual(backup.read_text(), "mine")

    def test_settings_are_set_once_and_then_left_alone(self) -> None:
        self.file.parent.mkdir()
        self.file.write_text('// notes\n{\n  "a": [1, 2], // keep\n  "theme": {\n    "mode": "system",\n  },\n}\n')
        self.assertTrue(ensure_settings(self.file, {"theme": "cozyland", "b.c": True}, self.touched))
        self.assertEqual(
            self.file.read_text(),
            '// notes\n{\n  "b.c": true,\n  "a": [1, 2], // keep\n  "theme": "cozyland",\n}\n',
        )
        self.file.write_text('{"theme": "mine"}')
        self.assertFalse(ensure_settings(self.file, {"theme": "cozyland"}, self.touched))
        self.assertEqual(self.file.read_text(), '{"theme": "mine"}')

    def test_settings_create_a_missing_file(self) -> None:
        self.assertTrue(ensure_settings(self.file, {"a": True, "b": "x"}, self.touched))
        self.assertEqual(json.loads(self.file.read_text()), {"a": True, "b": "x"})

    def test_settings_skip_a_file_that_is_not_an_object(self) -> None:
        self.file.parent.mkdir()
        self.file.write_text("[]")
        self.assertFalse(ensure_settings(self.file, {"a": 1}, self.touched))
        self.assertEqual(self.file.read_text(), "[]")

    def test_profiles_are_found_by_a_file_they_hold(self) -> None:
        paths = Paths(dots=self.root, config=self.root / "c", state=self.root / "s", cache=self.root / "k", hypr_config=self.root / "h")
        for name in ("a b.Default (release)", "other"):
            (self.root / "zen" / name).mkdir(parents=True)
        (self.root / "zen" / "a b.Default (release)" / "prefs.js").touch()
        spec = {"profiles": f"{self.root}/zen/*/prefs.js", "file": "chrome/userChrome.css", "line": "x", "comment": "/* {} */"}
        self.assertEqual(len(apply_all(paths, [spec])), 1)
        self.assertEqual(apply_all(paths, [spec]), [])
        self.assertTrue((self.root / "zen" / "a b.Default (release)" / "chrome" / "userChrome.css").exists())
        self.assertFalse((self.root / "zen" / "other" / "chrome").exists())


if __name__ == "__main__":
    unittest.main()
