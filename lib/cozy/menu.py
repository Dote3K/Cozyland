import re
import shlex
import shutil
import subprocess
import tomllib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import CozyError, modes, pacman, stills, wallpaper
from .actions import load as load_actions
from .config import load_icons, load_user_config
from .paths import Paths

# BACK: escape pressed; UP: an entry finished and the parent list should be shown again; AGAIN: redraw this list.
BACK, QUIT, AGAIN, UP = object(), object(), object(), object()


def notes_preview_lines() -> int:
    from .notes import PREVIEW_LINES

    return PREVIEW_LINES
LINES = 12
EMOJI = Path("/usr/share/rofi-emoji/all_emojis.txt")


def _page(command: str, default: int) -> int:
    theme = re.search(r"-theme (\S+)", command)
    if not theme or not Path(theme[1]).is_file():
        return default
    sizes = dict(re.findall(r"^\s*(columns|lines):\s*(\d+);", Path(theme[1]).read_text(), re.M))
    return int(sizes.get("columns", 1)) * int(sizes.get("lines", default))


@dataclass
class Item:
    label: str
    icon: str = ""
    run: Callable[[], object] | None = None
    children: Callable[[], list["Item"]] | None = None
    image: str | None = None
    meta: str = ""
    extra: dict = field(default_factory=dict)


