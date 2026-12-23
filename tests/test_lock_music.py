import importlib.util
import signal
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode, saved = True, sys.dont_write_bytecode
spec = importlib.util.spec_from_file_location("nowplaying", ROOT / "components" / "lock" / "hyprlock" / "nowplaying.py")
nowplaying = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nowplaying)
sys.dont_write_bytecode = saved
ICONS = {"prev": "<", "play": ">", "pause": "=", "next": "}"}


class NowPlayingTest(unittest.TestCase):
    def test_titles_are_cut_and_safe_as_markup(self) -> None:
        self.assertEqual(nowplaying.shorten("Rock & <Roll>"), "Rock &amp; &lt;Roll&gt;")
        self.assertEqual(nowplaying.shorten("a" * 40, 10), "a" * 9 + "…")

    def test_stopped_or_closed_players_show_nothing(self) -> None:
        self.assertEqual(nowplaying.parse("\n"), {})
        self.assertEqual(nowplaying.parse("Stopped\x1fSong\x1fBand\x1f"), {})
        self.assertEqual(nowplaying.parse("Playing\x1fSong\x1fBand\x1ffile:///a.png")["art"], "file:///a.png")

    def test_signal_waits_for_the_handler(self) -> None:
        self.assertTrue(nowplaying.handles("SigCgt:\t0000000300000a00\n", signal.SIGUSR2))
        self.assertFalse(nowplaying.handles("SigCgt:\t0000000000000200\n", signal.SIGUSR2))

    def test_labels_empty_out_with_the_music(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            nowplaying.write(folder, nowplaying.parse("Paused\x1fSong\x1fBand\x1f"), ICONS, None)
            self.assertEqual(((folder / "title").read_text(), (folder / "play").read_text()), ("Song", ">"))
            nowplaying.write(folder, {}, ICONS, None)
            self.assertEqual({(folder / name).read_text() for name in ("title", "artist", "prev", "play", "next")}, {""})
            self.assertEqual((folder / "art").read_text(), str(folder / "blank.png"))


if __name__ == "__main__":
    unittest.main()
