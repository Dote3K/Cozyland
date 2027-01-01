import unittest
from unittest import mock

from cozy import services


class SyncTest(unittest.TestCase):
    def sync(self, old: dict, new: dict) -> list[str]:
        calls = []
        with (mock.patch.object(services.hypr, "in_session", return_value=True),
              mock.patch.object(services, "is_active", return_value=True),
              mock.patch.object(services, "_systemctl", side_effect=lambda *args: calls.append(" ".join(args))),
              mock.patch.object(services, "start", side_effect=lambda name, command: calls.append(f"start {name}: {command}"))):
            services.sync({"panel": old}, {"panel": new})
        return calls

    def test_a_new_command_replaces_the_unit(self) -> None:
        self.assertEqual(self.sync({"command": "a", "digest": "1"}, {"command": "b", "digest": "2"}),
                         ["stop cozy-panel.service", "start panel: b"])

    def test_new_files_only_restart_it(self) -> None:
        self.assertEqual(self.sync({"command": "a", "digest": "1"}, {"command": "a", "digest": "2"}),
                         ["restart cozy-panel.service"])


if __name__ == "__main__":
    unittest.main()
