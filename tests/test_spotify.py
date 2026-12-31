import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cozy import CozyError, spotify
from cozy.paths import Paths

SLEEK = ":root { " + " ".join(f"{hook}: 0;" for hook in spotify.HOOKS) + " } a { border-radius: 8px !important; padding: 8px } " + spotify.BADGE + " svg {}"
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
        for folder, files in {self.paths.build / "spotify": {"color.ini": "[cozyland]", "user.css": ":root {}", "theme.js": "ours()"},
                              self.paths.state / "sleek": {"user.css": SLEEK}}.items():
            folder.mkdir(parents=True)
            for name, text in files.items():
                (folder / name).write_text(text)
        self.ini = root / "config/spicetify/config-xpui.ini"
        self.ini.parent.mkdir(parents=True)
        self.calls: list[tuple[str, ...]] = []
        self.fails: set[str] = set()
        self.latest, self.online = "a" * 40, SLEEK
        (self.paths.state / "sleek" / "commit").write_text(self.latest)
        for patcher in (
            mock.patch.object(spotify, "_spicetify", self._run),
            mock.patch.object(spotify, "_get", self._get),
            mock.patch.object(spotify, "_restart", lambda: False),
            mock.patch.object(spotify.shutil, "which", return_value="/usr/bin/spicetify"),
            mock.patch.dict(os.environ),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop(spotify.BUSY, None)
        os.environ.pop("SPICETIFY_CONFIG", None)

    def _get(self, url: str, accept: str = "") -> str:
        if self.online is None:
            raise OSError("offline")
        return json.dumps([{"sha": self.latest}]) if "/commits?" in url else self.online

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

    def test_theme_puts_cozy_tokens_after_sleek(self) -> None:
        spotify.compose(self.paths)
        theme = self.paths.state / "spotify"
        css = (theme / "user.css").read_text()
        self.assertIn("border-radius: var(--cozy-rounding) !important; padding: 8px", css)
        self.assertIn(f"{spotify.BADGE}:not(.main-entityHeader-title) svg", css)
        self.assertTrue(css.endswith(":root {}"))
        self.assertEqual((theme / "theme.js").read_text(), "ours()")

    def test_update_follows_sleek(self) -> None:
        self._write(OURS)
        self._patched()
        self.assertEqual(spotify.update(self.paths), [])
        self.latest, self.online = "b" * 40, SLEEK + " newer {}"
        self.assertIn("aaaaaaa...bbbbbbb", spotify.update(self.paths)[0])
        self.assertEqual(self.calls, [("apply",)])
        self.assertIn("newer", (self.paths.state / "spotify" / "user.css").read_text())
        self.assertEqual(spotify.update(self.paths), [])

    def test_sleek_stays_when_offline_or_restructured(self) -> None:
        css = self.paths.state / "sleek" / "user.css"
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.latest, self.online = "b" * 40, "rewritten"
            self.assertIsNone(spotify._update_sleek(self.paths))
            self.online = None
            self.assertIsNone(spotify._update_sleek(self.paths))
        self.assertIn(spotify.HOOKS[0], said.getvalue())
        self.assertIn("offline", said.getvalue())
        self.assertEqual(css.read_text(), SLEEK)
        css.unlink()
        with self.assertRaisesRegex(CozyError, "offline"):
            spotify._update_sleek(self.paths)
        with self.assertRaisesRegex(CozyError, "cozy spotify fix"):
            spotify.compose(self.paths)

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
