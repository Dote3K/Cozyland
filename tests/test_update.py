import contextlib
import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from cozy import CozyError, migrate, update
from cozy.paths import Paths



def _paths(root: Path, dots: Path) -> Paths:
    return Paths(dots=dots, config=root / "config", state=root / "state", cache=root / "cache", hypr_config=root / "hypr")


class MigrateTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.dots = self.root / "dots"
        (self.dots / "migrations").mkdir(parents=True)
        self.paths = _paths(self.root, self.dots)
        self.log = self.root / "log"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, name: str, body: str = "") -> None:
        (self.dots / "migrations" / name).write_text(
            f"def migrate(paths):\n    open({str(self.log)!r}, 'a').write({name!r} + '\\n')\n{body}")

    def test_runs_pending_in_order_once(self) -> None:
        self.write("20261214000000-b.py")
        self.write("20261213000000-a.py")
        self.assertEqual(migrate.run_pending(self.paths), ["20261213000000-a", "20261214000000-b"])
        self.assertEqual(migrate.run_pending(self.paths), [])
        self.assertEqual(self.log.read_text().split(), ["20261213000000-a.py", "20261214000000-b.py"])

    def test_failure_stops_and_is_retried(self) -> None:
        self.write("1-ok.py")
        self.write("2-bad.py", "    raise ValueError('boom')\n")
        self.write("3-later.py")
        with self.assertRaises(CozyError) as caught:
            migrate.run_pending(self.paths)
        self.assertIn("2-bad.py failed: boom", str(caught.exception))
        self.assertEqual([m.stem for m in migrate.pending(self.paths)], ["2-bad", "3-later"])

    def test_mark_all_skips_everything_on_fresh_install(self) -> None:
        self.write("1-a.py")
        self.assertEqual(migrate.mark_all(self.paths), 1)
        self.assertEqual(migrate.run_pending(self.paths), [])
        self.assertFalse(self.log.exists())


@unittest.skipUnless(shutil.which("git"), "git not installed")
class PullTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.remote = self.root / "remote.git"
        self.work = self.root / "work"
        self.dots = self.root / "dots"
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote))
        self.git("clone", "-q", str(self.remote), str(self.work))
        self.commit(self.work, "a")
        self.git("-C", str(self.work), "push", "-q", "origin", "main")
        self.git("clone", "-q", str(self.remote), str(self.dots))
        self.paths = _paths(self.root, self.dots)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)

    def commit(self, repo: Path, name: str) -> None:
        (repo / name).write_text(name)
        self.git("-C", str(repo), "add", name)
        self.git("-C", str(repo), "commit", "-q", "-m", f"add {name}")

    def pull(self) -> str | None:
        with contextlib.redirect_stdout(io.StringIO()):
            return update.pull(self.paths)

    def test_up_to_date(self) -> None:
        self.assertIsNone(self.pull())

    def test_fast_forwards(self) -> None:
        self.commit(self.work, "b")
        self.git("-C", str(self.work), "push", "-q", "origin", "main")
        self.assertIsNotNone(self.pull())
        self.assertTrue((self.dots / "b").exists())

    def test_diverged_branch_changes_nothing(self) -> None:
        self.commit(self.work, "b")
        self.git("-C", str(self.work), "push", "-q", "origin", "main")
        self.commit(self.dots, "local")
        with self.assertRaises(CozyError), contextlib.redirect_stderr(io.StringIO()):
            self.pull()
        self.assertFalse((self.dots / "b").exists())

    def test_no_upstream_skips_pull(self) -> None:
        self.git("-C", str(self.dots), "branch", "-q", "--unset-upstream")
        self.assertIsNone(self.pull())

    def test_not_a_checkout(self) -> None:
        plain = self.root / "plain"
        plain.mkdir()
        with self.assertRaises(CozyError):
            update.pull(_paths(self.root, plain))
