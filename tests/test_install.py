import fcntl
import os
import pty
import select
import struct
import subprocess
import tempfile
import termios
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STUBS = {
    "curl": "exit 0",
    "sudo": 'echo "sudo $*" >> "$LOG"; exit 1',
    "systemctl": "echo disabled; exit 1",
    "df": "echo Avail; echo 100G",
    "uname": "echo x86_64",
    "paru": "exit 1",
    "pacman": """case "$1" in
-T) shift; printf '%s\\n' "$@"; exit 127 ;;
-Slq) printf '%s\\n' $REPOS ;;
*) exit 1 ;;
esac""",
}


def read_list(name: str) -> list[str]:
    lines = (ROOT / "packages" / name).read_text().splitlines()
    return [line for line in lines if line.strip() and not line.startswith("#")]


class InstallTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "bin").mkdir()
        (self.root / "home").mkdir()
        for name, body in STUBS.items():
            stub = self.root / "bin" / name
            stub.write_text(f"#!/bin/bash\n{body}\n")
            stub.chmod(0o755)
        self.env = {"PATH": f"{self.root}/bin:/usr/bin", "HOME": f"{self.root}/home", "USER": "tester", "TERM": "linux",
                    "LANG": "C.UTF-8", "LOG": f"{self.root}/log", "PCI_ROOT": f"{self.root}/pci"}

    def _install(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([ROOT / "install.sh", *args], env=self.env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)

    def _system(self, script: str, **env: str) -> list[str]:
        prelude = f'set -euo pipefail; repo="{ROOT}"; die() {{ exit 1; }}; source "$repo/install/system.sh"; '
        result = subprocess.run(["bash", "-c", prelude + script], env=self.env | env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.split("\n")[:-1]

    def _untouched(self) -> None:
        self.assertEqual(list((self.root / "home").iterdir()), [])
        self.assertFalse((self.root / "log").exists())

    def test_dry_run_changes_nothing(self) -> None:
        result = self._install("--yes", "--dry-run", "--theme", "nord", "--apps", "zed,steam")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Nord", result.stdout)
        self.assertIn("Zed, Steam", result.stdout)
        self._untouched()

    def test_refuses_unknown_names_and_missing_terminal(self) -> None:
        for args in (["--theme", "nope"], ["--apps", "nope"], ["--nope"], ["--theme"], []):
            self.assertNotEqual(self._install(*args).returncode, 0, args)
        self._untouched()

    def test_packages_come_from_the_aur_only_when_repos_lack_them(self) -> None:
        show = 'resolve hyprland wlogout bibata-cursor-theme nothing; echo "${IN_REPOS[*]}|${IN_AUR[*]}|${NOWHERE[*]}"'
        self.assertEqual(self._system(show, REPOS="hyprland"), ["hyprland|wlogout bibata-cursor-theme-bin|nothing"])
        self.assertEqual(self._system(show, REPOS="hyprland wlogout bibata-cursor-theme"),
                         ["hyprland wlogout bibata-cursor-theme||nothing"])

    def test_graphics_driver_follows_the_card(self) -> None:
        def card(vendor: str, device: str) -> list[str]:
            folder = self.root / "pci" / "0000:01:00.0"
            folder.mkdir(parents=True, exist_ok=True)
            for name, value in (("class", "0x030000"), ("vendor", vendor), ("device", device)):
                (folder / name).write_text(value + "\n")
            return self._system("gpu_packages")

        self.assertEqual(card("0x1002", "0x1638"), ["mesa", "vulkan-radeon"])
        self.assertIn("vulkan-intel", card("0x8086", "0x9a49"))
        self.assertIn("nvidia-open-dkms", card("0x10de", "0x2484"))
        self.assertEqual(card("0x10de", "0x1b80"), ["mesa", "vulkan-nouveau"])

    def test_steam_gets_the_driver_of_the_card(self) -> None:
        stub = self.root / "bin" / "pacman"
        stub.write_text('#!/bin/bash\n[[ "$1" == -Qq && "$2" == vulkan-radeon ]]\n')
        self.assertEqual(self._system("steam_drivers"), ["lib32-vulkan-radeon"])
        stub.write_text("#!/bin/bash\nexit 1\n")
        self.assertEqual(self._system("steam_drivers"), ["vulkan-swrast", "lib32-vulkan-swrast"])

    def test_app_list_is_well_formed(self) -> None:
        keys = []
        for line in read_list("apps.txt"):
            fields = [field.strip() for field in line.split("|")]
            self.assertEqual(len(fields), 5, line)
            self.assertIn(fields[4], ("yes", "no"), line)
            keys.append(fields[1].split()[0])
        self.assertEqual(len(keys), len(set(keys)))

    def _drive(self, keys: str) -> tuple[str, int]:
        pid, fd = pty.fork()
        if pid == 0:
            os.execve(ROOT / "install.sh", ["install.sh", "--dry-run"], self.env)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 25, 80, 0, 0))
        output = ""

        def read_until(text: str, start: int) -> None:
            nonlocal output
            deadline = time.monotonic() + 20
            while text not in output[start:] and time.monotonic() < deadline:
                if select.select([fd], [], [], 0.2)[0]:
                    try:
                        output += os.read(fd, 65536).decode(errors="replace")
                    except OSError:
                        return
            self.assertIn(text, output[start:])

        read_until("q quit", 0)
        for key in keys:
            start = len(output)
            os.write(fd, key.encode())
            read_until("nothing was changed" if key == "q" or "Ready" in output[-4000:] and key == "\r" else "q quit", start)
        return output, os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])

    def test_wizard_keeps_choices_and_changes_nothing(self) -> None:
        output, status = self._drive("k\r \rb\r\r\r")
        self.assertEqual(status, 0)
        summary = output[output.rindex("Theme   "):]
        self.assertIn("Rosé Pine", summary)
        self.assertNotIn("Firefox", summary)
        self.assertIn("mpv", summary)
        self._untouched()

    def test_wizard_always_shows_the_cursor(self) -> None:
        apps = len(read_list("apps.txt"))
        output, _ = self._drive("\r" + "j" * apps + "k" * apps + "q")
        frames = [f for f in output.split("\x1b[H") if "Applications" in f and "q quit" in f]
        self.assertGreater(len(frames), 2 * apps)
        for frame in frames:
            self.assertIn("> [", frame)
            self.assertLessEqual(frame.count("\n"), 24)

    def test_wizard_can_be_left_at_once(self) -> None:
        output, status = self._drive("q")
        self.assertEqual(status, 0)
        self.assertIn("\x1b[?25h", output)
        self._untouched()


if __name__ == "__main__":
    unittest.main()
