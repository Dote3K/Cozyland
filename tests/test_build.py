import tempfile
import time
import unittest
from pathlib import Path

from cozy import build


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


if __name__ == "__main__":
    unittest.main()
