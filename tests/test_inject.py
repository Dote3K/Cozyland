import tempfile
import unittest
from pathlib import Path

from cozy.inject import MARKER, ensure_line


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


    def test_custom_comment_marker(self) -> None:
        ensure_line(self.file, '@import url("a.css");', self.touched, "/* cozy */")
        ensure_line(self.file, '@import url("b.css");', self.touched, "/* cozy */")
        self.assertEqual(self.file.read_text(), '/* cozy */\n@import url("b.css");\n')


if __name__ == "__main__":
    unittest.main()