class Menu:
    def __init__(self, paths: Paths) -> None:
        self.paths = paths
        self.icons = load_icons(paths)
        self.actions = load_actions(paths)
        self.cozy = str(paths.dots / "bin" / "cozy")

    def i(self, name: str) -> str:
        return self.icons.get(name, "")

    def spawn(self, command: str) -> None:
        subprocess.Popen(command, shell=True, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def action(self, name: str) -> Callable[[], None] | None:
        return (lambda: self.spawn(self.actions[name])) if name in self.actions else None

    def cozy_cmd(self, *args: str) -> Callable[[], None]:
        return lambda: self.spawn(" ".join([shlex.quote(self.cozy), *map(shlex.quote, args)]))

    def choose(self, items: list[Item], prompt: str, grid: bool = False, custom: Callable[[str], object] | None = None,
               placeholder: str | None = None, lines: int = 1, delete: Callable[[Item], object] | None = None,
               matching: str | None = None, launcher: str | None = None) -> object:
        key = "launcher.grid" if grid and "launcher.grid" in self.actions else "launcher.dmenu"
        if launcher in self.actions:
            key = launcher
        rows = []
        for item in items:
            text = f"{item.icon}  {item.label}" if item.icon and not item.image else item.label
            if item.image:
                text += f"\0icon\x1f{item.image}"
            elif item.meta:
                text += f"\0meta\x1f{item.meta}"
            rows.append(text)
        command = f"{self.actions[key]} -format 'i|f' -p '{prompt}'"
        if lines > 1:
            command += f" -sep $'\\x1e' -eh {lines}"
        if delete:
            command += " -kb-delete-entry '' -kb-custom-1 Shift+Delete"
        if matching:
            command += f" -matching {matching}"
        command += "" if custom else " -no-custom"
        command += "" if grid else f" -l {min(len(rows), LINES) if custom else max(1, min(len(rows), LINES))}"
        page = _page(self.actions[key], LINES)
        if len(rows) > (page if grid else max(page, LINES)):
            command += " -theme-str 'searchrow { children: [ inputbar, button-previous, button-next ]; }'"
        if placeholder:
            command += f" -theme-str 'entry {{ placeholder: \"{placeholder}\"; }}'"
        separator = "\x1e" if lines > 1 else "\n"
        result = subprocess.run(["bash", "-c", command], input=separator.join(rows), text=True, capture_output=True)
        if result.returncode == 1:
            return BACK
        index, _, typed = result.stdout.rstrip("\n").partition("|")
        if result.returncode == 10 and delete and index.isdigit():
            if items[int(index)].extra.get("path"):
                delete(items[int(index)])
            return AGAIN
        if result.returncode != 0 or not index.lstrip("-").isdigit():
            return QUIT
        if int(index) < 0:
            return custom(typed) if custom and typed.strip() else BACK
        return items[int(index)]

    def show(self, items: list[Item] | Callable[[], list[Item]], prompt: str, grid: bool = False,
             custom: Callable[[str], object] | None = None, placeholder: str | None = None,
             options: dict | None = None) -> object:
        while True:
            current = items() if callable(items) else items
            chosen = self.choose(current, prompt, grid, custom, placeholder, **(options or {}))
            if chosen is AGAIN:
                continue
            if chosen is BACK or chosen is QUIT:
                return chosen
            if chosen.children:
                outcome = self.show(chosen.children, chosen.icon or prompt, grid=chosen.extra.get("grid", False),
                                    custom=chosen.extra.get("custom"), placeholder=chosen.extra.get("placeholder"),
                                    options=chosen.extra.get("options"))
                if outcome is QUIT or outcome is None:
                    return QUIT
                continue
            outcome = chosen.run() if chosen.run else None
            if outcome is BACK:
                continue
            if outcome is UP:
                return BACK
            return None

    def root(self) -> list[Item]:
        items = [
            Item("Wallpaper", self.i("wallpaper"), children=self.wallpapers, extra={"grid": True}),
            Item("Theme", self.i("palette"), children=self.themes),
            Item("Style", self.i("brush"), children=self.styles),
            Item("Modes", self.i("tune"), children=self.modes),
            Item("Notes", self.i("note"), children=self.notes if "notes.edit" in self.actions else None, extra={
                "custom": self.add_note,
                "placeholder": "Search   Ctrl+Enter: add as note   Shift+Del: delete",
                # Fuzzy matching lets a long note match almost anything typed, hiding the "add" path.
                "options": {"lines": notes_preview_lines(), "delete": self.delete_note, "matching": "normal"},
            }),
            Item("Utilities", self.i("toolbox"), children=self.utilities),
            Item("Settings", self.i("settings"), children=self.settings),
            Item("Power", self.i("shutdown"), self.action("powermenu.open")),
        ]
        return [item for item in items if item.run or item.children]

    def wallpapers(self) -> list[Item]:
        theme = load_user_config(self.paths.user_config).theme
        images = wallpaper.images(theme)

        def preview(path: Path) -> Path | None:
            try:
                return stills.thumb(path, self.paths.cache)
            except CozyError:
                return None

        with ThreadPoolExecutor(max_workers=4) as pool:
            previews = list(pool.map(preview, images))
        items = [Item(path.stem, image=str(image), run=self.cozy_cmd("wallpaper", str(path)))
                 for path, image in zip(images, previews) if image]
        if len(items) < 2 and (self.paths.dots / "themes" / theme).is_dir():
            items.append(Item("Download more", self.i("download"), self.fetch_wallpapers))
        return items

    def fetch_wallpapers(self) -> None:
        cozy = shlex.quote(self.cozy)
        self.spawn(f"notify-send -t 3000 Wallpaper 'Downloading more for this theme'; "
                   f"{cozy} wallpaper fetch && exec {cozy} menu wallpaper")

    def themes(self) -> list[Item]:
        current = load_user_config(self.paths.user_config).theme
        names = sorted({p.parent.name for base in self.paths.search for p in (base / "themes").glob("*/theme.toml")})
        mode = load_user_config(self.paths.user_config).palette
        labels = {"theme": "From the theme", "wallpaper": "From the wallpaper", "hybrid": "Theme, accents from the wallpaper"}
        colors = Item(f"Colors: {labels[mode].lower()}", self.i("brush"), children=lambda: [
            Item(label, self.i("check") if key == mode else self.i("brush"), self.cozy_cmd("set", "palette", key))
            for key, label in labels.items()
        ])
        dirs = {n: next(base / "themes" / n for base in self.paths.search if (base / "themes" / n / "theme.toml").exists())
                for n in names}
        previews = {n: dirs[n] / "preview.png" for n in names}
        if not all(path.exists() for path in previews.values()):
            return [colors] + [Item(n, self.i("check") if n == current else self.i("palette"), self.cozy_cmd("set", "theme", n))
                               for n in names]
        pick = Item(f"Theme: {current}", self.i("palette"), extra={"grid": True}, children=lambda: [
            Item(f"{n} {self.i('check')}" if n == current else n, self.i("palette"), self.cozy_cmd("set", "theme", n),
                 image=str(previews[n]))
            for n in names
        ])
        return [pick, colors]

    def styles(self) -> list[Item]:
        chosen = load_user_config(self.paths.user_config).components
        items = []
        for impl in sorted(self.paths.dots.glob("components/*/*/impl.toml")):
            role, styles_dir = impl.parent.parent.name, impl.parent / "styles"
            styles = sorted(p.name for p in styles_dir.glob("*") if p.is_dir()) if styles_dir.is_dir() else []
            if len(styles) < 2:
                continue
            current = chosen.get(role, {}).get("style") or tomllib.loads(impl.read_text()).get("default_style")
            previews = {s: styles_dir / s / "preview.png" for s in styles}
            grid = all(path.exists() for path in previews.values())
            items.append(Item(
                f"{role}: {current}", self.i("brush"),
                children=lambda role=role, styles=styles, current=current, previews=previews, grid=grid: [
                    Item(f"{s} {self.i('check')}" if grid and s == current else s,
                         self.i("check") if s == current else self.i("brush"),
                         self.cozy_cmd("set", f"components.{role}.style", s),
                         image=str(previews[s]) if grid else None)
                    for s in styles
                ],
                extra={"grid": grid},
            ))
        return items or [Item("Every component has a single style for now", self.i("info"), run=lambda: BACK)]

    def modes(self) -> list[Item]:
        current = modes.active(self.paths)
        return [
            Item(spec.get("label", name), self.i("toggle_on") if current.get(name) else self.i("toggle_off"),
                 self.cozy_cmd("mode", name, "toggle"))
            for name, spec in sorted(modes.available(self.paths).items())
        ]

    def modules(self) -> list[Item]:
        config = load_user_config(self.paths.user_config).modules
        enable, disable = set(config.get("enable", [])), set(config.get("disable", []))
        items = []
        for manifest in sorted(self.paths.dots.glob("modules/*/module.toml")):
            name = manifest.parent.name
            on = (tomllib.loads(manifest.read_text()).get("default", False) or name in enable) and name not in disable
            items.append(Item(name, self.i("toggle_on") if on else self.i("toggle_off"),
                              self.cozy_cmd("module", "disable" if on else "enable", name)))
        return items

    def utilities(self) -> list[Item]:
        items = [
            Item("Screenshot region", self.i("region"), self.action("screenshot.region")),
            Item("Screenshot monitor", self.i("monitor"), self.action("screenshot.monitor")),
            Item("Screenshot all monitors", self.i("screenshot"), self.action("screenshot.all")),
            Item("Color picker", self.i("color_picker"), self.action("colorpicker.pick")),
            Item("Clipboard history", self.i("clipboard"), children=self.clipboard if "clipboard.pick" in self.actions else None),
            Item("Emoji", self.i("emoji"), children=self.emoji if "emoji.pick" in self.actions and EMOJI.exists() else None,
                 extra={"grid": True, "options": {"launcher": "launcher.emoji", "matching": "prefix"}}),
            Item("System monitor", self.i("chart"), self.action("sysmonitor.open")),
        ]
        return [item for item in items if item.run or item.children]

    def notes(self) -> list[Item]:
        from . import notes

        new = Item("New note", self.i("plus"), run=lambda: self.edit_note(notes.new_path()))
        return [new] + [Item(notes.preview(text), self.i("note"), run=lambda p=path: self.edit_note(p),
                             extra={"path": path}) for path, text in notes.load()]

    def edit_note(self, path: Path) -> object:
        # Runs in the foreground so the list comes back, updated, once the editor closes.
        subprocess.run(self.actions["notes.edit"].replace("{path}", shlex.quote(str(path))), shell=True)
        return BACK

    def add_note(self, text: str) -> object:
        from . import notes

        notes.add(text)
        return AGAIN

    def delete_note(self, item: Item) -> None:
        item.extra["path"].unlink(missing_ok=True)

    def keybinds(self) -> list[Item]:
        from .keybinds import rows

        return [Item(row, run=lambda: BACK) for row in rows()]

    def clipboard(self) -> list[Item]:
        entries = subprocess.run(["cliphist", "list"], capture_output=True, text=True).stdout.splitlines()
        if not entries:
            return [Item("Clipboard history is empty", self.i("info"), run=lambda: BACK)]
        return [Item(e.split("\t", 1)[-1][:120], run=lambda e=e: self.copy(e)) for e in entries]

    def emoji(self) -> list[Item]:
        items, seen = [], set()
        for line in EMOJI.read_text().splitlines():
            parts = line.split("\t")
            # Skin tone variants would fill the grid with near copies of every hand and person, and some
            # emoji are listed twice (with and without the presentation selector).
            if len(parts) < 5 or "skin tone" in parts[3] or parts[3] in seen:
                continue
            seen.add(parts[3])
            glyph, name, keywords = parts[0], parts[3], parts[4].replace(" | ", " ")
            items.append(Item(glyph, meta=f"{name} {keywords}",
                              run=lambda e=glyph: subprocess.run(["wl-copy"], input=e.encode())))
        return items

    def copy(self, entry: str) -> None:
        decoded = subprocess.run(["cliphist", "decode"], input=entry.encode(), capture_output=True).stdout
        subprocess.run(["wl-copy"], input=decoded)

    def in_terminal(self, command: str, hold: bool = False) -> Callable[[], None] | None:
        terminal = self.actions.get("terminal.run")
        if not terminal:
            return None
        if hold:
            command = f"sh -c '{command}; read -r -p \"Press Enter to close\" _'"
        return lambda: self.spawn(f"{terminal} {command}")

    def edit(self, path: Path) -> Callable[[], None] | None:
        return self.in_terminal(f"${{EDITOR:-nano}} {path}")

    def app(self, label: str, icon: str, command: str, package: str) -> Item:
        if shutil.which(command.split()[0]):
            return Item(label, self.i(icon), lambda: self.spawn(f"uwsm-app -- {command}"))
        return Item(f"{label}  (not installed)", self.i(icon), lambda: self.suggest_install(package))

    def suggest_install(self, package: str) -> None:
        # cozy never installs packages itself; the command lands in the clipboard instead.
        command = pacman.install_command(self.paths, package)
        subprocess.run(["wl-copy"], input=command.encode())
        self.spawn(f"notify-send -a cozyland 'Install {package}' '{command}  (copied to the clipboard)'")

    def settings(self) -> list[Item]:
        items = [
            self.app("Displays", "monitor", "nwg-displays", "nwg-displays"),
            Item("Sound", self.i("volume_high"), self.action("audio.settings")),
            Item("Network", self.i("wifi_4"), self.action("network.settings")),
            Item("Bluetooth", self.i("bluetooth"), self.action("bluetooth.settings")),
            Item("Keyboard and mouse", self.i("mouse"), self.edit(self.paths.hypr_config / "input.lua")),
            Item("Power and screen", self.i("speedometer"), children=self.power),
            Item("Avatar", self.i("account"), children=self.avatar),
            Item("Login screen", self.i("lock"), children=self.login),
            self.system_update(),
            Item("Kernels", self.i("linux"), (lambda: self.spawn("uwsm-app -- cachyos-kernel-manager"))
                 if shutil.which("cachyos-kernel-manager") else None),
            Item("Cozyland", self.i("distro"), children=self.cozyland),
        ]
        return [item for item in items if item and (item.run or item.children)]

    def cozyland(self) -> list[Item]:
        items = [
            Item("Modules", self.i("puzzle"), children=self.modules),
            Item("Keybinds", self.i("keyboard"), children=self.keybinds),
            Item("Edit cozyland.toml", self.i("pencil"), self.edit(self.paths.user_config)),
            Item("Edit keybinds", self.i("keyboard"), self.edit(self.paths.hypr_config / "binds.lua")),
            Item("Update cozyland", self.i("refresh"), self.in_terminal(f"{self.cozy} update", hold=True)),
            Item("Fix Spotify theme", self.i("music"), self.in_terminal(f"{self.cozy} spotify fix", hold=True)
                 if (self.paths.build / "spotify").is_dir() else None),
            Item("Check installation", self.i("stethoscope"), self.in_terminal(f"{self.cozy} doctor", hold=True)),
        ]
        return [item for item in items if item.run or item.children]

    def avatar(self) -> list[Item]:
        # Shown by SDDM and the control center; stored in AccountsService, never in the dots.
        return [
            Item("Choose an image", self.i("wallpaper"), self.cozy_cmd("avatar")),
            Item("Use the default avatar", self.i("account"), self.cozy_cmd("avatar", "--reset")),
        ]

    def login(self) -> list[Item]:
        from . import sddm

        if (self.paths.build / "sddm").is_dir() and sddm.status():
            return [Item("Set up the login screen", self.i("lock"), self.in_terminal(f"{self.cozy} sddm setup", hold=True))]
        return [
            Item("Use the desktop wallpaper", self.i("wallpaper"), self.cozy_cmd("sddm", "wallpaper", "desktop")),
            Item("Choose a picture or video", self.i("folder"), self.cozy_cmd("sddm", "wallpaper")),
            Item("Preview", self.i("monitor"), self.cozy_cmd("sddm", "preview")),
        ]

    def power(self) -> list[Item]:
        return [item for item in (self.power_mode(), *self.idle_items()) if item]

    def system_update(self) -> Item:
        from . import updates

        label = "Update system packages"
        if updates.available():
            if updates.stale(self.paths):
                self.cozy_cmd("updates", "--refresh")()
            count = updates.cached(self.paths)
            if count is not None:
                label += " (up to date)" if count == 0 else f" ({count})"
        command = f"{pacman.upgrade_command(self.paths)}; {self.cozy} updates --refresh >/dev/null"
        return Item(label, self.i("package"), self.in_terminal(command, hold=True))

    def power_mode(self) -> Item | None:
        if not shutil.which("powerprofilesctl"):
            return None
        listing = subprocess.run(["powerprofilesctl", "list"], capture_output=True, text=True).stdout
        profiles = re.findall(r"^(\*?)\s*([\w-]+):\s*$", listing, re.M)
        if not profiles:
            return None
        current = next((name for star, name in profiles if star), "")

        def choose(name: str) -> object:
            subprocess.run(["powerprofilesctl", "set", name])
            return UP

        return Item(f"Power mode: {current}", self.i("speedometer"), children=lambda: [
            Item(name, self.i("check") if name == current else self.i("speedometer"), lambda n=name: choose(n))
            for _, name in profiles
        ])

    def idle_items(self) -> list[Item]:
        impl = next(self.paths.dots.glob("components/idle/*/impl.toml"), None)
        if impl is None:
            return []
        defaults = {k: v.get("default") for k, v in tomllib.loads(impl.read_text()).get("options", {}).items()}
        given = load_user_config(self.paths.user_config).components.get("idle", {}).get("options", {})
        current = {**defaults, **given}

        def label(seconds: int) -> str:
            return "never" if not seconds else f"{seconds // 60} min"

        def set_idle(values: dict[str, int]) -> object:
            from .settings import set_value

            for key, value in values.items():
                set_value(self.paths, f"components.idle.options.{key}", value)
            self.cozy_cmd("apply")()
            return UP

        # Dimming and the screen turning off follow the lock time, so one choice sets all three.
        lock = Item(f"Lock screen after: {label(current.get('lock') or 0)}", self.i("timer"), children=lambda: [
            Item(label(m * 60), self.i("check") if (current.get("lock") or 0) == m * 60 else self.i("timer"),
                 lambda m=m: set_idle({"dim": m * 30, "lock": m * 60, "screen_off": m * 60 + 30 if m else 0}))
            for m in (2, 5, 10, 15, 30, 0)
        ])
        suspend = Item(f"Sleep after: {label(current.get('suspend') or 0)}", self.i("sleep"), children=lambda: [
            Item(label(m * 60), self.i("check") if (current.get("suspend") or 0) == m * 60 else self.i("sleep"),
                 lambda m=m: set_idle({"suspend": m * 60}))
            for m in (15, 30, 60, 120, 0)
        ])
        return [lock, suspend]

    def sections(self) -> dict[str, Item]:
        # Sections nested under Settings stay reachable by name, e.g. `cozy menu modules`.
        found = {}
        for item in self.root():
            if item.children:
                found.setdefault(item.label.lower(), item)
        for item in self.cozyland() + self.utilities():
            if item.children:
                found.setdefault(item.label.lower().split(" ")[0], item)
        return found


def run(paths: Paths, section: str | None = None) -> int:
    menu = Menu(paths)
    if section:
        match = menu.sections().get(section.lower())
        if match is None:
            raise SystemExit(f"cozy: unknown menu section {section!r}")
        menu.show(match.children, match.icon, grid=match.extra.get("grid", False),
                  custom=match.extra.get("custom"), placeholder=match.extra.get("placeholder"),
                  options=match.extra.get("options"))
        return 0
    menu.show(menu.root(), menu.i("menu"))
    return 0
