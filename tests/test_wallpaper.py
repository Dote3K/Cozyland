import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cozy import CozyError, stills, wallpaper
from cozy.paths import Paths


def _make(path: Path, source: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source, "-t", "2", str(path)], check=True)


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class StillTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_pictures_are_their_own_still(self) -> None:
        image = self.root / "a.png"
        image.write_bytes(b"")
        self.assertEqual(stills.still(image, self.root / "cache"), image)

    def test_videos_and_gifs_get_one_cached_frame(self) -> None:
        for name in ("clip.mp4", "loop.gif"):
            source = self.root / name
            _make(source, "testsrc=size=64x36:rate=10")
            frame = stills.still(source, self.root / "cache")
            self.assertEqual(frame.suffix, ".png")
            self.assertTrue(frame.stat().st_size > 0)
            mtime = frame.stat().st_mtime_ns
            self.assertEqual(stills.still(source, self.root / "cache"), frame)
            self.assertEqual(frame.stat().st_mtime_ns, mtime)


class CommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.paths = Paths(dots=root, config=root / "config", state=root / "state", cache=root / "cache",
                           hypr_config=root / "hypr")
        self.paths.build.mkdir(parents=True)
        (self.paths.build / "actions.json").write_text(json.dumps({
            "wallpaper.set": "set {path}", "wallpaper.video": "video {path}"}))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_pictures_use_set(self) -> None:
        self.assertEqual(wallpaper._command(self.paths, Path("/w/a b.png")), "set '/w/a b.png'")

    def test_videos_show_their_still_then_play(self) -> None:
        with mock.patch("shutil.which", return_value="/usr/bin/mpvpaper"), \
                mock.patch.object(stills, "still", return_value=Path("/c/still.png")):
            self.assertEqual(wallpaper._command(self.paths, Path("/w/v.mp4")), "set /c/still.png; video /w/v.mp4")

    def test_videos_without_mpvpaper_name_the_package(self) -> None:
        with mock.patch("shutil.which", return_value=None), self.assertRaisesRegex(CozyError, "pacman -S mpvpaper"):
            wallpaper._command(self.paths, Path("/w/v.mp4"))
