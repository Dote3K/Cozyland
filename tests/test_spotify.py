import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cozy import CozyError, spotify
from cozy.paths import Paths

OURS = "\n".join(f"{key} = {value}" for key, value in spotify.SETTINGS.items())


class SpotifyTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.paths = Paths(dots=root, config=root / "config/cozyland", state=root / "state", cache=root / "cache",
                           hypr_config=root / "hypr")
        self.apps = root / "spotify" / "Apps"
        self.apps.mkdir(parents=True)
        (root / "prefs").write_text("")
        (self.paths.build / "spotify").mkdir(parents=True)
        self.ini = root / "config/spicetify/config-xpui.ini"
        self.ini.parent.mkdir(parents=True)
        self.calls: list[tuple[str, ...]] = []
        self.fails: set[str] = set()
        for patcher in (
            mock.patch.object(spotify, "_spicetify", self._run),
            mock.patch.object(spotify, "_restart", lambda: False),
            mock.patch.object(spotify.shutil, "which", return_value="/usr/bin/spicetify"),
            mock.patch.dict(os.environ),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop(spotify.BUSY, None)
        os.environ.pop("SPICETIFY_CONFIG", None)

    def _run(self, *args: str) -> tuple[bool, str]:
        self.calls.append(args)
        return args[0] not in self.fails, "  error  nope"

    def _write(self, settings: str) -> None:
        root = self.apps.parent
        self.ini.write_text(f"[Setting]\nspotify_path = {root}\nprefs_path = {root.parent / 'prefs'}\n{settings}\n\n"
                            "[Backup]\n; keep\nversion = 1\n")

    def _patched(self) -> None:
        (self.apps / "xpui").mkdir(exist_ok=True)
        (self.apps / "xpui" / "colors.css").write_text("")

    def test_status_notices_an_update(self) -> None:
        self.assertIn("does not use", spotify.status(self.paths))
        self._write(OURS)
        self._patched()
        self.assertIsNone(spotify.status(self.paths))
        (self.apps / "xpui.spa").write_text("")
        self.assertIn("was updated", spotify.status(self.paths))

    def test_refresh_only_sends_colors_to_a_patched_spotify(self) -> None:
        self._write(OURS)
        with self.assertRaisesRegex(CozyError, "cozy spotify fix"):
            spotify.refresh(self.paths)
        self.assertEqual(self.calls, [])
        self._patched()
        spotify.refresh(self.paths)
        self.assertEqual(self.calls, [("refresh",)])

    def test_fix_after_an_update_takes_a_new_backup(self) -> None:
        self._write(OURS)
        self._patched()
        (self.apps / "xpui.spa").write_text("")
        spotify.fix(self.paths)
        self.assertEqual(self.calls, [("backup", "apply")])

    def test_fix_falls_back_when_the_backup_is_outdated(self) -> None:
        self._write(OURS)
        self._patched()
        self.fails = {"apply"}
        spotify.fix(self.paths)
        self.assertEqual(self.calls, [("apply",), ("backup", "apply")])
        self.fails = {"apply", "backup"}
        with self.assertRaisesRegex(CozyError, "nope"):
            spotify.fix(self.paths)

    def test_fix_keeps_a_copy_of_other_settings(self) -> None:
        self._write("current_theme = Sleek")
        (self.apps / "xpui.spa").write_text("")
        spotify.fix(self.paths)
        self.assertEqual(self.calls[0][0], "config")
        (backup,) = self.ini.parent.glob("*.bak.*")
        self.assertIn("Sleek", backup.read_text())
        self.assertIn(str(self.ini), (self.paths.state / "touched.toml").read_text())

    def test_fix_asks_for_a_terminal_before_sudo(self) -> None:
        self._write(OURS)
        with mock.patch.object(spotify.os, "access", return_value=False), \
                mock.patch.object(spotify.sys, "stdin", mock.Mock(isatty=lambda: False)), \
                self.assertRaisesRegex(CozyError, "in a terminal"):
            spotify.fix(self.paths)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
