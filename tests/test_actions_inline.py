import unittest

from cozy.actions import inline

COZY = "/dots/bin/cozy"


class InlineTest(unittest.TestCase):
    def test_a_plain_command_replaces_the_cozy_call_with_its_args(self) -> None:
        actions = {"launcher.close": "pkill -x rofi", "launcher.dmenu": "rofi -dmenu -i",
                   "clip": f"{COZY} action launcher.close || cliphist list | {COZY} action launcher.dmenu -p x"}
        self.assertEqual(inline(actions, COZY)["clip"], "pkill -x rofi || cliphist list | rofi -dmenu -i -p x")

    def test_a_compound_command_keeps_the_cozy_call(self) -> None:
        actions = {"launcher.drun": "pkill -x rofi || rofi -show drun", "open": f"{COZY} action launcher.drun"}
        self.assertEqual(inline(actions, COZY)["open"], f"{COZY} action launcher.drun")

    def test_an_unknown_action_is_left_alone(self) -> None:
        self.assertEqual(inline({"a": f"{COZY} action gone"}, COZY)["a"], f"{COZY} action gone")
