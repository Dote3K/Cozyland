import filecmp
import grp
import json
import os
import pwd
import shutil
import subprocess
import sys
from pathlib import Path

from . import CozyError, inject, stills
from .paths import Paths

# The greeter runs as the sddm user, which cannot read home; this folder is the user's but readable by all.
ROOT = Path("/var/lib/cozyland/sddm")
THEME = ROOT / "themes" / "cozy"
CONF = Path("/etc/sddm.conf.d/cozyland.conf")
CONF_TEXT = f"""# Written by `cozy sddm setup`. The theme folder belongs to you, so `cozy apply` updates it without sudo.
[Theme]
Current={THEME.name}
ThemeDir={THEME.parent}
"""
# Written by sync, not rendered: they change with the wallpaper, not with the build.
OWN = {"theme.conf.user", "cozy.json"}


def ready() -> bool:
    return CONF.exists() and CONF.read_text() == CONF_TEXT and os.access(ROOT, os.W_OK)


def _enabled_manager() -> str:
    link = Path("/etc/systemd/system/display-manager.service")
    return link.resolve().stem if link.exists() else ""


def _confirm(question: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        return False
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def setup(paths: Paths, assume_yes: bool = False) -> list[str]:
    if not shutil.which("sddm"):
        raise CozyError("SDDM is not installed; install: sudo pacman -S --needed sddm")
    user = pwd.getpwuid(os.getuid())
    group = grp.getgrgid(user.pw_gid).gr_name
    steps = []
    if not (ROOT.is_dir() and ROOT.stat().st_uid == user.pw_uid):
        steps += [f"install -d -m 755 {ROOT.parent}", f"install -d -m 755 -o {user.pw_name} -g {group} {ROOT}"]
    if not (CONF.exists() and CONF.read_text() == CONF_TEXT):
        steps.append(f"install -D -m 644 /dev/stdin {CONF}")
    manager = _enabled_manager()
    if manager != "sddm":
        if not manager:
            steps.append("systemctl enable sddm.service")
        elif _confirm(f"{manager} is your login screen now. Switch to SDDM?", assume_yes):
            steps.append("systemctl enable --force sddm.service")
        else:
            print(f"cozy: keeping {manager}; switch later with: sudo systemctl enable --force sddm.service")
    done = []
    if steps:
        if not sys.stdin.isatty() and subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode != 0:
            raise CozyError("the login screen needs sudo once; run in a terminal: cozy sddm setup")
        print("cozy: setting up the login screen needs root once; cozy runs this with sudo (enter your password):")
        for step in steps:
            print(f"    {step}")
        script = " && ".join(steps)
        if subprocess.run(["sudo", "sh", "-c", script], input=CONF_TEXT, text=True).returncode != 0:
            raise CozyError("sudo failed; nothing else was changed")
        inject.record(paths.state / "touched.toml", CONF, None)
        done.append(f"set up the login screen in {ROOT}")
    return done + sync(paths)


def _same(a: Path, b: Path) -> bool:
    if not b.exists():
        return False
    sa, sb = a.stat(), b.stat()
    return sa.st_size == sb.st_size and sa.st_mtime_ns == sb.st_mtime_ns


def _place(source: Path, target: Path, *, compare: bool = False) -> bool:
    if compare and target.exists() and filecmp.cmp(source, target, shallow=False):
        return False
    if not compare and _same(source, target):
        return False
    staging = target.with_name(f".{target.name}.new")
    # A reflink on btrfs and other CoW filesystems: a wallpaper video costs no extra disk.
    done = subprocess.run(["cp", "--reflink=auto", "--preserve=timestamps", str(source), str(staging)],
                          capture_output=True, text=True)
    if done.returncode != 0:
        staging.unlink(missing_ok=True)
        raise CozyError(f"could not copy {source} for the login screen: {done.stderr.strip()}")
    staging.chmod(0o644)
    staging.replace(target)
    return True


def _write(target: Path, text: str) -> bool:
    if target.exists() and target.read_text() == text:
        return False
    staging = target.with_name(f".{target.name}.new")
    staging.write_text(text)
    staging.chmod(0o644)
    staging.replace(target)
    return True


def wallpaper(paths: Paths, choice: str) -> Path | None:
    if choice == "desktop":
        for name in ("wallpaper-source", "wallpaper"):
            link = paths.state / name
            if link.exists():
                return link.resolve()
        return None
    path = Path(choice).expanduser()
    if not path.is_file():
        raise CozyError(f"login wallpaper {path} does not exist")
    return path.resolve()


def sync(paths: Paths, theme: Path = THEME) -> list[str]:
    source = paths.build / "sddm"
    if not source.is_dir() or (theme == THEME and not ready()):
        return []
    settings = json.loads((source / "cozy.json").read_text())
    theme.mkdir(parents=True, exist_ok=True)
    changed = []
    keep = set(OWN)
    for file in sorted(p for p in source.iterdir() if p.is_file() and p.name not in OWN):
        keep.add(file.name)
        if _place(file, theme / file.name, compare=True):
            changed.append(file.name)
    image = wallpaper(paths, settings["wallpaper"])
    conf = "[General]\n"
    if image:
        kind = "video" if stills.is_video(image) else "animated" if stills.is_animated(image) else "image"
        name = f"background{image.suffix.lower()}"
        keep.add(name)
        if _place(image, theme / name):
            changed.append(name)
        conf += f"background={name}\nkind={kind}\n"
        if kind != "image":
            keep.add("still.png")
            _place(stills.still(image, paths.cache), theme / "still.png")
            conf += "still=still.png\n"
    if _write(theme / "theme.conf.user", conf):
        changed.append("theme.conf.user")
    for old in theme.iterdir():
        if old.is_file() and old.name not in keep:
            old.unlink()
    return [f"login screen: updated {', '.join(changed)}"] if changed else []


def status() -> str:
    if not shutil.which("sddm"):
        return "SDDM is not installed"
    if not ready():
        return "the login screen is not set up: cozy sddm setup"
    return ""



def preview(paths: Paths) -> None:
    if not (paths.build / "sddm").is_dir():
        raise CozyError("the login component is off")
    if not shutil.which("sddm-greeter-qt6"):
        raise CozyError("SDDM is not installed; install: sudo pacman -S --needed sddm")
    # Test mode runs as you, so before setup the preview can live in your cache.
    theme = THEME if ready() else paths.cache / "sddm-preview"
    sync(paths, theme)
    subprocess.run(["sddm-greeter-qt6", "--test-mode", "--theme", str(theme)])


def pick() -> Path | None:
    from .avatar import PICKER
    from .wallpaper import pictures_dir

    start = pictures_dir() / "Wallpapers"
    result = subprocess.run([sys.executable, str(PICKER), "Choose the login wallpaper",
                             str(start if start.is_dir() else Path.home()), "--videos"], capture_output=True, text=True)
    chosen = result.stdout.strip()
    return Path(chosen) if result.returncode == 0 and chosen else None
