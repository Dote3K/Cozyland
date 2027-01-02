import tempfile
import unittest
from pathlib import Path

from cozy import units
from cozy.apply import _watched
from cozy.paths import Paths


class UnitsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.paths = Paths(dots=root / "dots", config=root / "config", state=root / "state", cache=root / "c", hypr_config=root / "h")
        self.write("components/bar/role.toml", 'default = "waybar"\nactions = ["toggle"]\n')
        self.write(
            "components/bar/waybar/impl.toml",
            'packages = ["waybar"]\ndefault_style = "minimal"\n[actions]\ntoggle = "x"\n'
            '[options]\nposition = { default = "top", choices = ["top", "bottom"] }\n',
        )
        self.write("components/bar/waybar/styles/minimal/style.css", "")
        self.write("modules/clipboard/module.toml", 'default = true\npackages = ["cliphist"]\n')
        self.write("modules/extra/module.toml", 'conflicts = ["clipboard"]\n')

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, rel: str, text: str) -> None:
        path = self.paths.dots / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_defaults(self) -> None:
        warnings: list[str] = []
        (bar,) = units.components(self.paths, {}, warnings)
        self.assertEqual((bar.name, bar.style, bar.options), ("waybar", "minimal", {"position": "top"}))
        self.assertEqual([m.name for m in units.modules(self.paths, {}, warnings)], ["clipboard"])
        self.assertEqual(warnings, [])

    def test_bad_choices_warn_and_fall_back(self) -> None:
        warnings: list[str] = []
        (bar,) = units.components(self.paths, {"bar": {"style": "fancy", "options": {"position": "left"}}}, warnings)
        self.assertEqual((bar.style, bar.options["position"]), ("minimal", "top"))
        self.assertEqual(len(warnings), 2)

    def test_disable_component_and_module(self) -> None:
        warnings: list[str] = []
        self.assertEqual(units.components(self.paths, {"bar": {"impl": "none"}}, warnings), [])
        self.assertEqual(units.modules(self.paths, {"disable": ["clipboard"]}, warnings), [])

    def test_conflicts_and_missing_packages(self) -> None:
        warnings: list[str] = []
        mods = units.modules(self.paths, {"enable": ["extra"]}, warnings)
        self.assertEqual([m.name for m in units.drop_conflicts(mods, warnings)], ["clipboard"])
        kept = units.drop_uninstalled(mods, warnings, check=lambda names: {"cliphist"})
        self.assertEqual([m.name for m in kept], ["extra"])
        self.assertIn("sudo pacman -S cliphist", warnings[-1])
        mods[0].manifest["aur"] = True
        units.drop_uninstalled(mods, warnings, check=lambda names: {"cliphist"})
        self.assertIn("from the AUR: cliphist", warnings[-1])
        units.drop_uninstalled(mods, warnings, check=lambda names: {"cliphist"}, helper="yay")
        self.assertIn("yay -S cliphist", warnings[-1])


    def test_requires_drops_module_without_role(self) -> None:
        self.write("modules/clip/module.toml", 'default = true\nrequires = ["launcher"]\n')
        warnings: list[str] = []
        kept = units.drop_unmet(units.modules(self.paths, {}, warnings), warnings)
        self.assertNotIn("clip", [m.name for m in kept])
        self.assertIn("needs launcher", warnings[-1])

    def test_a_change_in_a_services_program_changes_its_digest(self) -> None:
        self.write("components/panel/x/app/main.py", "a")
        unit = self.paths.dots / "components/panel/x"
        command = f"env A=1 python3 {unit}/app/main.py /build"
        before = units.source_digest(unit, command)
        self.write("components/panel/x/app/__pycache__/other.pyc", "b")
        self.assertEqual(units.source_digest(unit, command), before)
        self.write("components/panel/x/app/other.py", "b")
        self.assertNotEqual(units.source_digest(unit, command), before)
        self.assertEqual(units.source_digest(unit, "blueman-applet"), [])

    def test_a_service_can_watch_another_unit(self) -> None:
        out = Path("/build/polkit")
        self.assertEqual(_watched(True, out), out)
        self.assertEqual(_watched("qt", out), Path("/build/qt"))
        self.assertFalse(_watched(False, out).exists())


if __name__ == "__main__":
    unittest.main()
