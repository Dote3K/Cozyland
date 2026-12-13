import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cozy.apply import plan, render
from cozy.paths import Paths
from cozy.themecheck import shipped

ROOT = Path(__file__).resolve().parents[1]
CHECK = 'local c = loadfile(os.getenv("COLORS"))(); print(c.colorscheme or "base16", c.background, c.base16.base00)'


@unittest.skipUnless(shutil.which("luajit"), "luajit not installed")
class NvimColorsTest(unittest.TestCase):
    def colors(self, theme: str, palette: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = Paths(dots=ROOT, config=root / "config", state=root / "state", cache=root / "cache", hypr_config=root / "hypr")
            paths.config.mkdir()
            paths.user_config.write_text(f'theme = "{theme}"\npalette = "{palette}"\n')
            with mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": ""}):
                render(paths, plan(paths, check_packages=lambda names: set()))
            [colors] = paths.state.glob("build*/nvim/colors.lua")
            for lua in (colors, colors.with_name("plugin.lua")):
                subprocess.run(["luajit", "-bl", str(lua), "/dev/null"], check=True, capture_output=True, stdin=subprocess.DEVNULL)
            out = subprocess.run(["luajit", "-e", CHECK], check=True, capture_output=True, text=True,
                                 stdin=subprocess.DEVNULL, env={**os.environ, "COLORS": str(colors)})
            return out.stdout.split()

    def test_shipped_themes_use_their_own_colorscheme(self) -> None:
        for theme_dir in shipped(ROOT):
            with self.subTest(theme=theme_dir.name):
                scheme, background, base00 = self.colors(theme_dir.name, "theme")
                self.assertNotEqual(scheme, "base16")
                self.assertIn(background, ("dark", "light"))
                self.assertRegex(base00, r"^#[0-9a-fA-F]{6}$")

    def test_wallpaper_colors_fall_back_to_base16(self) -> None:
        self.assertEqual(self.colors("tokyonight", "hybrid")[0], "base16")


if __name__ == "__main__":
    unittest.main()
