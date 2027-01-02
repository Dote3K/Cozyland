import fcntl
import json
import os
import pty
import re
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
-Slq) printf '%s\\n' ${REPOS:-hyprland} ;;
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
        prelude = f'set -euo pipefail; repo="{ROOT}"; for part in common hardware packages aur; do ' \
                  'source "$repo/install/$part.sh"; done; assume_yes=true; '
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
        for args in (["--theme", "nope"], ["--apps", "nope"], ["--aur-helper", "nope"], ["--nope"], ["--theme"], []):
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

    def test_warns_only_when_the_repos_have_an_old_hyprland(self) -> None:
        stub = self.root / "bin" / "pacman"
        original = stub.read_text()
        for version, warned in (("0.55.4-1", True), ("0.57.0-1", False), ("0.100.1-1", False)):
            stub.write_text(original.replace('case "$1" in', f'case "$1" in\n-Si) echo "Version         : {version}" ;;'))
            output = self._install("--yes", "--dry-run").stdout
            self.assertEqual(f"needs Hyprland 0.57, your repos only have {version}" in output, warned, output)

    def test_app_settings_fill_in_only_what_is_missing(self) -> None:
        config = self.root / "config"
        config.mkdir()
        (config / "mimeapps.list").write_text("[Default Applications]\ntext/html=mine.desktop\n")
        (config / "chromium").mkdir()
        (self.root / "bin" / "xdg-mime").write_text('#!/bin/bash\necho "$*" >> "$LOG"\n')
        (self.root / "bin" / "xdg-mime").chmod(0o755)
        self._system(f'source "$repo/install/apps.sh"; config_home={config}; gtk_colors chromium; gtk_colors net.imput.helium; '
                     'open_with kitty.desktop text/html x-scheme-handler/http; open_with absent.desktop text/html')
        self.assertEqual(list((config / "chromium").iterdir()), [])
        preferences = config / "net.imput.helium" / "Default" / "Preferences"
        self.assertEqual(json.loads(preferences.read_text())["extensions"]["theme"]["system_theme"], 1)
        self.assertEqual((self.root / "log").read_text(), "default kitty.desktop x-scheme-handler/http\n")

    def test_helpers_get_their_own_flags(self) -> None:
        self.assertIn("--provides=no", self._system("helper_flags paru"))
        self.assertIn("--provides=false", self._system("helper_flags yay"))
        self.assertNotIn("--skipreview", self._system("helper_flags yay"))

    def test_helper_follows_what_is_installed(self) -> None:
        self.assertIn("AUR helper     paru", self._install("--yes", "--dry-run").stdout)
        self.assertIn("AUR helper     yay", self._install("--yes", "--dry-run", "--aur-helper", "yay").stdout)
        (self.root / "bin" / "paru").rename(self.root / "bin" / "yay")
        self.env["PATH"] = f"{self.root}/bin:{self._path_without('paru')}"
        self.assertIn("AUR helper     yay", self._install("--yes", "--dry-run").stdout)

    def _path_without(self, name: str) -> str:
        folder = self.root / "usr"
        folder.mkdir()
        for tool in Path("/usr/bin").iterdir():
            if tool.name != name:
                (folder / tool.name).symlink_to(tool)
        return str(folder)

    def test_app_list_is_well_formed(self) -> None:
        keys = []
        for line in read_list("apps.txt"):
            fields = [field.strip() for field in line.split("|")]
            self.assertEqual(len(fields), 5, line)
            self.assertIn(fields[4], ("yes", "no"), line)
            keys.append(fields[1].split()[0])
        self.assertEqual(len(keys), len(set(keys)))

    def _drive(self, keys: str, rows: int = 25, cols: int = 80) -> tuple[str, int]:
        pid, fd = pty.fork()
        if pid == 0:
            os.execve(ROOT / "install.sh", ["install.sh", "--dry-run"], self.env)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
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

        read_until("quit", 0)
        for key in keys:
            start = len(output)
            os.write(fd, key.encode())
            read_until("nothing was changed" if key == "q" or "Summary" in output[-9000:] and key == "\r" else "quit", start)
        return output, os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])

    def test_wizard_keeps_choices_and_changes_nothing(self) -> None:
        output, status = self._drive("k\r \rb\rj\r\r\r")
        self.assertEqual(status, 0)
        summary = output[output.rindex("Theme   "):]
        self.assertIn("Rosé Pine", summary)
        self.assertNotIn("Firefox", summary)
        self.assertIn("mpv", summary)
        self.assertIn("AUR helper     yay", summary)
        self._untouched()

    def test_wizard_always_shows_the_cursor(self) -> None:
        apps = len(read_list("apps.txt"))
        output, _ = self._drive("\r" + "j" * apps + "k" * apps + "q")
        frames = [f for f in output.split("\x1b[H") if "Apps  " in f and "q quit" in f]
        self.assertGreater(len(frames), 2 * apps)
        for frame in frames:
            self.assertIn("> [", frame)
            self.assertLessEqual(frame.count("\n"), 24)

    def test_wizard_in_full_color_fits_the_window(self) -> None:
        self.env |= {"TERM": "xterm-256color", "COLORTERM": "truecolor"}
        apps = len(read_list("apps.txt"))
        for rows, cols in ((26, 90), (60, 200)):
            output, status = self._drive("j\r" + "j" * apps + "\r\r\r\r", rows, cols)
            self.assertEqual(status, 0)
            for frame in output.split("\x1b[?2026h")[1:]:
                for row, col, text in re.findall(r"\x1b\[(\d+);(\d+)H([^\x1b]*(?:\x1b\[[\d;]*m[^\x1b]*)*)", frame):
                    width = len(re.sub(r"\x1b\[[\d;]*m", "", text))
                    self.assertLessEqual(int(row), rows)
                    self.assertLessEqual(int(col) + width - 1, cols)
        self._untouched()

    def test_every_theme_has_the_colors_the_wizard_uses(self) -> None:
        names = "bg bg_alt surface overlay fg fg_muted fg_subtle primary secondary accent warning".split()
        show = f'source "$repo/install/tui.sh"; tui_colors "$repo/themes"; for t in "$repo"/themes/*/; do t="$(basename "$t")"; ' \
               f'for c in {" ".join(names)}; do echo "$t.$c ${{TUI_COLORS[$t.$c]:-missing}}"; done; done'
        for line in self._system(show):
            self.assertRegex(line, r" \d+;\d+;\d+$")

    def test_wizard_can_be_left_at_once(self) -> None:
        output, status = self._drive("q")
        self.assertEqual(status, 0)
        self.assertIn("\x1b[?25h", output)
        self._untouched()


if __name__ == "__main__":
    unittest.main()
