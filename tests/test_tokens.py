import tomllib
import unittest
from pathlib import Path

from cozy import CozyError
from cozy.tokens import resolve_tokens

THEME = tomllib.loads((Path(__file__).resolve().parents[1] / "themes/tokyonight/theme.toml").read_text())


class TokensTest(unittest.TestCase):
    def test_tokyonight_is_complete(self) -> None:
        tokens = resolve_tokens(THEME, {})
        self.assertEqual(tokens["colors"]["bg"], "#1a1b26")
        self.assertEqual(tokens["colors"]["border_active_first"], "#7aa2f7")
        self.assertEqual(tokens["colors"]["on_primary"], "#1a1b26")

    def test_inactive_border_gradient_keeps_a_single_color(self) -> None:
        tokens = resolve_tokens(THEME, {"colors": {"border_inactive": ["#b4befe", "#6c7086"]}})
        self.assertEqual(tokens["colors"]["border_inactive"], "#b4befe")
        self.assertEqual(tokens["colors"]["border_inactive_gradient"], ["#b4befe", "#6c7086"])

    def test_vars_override_theme(self) -> None:
        tokens = resolve_tokens(THEME, {"deco": {"rounding": 4}})
        self.assertEqual(tokens["deco"]["rounding"], 4)
        self.assertEqual(tokens["deco"]["gaps_in"], THEME["deco"]["gaps_in"])

    def test_rejects_unknown_var_section(self) -> None:
        with self.assertRaisesRegex(CozyError, "unknown sections: colours"):
            resolve_tokens(THEME, {"colours": {}})

    def test_rejects_bad_color(self) -> None:
        with self.assertRaisesRegex(CozyError, "colors.bg must be #rrggbb"):
            resolve_tokens(THEME, {"colors": {"bg": "red"}})

    def test_character_tokens_default_to_the_reference_look(self) -> None:
        deco = resolve_tokens(THEME, {})["deco"]
        self.assertEqual((deco["border_style"], deco["animation"], deco["shader"], deco["panel_opacity"]),
                         ("gradient", "smooth", "none", 1.0))
        self.assertEqual(deco["shadow_color"], THEME["colors"]["bg_alt"])

    def test_rejects_unknown_character_choices(self) -> None:
        with self.assertRaisesRegex(CozyError, "deco.border_style must be one of"):
            resolve_tokens(THEME, {"deco": {"border_style": "dotted"}})
        with self.assertRaisesRegex(CozyError, "deco.panel_opacity"):
            resolve_tokens(THEME, {"deco": {"panel_opacity": 0}})

    def test_reports_missing_tokens(self) -> None:
        theme = {ns: dict(v) for ns, v in THEME.items() if isinstance(v, dict)}
        del theme["colors"]["primary"]
        with self.assertRaisesRegex(CozyError, "missing colors.primary"):
            resolve_tokens(theme, {})


if __name__ == "__main__":
    unittest.main()
