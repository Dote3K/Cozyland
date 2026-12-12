import os
import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from cozy.apply import plan, render
from cozy.paths import Paths
from cozy.themecheck import check, shipped

ROOT = Path(__file__).resolve().parents[1]
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


class ThemeStandardTest(unittest.TestCase):
    def test_every_shipped_theme_meets_the_standard(self) -> None:
        for theme_dir in shipped(ROOT):
            with self.subTest(theme=theme_dir.name):
                self.assertEqual(check(tomllib.loads((theme_dir / "theme.toml").read_text())), [])

    def test_component_files_take_colors_only_from_tokens(self) -> None:
        for base in ("components", "modules"):
            for path in (ROOT / base).rglob("*"):
                if not path.is_file() or path.suffix == ".png":
                    continue
                with self.subTest(file=str(path.relative_to(ROOT))):
                    self.assertIsNone(HEX.search(path.read_text()), "use a color token instead of a hex literal")


def _styles() -> list[tuple[str, str]]:
    combos = []
    for impl in (ROOT / "components").glob("*/*/impl.toml"):
        role = impl.parent.parent.name
        manifest = tomllib.loads(impl.read_text())
        for style in sorted(p.name for p in (impl.parent / "styles").glob("*") if p.is_dir()):
            if style != manifest.get("default_style"):
                combos.append((role, style))
    return combos


@unittest.skipUnless(shutil.which("Hyprland"), "Hyprland not installed")
class RenderMatrixTest(unittest.TestCase):
    def render(self, theme: str, components: str = "") -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = Paths(dots=ROOT, config=root / "config", state=root / "state", cache=root / "cache", hypr_config=root / "hypr")
            paths.config.mkdir()
            paths.user_config.write_text(f'theme = "{theme}"\n{components}')
            with mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": ""}):
                p = plan(paths, check_packages=lambda names: set())
                self.assertEqual(p.warnings, [])
                render(paths, p)

    def test_every_theme_renders_with_default_styles(self) -> None:
        for theme_dir in shipped(ROOT):
            with self.subTest(theme=theme_dir.name):
                self.render(theme_dir.name)

    def test_every_theme_renders_with_every_style(self) -> None:
        for theme_dir in shipped(ROOT):
            for role, style in _styles():
                with self.subTest(theme=theme_dir.name, role=role, style=style):
                    self.render(theme_dir.name, f'[components.{role}]\nstyle = "{style}"\n')


if __name__ == "__main__":
    unittest.main()
