import tempfile
import unittest
from pathlib import Path

from cozy.inject import MARKER, ensure_line, ensure_link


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


if __name__ == "__main__":
    unittest.main()
