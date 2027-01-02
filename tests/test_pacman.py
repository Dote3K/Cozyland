import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cozy import pacman
from cozy.paths import Paths

ROOT = Path(__file__).resolve().parent.parent


class PacmanTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.paths = Paths(dots=ROOT, config=root, state=root, cache=root, hypr_config=root)

    def helper(self, *found: str) -> str | None:
        with mock.patch("shutil.which", side_effect=lambda name: name if name in found else None):
            return pacman.aur_helper(self.paths)

    def test_helper_is_the_chosen_one_when_it_is_installed(self) -> None:
        self.assertIsNone(self.helper())
        self.assertEqual(self.helper("yay"), "yay")
        self.assertEqual(self.helper("paru", "yay"), "paru")
        self.paths.user_config.write_text('aur_helper = "yay"\n')
        self.assertEqual(self.helper("paru", "yay"), "yay")
        self.assertEqual(self.helper("paru"), "paru")

    def test_command_uses_the_aur_name_only_where_repos_lack_it(self) -> None:
        for missing, name in ((1, "bibata-cursor-theme-bin"), (0, "bibata-cursor-theme")):
            with mock.patch("shutil.which", return_value="yay"), \
                    mock.patch("subprocess.run", return_value=mock.Mock(returncode=missing)):
                self.assertEqual(pacman.install_command(self.paths, "bibata-cursor-theme", "mpv"),
                                 f"paru -S --needed {name} mpv")


if __name__ == "__main__":
    unittest.main()
