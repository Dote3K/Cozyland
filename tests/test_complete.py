import argparse
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

DOTS = Path(__file__).resolve().parent.parent


class FishCompletionTest(unittest.TestCase):
    template = DOTS / "modules" / "fish" / "templates" / "cozy.fish"

    def test_every_command_with_arguments_is_completed(self) -> None:
        from cozy.cli import parser

        text = self.template.read_text()
        sub = next(a for a in parser()._actions if isinstance(a, argparse._SubParsersAction))
        helps = {choice.dest: choice.help for choice in sub._choices_actions}
        for name, command in sub.choices.items():
            if helps.get(name) == argparse.SUPPRESS:
                continue
            visible = [a for a in command._actions if a.help != argparse.SUPPRESS and not isinstance(a, argparse._HelpAction)]
            if visible:
                self.assertRegex(text, rf"(__cozy_at|seen_subcommand_from) {name}\b", f"no completion for cozy {name}")

    @unittest.skipUnless(shutil.which("fish"), "fish not installed")
    def test_parses(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".fish") as script:
            script.write(self.template.read_text().replace("{{ cozy }}", "cozy"))
            script.flush()
            self.assertEqual(subprocess.run(["fish", "-n", script.name]).returncode, 0)
