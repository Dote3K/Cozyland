import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "components/bar/waybar/scripts/media.py"


def load():
    stub = types.ModuleType("gi.repository")
    stub.Gio = stub.GLib = mock.MagicMock()
    spec = importlib.util.spec_from_file_location("bar_media", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        with mock.patch.dict(sys.modules, {"gi": types.ModuleType("gi"), "gi.repository": stub}):
            spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = keep
    return module


media = load()


def player(name: str, status: str, title: str = "Song", artist: str = "") -> dict:
    return {"name": name, "status": status, "title": title, "artist": artist}


class BarMediaTest(unittest.TestCase):
    def test_stopped_or_untitled_players_show_nothing(self) -> None:
        for found in ([], [player("a", "Stopped")], [player("a", "Playing", title="")]):
            self.assertIsNone(media.choose(found))
        self.assertEqual(json.loads(media.describe(None))["text"], "")

    def test_playing_wins_over_a_more_recent_paused_or_stopped_player(self) -> None:
        found = [player("a", "Stopped"), player("b", "Paused"), player("c", "Playing")]
        self.assertEqual(media.choose(found)["name"], "c")
        self.assertEqual(media.choose(found[:2])["name"], "b")

    def test_order_is_most_recent_first_without_the_proxy(self) -> None:
        a, b, c = (media.PREFIX + n for n in "abc")
        self.assertEqual(media.order([a, b, c, media.PLAYERCTLD, ":1.5"], [c, a]), [c, a, b])


if __name__ == "__main__":
    unittest.main()
