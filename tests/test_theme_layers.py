import tempfile
import unittest
from pathlib import Path

from cozy import CozyError
from cozy.apply import load_theme
from cozy.paths import Paths


class ThemeLayersTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.paths = Paths(
            dots=root / "dots", config=root / "config", state=root / "state",
            cache=root / "cache", hypr_config=root / "hypr",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, base: Path, name: str, text: str) -> None:
        path = base / "themes" / name / "theme.toml"
        path.parent.mkdir(parents=True)
        path.write_text(text)

    def test_user_theme_overrides_only_what_it_sets(self) -> None:
        self.write(self.paths.dots, "night", '[colors]\nbg = "#000000"\nfg = "#ffffff"\n[deco]\nrounding = 10\n')
        self.write(self.paths.config, "night", '[colors]\nbg = "#111111"\n')
        theme = load_theme(self.paths, "night")
        self.assertEqual(theme["colors"], {"bg": "#111111", "fg": "#ffffff"})
        self.assertEqual(theme["deco"]["rounding"], 10)

    def test_user_only_theme_is_used_as_is(self) -> None:
        self.write(self.paths.config, "mine", '[colors]\nbg = "#222222"\n')
        self.assertEqual(load_theme(self.paths, "mine")["colors"]["bg"], "#222222")

    def test_missing_theme_errors(self) -> None:
        with self.assertRaisesRegex(CozyError, "theme 'nope' not found"):
            load_theme(self.paths, "nope")


if __name__ == "__main__":
    unittest.main()
