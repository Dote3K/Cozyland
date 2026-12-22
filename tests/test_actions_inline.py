import json
import unittest

from cozy.actions import inline, inline_json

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


class InlineJsonTest(unittest.TestCase):
    ACTIONS = {"drun": "pkill -x rofi || rofi -run-command 'x {cmd}' -p \"a\\b\""}

    def test_a_click_handler_runs_the_command_itself(self) -> None:
        text = json.dumps({"on-click": f"{COZY} action drun"})
        self.assertEqual(json.loads(inline_json(text, self.ACTIONS, COZY)), {"on-click": self.ACTIONS["drun"]})

    def test_a_call_may_follow_a_finished_command(self) -> None:
        text = json.dumps({"command": f"swaync-client -cp; {COZY} action drun"})
        self.assertEqual(json.loads(inline_json(text, self.ACTIONS, COZY))["command"],
                         f"swaync-client -cp; {self.ACTIONS['drun']}")

    def test_calls_that_could_change_meaning_are_left_alone(self) -> None:
        for command in (f"{COZY} action drun && next", f"{COZY} action drun arg", f"first && {COZY} action drun",
                        f"{COZY} action gone"):
            text = json.dumps({"on-click": command})
            self.assertEqual(inline_json(text, self.ACTIONS, COZY), text)
