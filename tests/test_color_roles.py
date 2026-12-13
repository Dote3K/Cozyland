import re
import tomllib
import unittest
from pathlib import Path

from cozy.color import roles
from cozy.color.model import contrast
from cozy.color.roles import gnome_accent
from cozy.themecheck import shipped
from cozy.tokens import resolve_tokens

ROOT = Path(__file__).resolve().parents[1]
HEX = re.compile(r"^#[0-9a-f]{6}$")


class AccentTest(unittest.TestCase):
    def test_picks_the_closest_named_hue(self) -> None:
        self.assertEqual(gnome_accent("#7aa2f7"), "blue")
        self.assertEqual(gnome_accent("#bb9af7"), "purple")
        self.assertEqual(gnome_accent("#9ece6a"), "green")

    def test_greys_map_to_slate(self) -> None:
        self.assertEqual(gnome_accent("#888899"), "slate")


class RolesTest(unittest.TestCase):
    def themes(self):
        for theme_dir in shipped(ROOT):
            tokens = resolve_tokens(tomllib.loads((theme_dir / "theme.toml").read_text()), {})
            yield theme_dir.name, tokens["colors"]

    def test_roles_are_hex_colors(self) -> None:
        for name, colors in self.themes():
            for view in (roles.syntax(colors), roles.ui(colors), roles.base16(colors)):
                for key, value in view.items():
                    with self.subTest(theme=name, role=key):
                        self.assertRegex(value, HEX)

    def test_code_stays_readable(self) -> None:
        for name, colors in self.themes():
            for key, value in roles.syntax(colors).items():
                if key != "comment":
                    with self.subTest(theme=name, role=key):
                        self.assertGreaterEqual(contrast(value, colors["bg"]), 3.0)

    def test_mode_badges_have_readable_text(self) -> None:
        for name, colors in self.themes():
            ui = roles.ui(colors)
            for mode in ("normal", "insert", "visual", "replace", "command", "terminal"):
                with self.subTest(theme=name, mode=mode):
                    self.assertGreaterEqual(contrast(ui[f"on_mode_{mode}"], ui[f"mode_{mode}"]), 4.5)


if __name__ == "__main__":
    unittest.main()
