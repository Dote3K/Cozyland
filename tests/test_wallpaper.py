import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cozy import CozyError, stills, wallpaper
from cozy.paths import Paths

DOTS = Path(__file__).resolve().parents[1]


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
        with mock.patch("shutil.which", return_value=None), mock.patch("cozy.pacman.install_command", return_value="get mpvpaper"), \
                self.assertRaisesRegex(CozyError, "install: get mpvpaper"):
            wallpaper._command(self.paths, Path("/w/v.mp4"))


def _fake_download(item: dict, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"")


class SourceTest(unittest.TestCase):
    def test_checksum_is_git_blob_sha(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "a.png"
            image.write_bytes(b"cozy" * 1000)
            expected = subprocess.run(["git", "hash-object", str(image)], capture_output=True, text=True).stdout.strip()
            self.assertEqual(wallpaper._blob_sha(image), expected)

    def test_fetch_keeps_pictures_only_and_skips_what_is_there(self) -> None:
        listing = [{"name": "a.png", "type": "file", "download_url": "u/a", "sha": "x"},
                   {"name": "notes.txt", "type": "file", "download_url": "u/n", "sha": "y"},
                   {"name": "b.jpg", "type": "file", "download_url": "u/b", "sha": "z"}]
        response = mock.MagicMock()
        response.__enter__.return_value = response
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(wallpaper, "theme_dir", lambda name: Path(tmp) / name), \
                mock.patch("urllib.request.urlopen", return_value=response), \
                mock.patch("json.load", return_value=listing), \
                mock.patch.object(wallpaper, "_download") as download:
            (Path(tmp) / "gruvbox").mkdir()
            (Path(tmp) / "gruvbox" / "b.jpg").write_bytes(b"")
            fetched = wallpaper.fetch("gruvbox")
        self.assertEqual([p.name for p in fetched], ["a.png"])
        self.assertEqual(download.call_args.args[0]["download_url"], "u/a")

    def test_prepare_gives_the_login_screen_the_default_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = Paths(dots=DOTS, config=root, state=root, cache=root, hypr_config=root)
            for name in ("a.png", "default-b.png"):
                (root / name).touch()
            with mock.patch.object(wallpaper, "theme_dir", return_value=root):
                wallpaper.prepare(paths)
                self.assertEqual((root / "wallpaper").resolve().name, "default-b.png")
                wallpaper._link_current(paths, root / "a.png")
                wallpaper.prepare(paths)
            self.assertEqual((root / "wallpaper").resolve().name, "a.png")

    def test_restore_fetches_only_the_default_first(self) -> None:
        listing = [{"name": "alley.jpg", "type": "file", "download_url": "u/a", "sha": "x"},
                   {"name": "default-bookshelf.jpg", "type": "file", "download_url": "u/b", "sha": "y"}]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(wallpaper, "theme_dir", lambda name: Path(tmp) / name), \
                mock.patch.object(wallpaper, "online", return_value=listing), \
                mock.patch.object(wallpaper, "_download", side_effect=_fake_download), \
                mock.patch.object(wallpaper, "current_theme", return_value=("gruvbox", {})), \
                mock.patch.object(wallpaper.state, "load", return_value={}), \
                mock.patch.object(wallpaper, "show") as show:
            paths = mock.Mock(dots=DOTS)
            image = wallpaper.restore(paths)
            self.assertEqual(image.name, "default-bookshelf.jpg")
            self.assertEqual(sorted(p.name for p in (Path(tmp) / "gruvbox").iterdir()), ["default-bookshelf.jpg"])
        show.assert_called_once()
