import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cozy import CozyError, sddm, stills
from cozy.paths import Paths


class SyncTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.paths = Paths(dots=root, config=root / "config", state=root / "state", cache=root / "cache",
                           hypr_config=root / "hypr")
        self.source = self.paths.build / "sddm"
        self.source.mkdir(parents=True)
        (self.source / "Main.qml").write_text("Item {}\n")
        self.theme = root / "theme"
        self.walls = root / "walls"
        self.walls.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _choose(self, wallpaper: str) -> None:
        (self.source / "cozy.json").write_text(json.dumps({"wallpaper": wallpaper}))

    def _desktop(self, name: str) -> Path:
        image = self.walls / name
        image.write_bytes(name.encode())
        self.paths.state.mkdir(parents=True, exist_ok=True)
        (self.paths.state / "wallpaper-source").unlink(missing_ok=True)
        (self.paths.state / "wallpaper-source").symlink_to(image)
        return image

    def test_follows_the_desktop_picture(self) -> None:
        self._choose("desktop")
        self._desktop("a.png")
        sddm.sync(self.paths, self.theme)
        self.assertEqual((self.theme / "Main.qml").read_text(), "Item {}\n")
        self.assertFalse((self.theme / "cozy.json").exists())
        self.assertEqual((self.theme / "background.png").read_bytes(), b"a.png")
        self.assertEqual((self.theme / "theme.conf.user").read_text(), "[General]\nbackground=background.png\nkind=image\n")

    def test_a_video_brings_its_still_and_drops_the_old_picture(self) -> None:
        self._choose("desktop")
        self._desktop("a.png")
        sddm.sync(self.paths, self.theme)
        self._desktop("b.mp4")
        frame = self.walls / "frame.png"
        frame.write_bytes(b"frame")
        with mock.patch.object(stills, "still", return_value=frame):
            sddm.sync(self.paths, self.theme)
        self.assertFalse((self.theme / "background.png").exists())
        self.assertEqual((self.theme / "still.png").read_bytes(), b"frame")
        self.assertIn("kind=video\nstill=still.png\n", (self.theme / "theme.conf.user").read_text())

    def test_a_second_sync_changes_nothing(self) -> None:
        self._choose("desktop")
        self._desktop("a.png")
        self.assertTrue(sddm.sync(self.paths, self.theme))
        self.assertEqual(sddm.sync(self.paths, self.theme), [])

    def test_a_chosen_file_wins_over_the_desktop(self) -> None:
        self._desktop("a.png")
        own = self.walls / "own.gif"
        own.write_bytes(b"gif")
        self._choose(str(own))
        with mock.patch.object(stills, "still", return_value=own):
            sddm.sync(self.paths, self.theme)
        self.assertEqual((self.theme / "background.gif").read_bytes(), b"gif")
        self.assertIn("kind=animated", (self.theme / "theme.conf.user").read_text())

    def test_a_missing_chosen_file_is_an_error(self) -> None:
        self._choose(str(self.walls / "gone.png"))
        with self.assertRaisesRegex(CozyError, "does not exist"):
            sddm.sync(self.paths, self.theme)

    def test_without_a_wallpaper_the_theme_color_shows(self) -> None:
        self._choose("desktop")
        sddm.sync(self.paths, self.theme)
        self.assertEqual((self.theme / "theme.conf.user").read_text(), "[General]\n")

    def test_the_real_folder_waits_for_setup(self) -> None:
        self._choose("desktop")
        with mock.patch.object(sddm, "ready", return_value=False):
            self.assertEqual(sddm.sync(self.paths), [])
