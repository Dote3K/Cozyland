import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cozy import autostart
from cozy.paths import Paths


class AutostartTest(unittest.TestCase):
    def test_hides_and_restores_only_its_own_entries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": ""}):
            root = Path(tmp)
            paths = Paths(dots=root, config=root / "cfg" / "cozyland", state=root / "s", cache=root / "c", hypr_config=root / "h")
            folder = root / "cfg" / "autostart"
            folder.mkdir(parents=True)
            (folder / "mine.desktop").write_text("[Desktop Entry]\nHidden=true\n")
            autostart.sync(paths, ["blueman.desktop", "mine.desktop"])
            self.assertIn("Hidden=true", (folder / "blueman.desktop").read_text())
            autostart.sync(paths, [])
            self.assertFalse((folder / "blueman.desktop").exists())
            self.assertTrue((folder / "mine.desktop").exists())


if __name__ == "__main__":
    unittest.main()
