import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from cozy import CozyError
from cozy.color import roles, scheme
from cozy.color.model import contrast, hls
from cozy.tokens import theme_from_base16
from cozy.config import load_user_config
from cozy.themecheck import check

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = tomllib.loads((ROOT / "themes" / "tokyonight" / "theme.toml").read_text())

# A deliberately weak scheme: dim comments, a primary that is hard to read text on.
SCHEME = """
system: "base16"
name: "Weak Test"
author: "tests"
palette:
  base00: "#1e1e2e"
  base01: "#1f1f2f"
  base02: "#25253a"
  base03: "#2a2a3a"
  base04: "#404050"
  base05: "#9090a0"
  base06: "#f5e0dc"
  base07: "#b4befe"
  base08: "#803040"
  base09: "#fab387"
  base0A: "#f9e2af"
  base0B: "#a6e3a1"
  base0C: "#94e2d5"
  base0D: "#4060a0"
  base0E: "#cba6f7"
  base0F: "#f2cdcd"
"""

LEGACY = "\n".join(['scheme: "Legacy"', 'author: "tests"'] + [f'base{i:02X}: "{i:02x}{i:02x}{i:02x}"' for i in range(16)])


class Base16Test(unittest.TestCase):
    def test_parses_current_and_legacy_formats(self) -> None:
        self.assertEqual(scheme.parse_base16(SCHEME)["base0D"], "#4060a0")
        legacy = scheme.parse_base16(LEGACY)
        self.assertEqual(legacy["scheme"], "Legacy")
        self.assertEqual(legacy["base0F"], "#0f0f0f")

    def test_rejects_incomplete_schemes(self) -> None:
        with self.assertRaises(CozyError):
            scheme.parse_base16('name: "half"\nbase00: "#000000"\n')

    def test_imported_theme_meets_the_standard(self) -> None:
        theme, fixes = theme_from_base16(scheme.parse_base16(SCHEME), TEMPLATE)
        self.assertTrue(fixes)
        self.assertEqual(check(theme, shipped=False), [])
        self.assertEqual(theme["colors"]["bg"], "#1e1e2e")

    def test_base16_view_has_every_slot(self) -> None:
        theme, _ = theme_from_base16(scheme.parse_base16(SCHEME), TEMPLATE)
        view = roles.base16(theme["colors"])
        self.assertEqual(sorted(view), [f"base{i:02X}" for i in range(16)])


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class WallpaperTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        # Mostly dark navy with a small hot-pink sign: the accent must come from the sign.
        width = height = 32
        pixels = bytearray()
        for y in range(height):
            for x in range(width):
                pixels += bytes((235, 70, 150)) if 10 <= x < 16 and 10 <= y < 16 else bytes((20, 24, 48))
        self.image = self.root / "wall.ppm"
        self.image.write_bytes(f"P6 {width} {height} 255\n".encode() + pixels)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_accent_comes_from_vivid_pixels(self) -> None:
        colors = scheme.from_image(self.image)
        hue = hls(colors["primary"])[0] * 360
        self.assertTrue(300 <= hue <= 350, f"primary hue {hue:.0f} is not pink")
        self.assertEqual(check({**TEMPLATE, "colors": colors}), [])

    def test_light_scheme_meets_the_standard(self) -> None:
        colors = scheme.from_image(self.image, "light")
        self.assertGreater(hls(colors["bg"])[1], 0.8)
        self.assertEqual(check({**TEMPLATE, "colors": colors}), [])

    def test_hybrid_keeps_the_theme_backgrounds_and_caches(self) -> None:
        cache = self.root / "cache"
        merged = scheme.wallpaper_colors(self.image, "hybrid", TEMPLATE["colors"], "dark", cache)
        self.assertEqual(merged["bg"], TEMPLATE["colors"]["bg"])
        self.assertNotEqual(merged["primary"], TEMPLATE["colors"]["primary"])
        self.assertEqual(len(list(cache.glob("*.json"))), 1)
        self.assertGreaterEqual(contrast(merged["primary"], merged["bg"]), 3.0)


class PaletteSettingTest(unittest.TestCase):
    def test_unknown_palette_mode_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cozyland.toml"
            path.write_text('palette = "rainbow"\n')
            with self.assertRaises(CozyError):
                load_user_config(path)
            path.write_text('palette = "hybrid"\n')
            self.assertEqual(load_user_config(path).palette, "hybrid")


if __name__ == "__main__":
    unittest.main()
