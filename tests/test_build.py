import json
import tempfile
import time
import unittest
from pathlib import Path

from cozy import build
from cozy.apply import finish_pending
from cozy.paths import Paths


class BuildTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.state = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def make(self, name: str) -> Path:
        path = self.state / f"build.{name}"
        path.mkdir()
        return path

    def test_activate_swaps_symlink(self) -> None:
        first, second = self.make("1"), self.make("2")
        build.activate(self.state, first)
        self.assertEqual(build.current(self.state), first)
        build.activate(self.state, second)
        self.assertEqual(build.current(self.state), second)
        self.assertEqual(build.previous(self.state), first)

    def test_prune_keeps_active_and_one_other(self) -> None:
        dirs = [self.make(str(i)) for i in range(4)]
        build.activate(self.state, dirs[1])
        build.prune(self.state, keep=2)
        self.assertEqual(build.builds(self.state), [dirs[1], dirs[3]])

    def test_create_names_sort_by_time(self) -> None:
        a = build.create(self.state)
        time.sleep(1.1)
        b = build.create(self.state)
        self.assertLess(a.name, b.name)

    def test_no_previous_without_active(self) -> None:
        self.make("1")
        self.assertIsNone(build.previous(self.state))

    def test_apply_steps_missed_outside_a_session_run_once(self) -> None:
        target, log = self.make("1"), self.state / "log"
        (target / "on_apply.json").write_text(json.dumps([f"echo ran >> {log}"]))
        build.activate(self.state, target)
        paths = Paths(dots=self.state, config=self.state, state=self.state, cache=self.state, hypr_config=self.state)
        self.assertEqual(finish_pending(paths), [])
        self.assertEqual(finish_pending(paths), [])
        self.assertEqual(log.read_text(), "ran\n")


if __name__ == "__main__":
    unittest.main()
