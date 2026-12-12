import tempfile
import unittest
from pathlib import Path

from cozy import settings
from cozy.config import load_user_config
from cozy.paths import Paths


class SettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.paths = Paths(dots=root / "dots", config=root / "cfg", state=root / "s", cache=root / "c", hypr_config=root / "h")
        self.paths.config.mkdir()
        self.paths.user_config.write_text('# keep me\ntheme = "tokyonight"\n\n[vars]\n# deco.rounding = 4\n')
        for name, default in (("clipboard", "true"), ("extra", "false")):
            d = self.paths.dots / "modules" / name
            d.mkdir(parents=True)
            (d / "module.toml").write_text(f"default = {default}\n")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_set_value_keeps_comments(self) -> None:
        settings.set_value(self.paths, "components.bar.style", "minimal")
        text = self.paths.user_config.read_text()
        self.assertIn("# keep me", text)
        self.assertIn("# deco.rounding = 4", text)
        self.assertEqual(load_user_config(self.paths.user_config).components["bar"]["style"], "minimal")

    def test_modules_store_only_differences(self) -> None:
        settings.set_module(self.paths, "clipboard", False)
        settings.set_module(self.paths, "extra", True)
        modules = load_user_config(self.paths.user_config).modules
        self.assertEqual((modules["disable"], modules["enable"]), (["clipboard"], ["extra"]))
        settings.set_module(self.paths, "clipboard", True)
        settings.set_module(self.paths, "extra", False)
        self.assertEqual(load_user_config(self.paths.user_config).modules, {})

    def test_parse_value(self) -> None:
        self.assertEqual(settings.parse_value("12"), 12)
        self.assertEqual(settings.parse_value("true"), True)
        self.assertEqual(settings.parse_value("bottom"), "bottom")


if __name__ == "__main__":
    unittest.main()
