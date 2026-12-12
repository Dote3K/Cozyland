import subprocess
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import modes, wallpaper
from .actions import load as load_actions
from .apply import load_icons
from .config import load_user_config
from .paths import Paths

# BACK: escape pressed; UP: an entry finished and the parent list should be shown again; AGAIN: redraw this list.
BACK, QUIT, AGAIN, UP = object(), object(), object(), object()


def notes_preview_lines() -> int:
    from .notes import PREVIEW_LINES

    return PREVIEW_LINES
EMOJI = Path("/usr/share/rofi-emoji/all_emojis.txt")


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
        import shlex

        return lambda: self.spawn(" ".join([shlex.quote(self.cozy), *map(shlex.quote, args)]))

    def choose(self, items: list[Item], prompt: str, grid: bool = False, custom: Callable[[str], object] | None = None,
               placeholder: str | None = None, lines: int = 1, delete: Callable[[Item], object] | None = None,
               matching: str | None = None, password: bool = False) -> object:
        key = "launcher.grid" if grid and "launcher.grid" in self.actions else "launcher.dmenu"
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
        if password:
            command += " -password"
        command += "" if custom else " -no-custom"
        command += "" if grid else f" -l {min(len(rows), 12) if custom else max(1, min(len(rows), 12))}"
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
            Item("Modules", self.i("puzzle"), children=self.modules),
            Item("Notes", self.i("note"), children=self.notes if "notes.edit" in self.actions else None, extra={
                "custom": self.add_note,
                "placeholder": "Search   Ctrl+Enter: add as note   Shift+Del: delete",
                # Fuzzy matching lets a long note match almost anything typed, hiding the "add" path.
                "options": {"lines": notes_preview_lines(), "delete": self.delete_note, "matching": "normal"},
            }),
            Item("Utilities", self.i("toolbox"), children=self.utilities),
            Item("Keybinds", self.i("keyboard"), children=self.keybinds),
            Item("Wi-Fi", self.i("wifi_4"), children=self.wifi if "network.menu" in self.actions else None),
            Item("Settings", self.i("settings"), children=self.settings),
            Item("Power", self.i("shutdown"), self.action("powermenu.open")),
        ]
        return [item for item in items if item.run or item.children]

    def wallpapers(self) -> list[Item]:
        theme = load_user_config(self.paths.user_config).theme
        return [Item(p.stem, image=str(p), run=self.cozy_cmd("wallpaper", str(p))) for p in wallpaper.images(theme)]

    def themes(self) -> list[Item]:
        current = load_user_config(self.paths.user_config).theme
        names = sorted({p.parent.name for base in self.paths.search for p in (base / "themes").glob("*/theme.toml")})
        mode = load_user_config(self.paths.user_config).palette
        labels = {"theme": "From the theme", "wallpaper": "From the wallpaper", "hybrid": "Theme, accents from the wallpaper"}
        colors = Item(f"Colors: {labels[mode].lower()}", self.i("brush"), children=lambda: [
            Item(label, self.i("check") if key == mode else self.i("brush"), self.cozy_cmd("set", "palette", key))
            for key, label in labels.items()
        ])
        return [colors] + [Item(n, self.i("check") if n == current else self.i("palette"), self.cozy_cmd("set", "theme", n))
                           for n in names]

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
            Item("Emoji", self.i("emoji"), children=self.emoji if "emoji.pick" in self.actions and EMOJI.exists() else None),
        ]
        return [item for item in items if item.run or item.children]

    def notes(self) -> list[Item]:
        from . import notes

        new = Item("New note", self.i("plus"), run=lambda: self.edit_note(notes.new_path()))
        return [new] + [Item(notes.preview(text), self.i("note"), run=lambda p=path: self.edit_note(p),
                             extra={"path": path}) for path, text in notes.load()]

    def edit_note(self, path: Path) -> object:
        import shlex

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
        items = []
        for line in EMOJI.read_text().splitlines():
            parts = line.split("\t")
            if len(parts) >= 4:
                items.append(Item(f"{parts[0]}  {parts[3]}", meta=" ".join(parts[1:]),
                                  run=lambda e=parts[0]: subprocess.run(["wl-copy"], input=e.encode())))
        return items

    def copy(self, entry: str) -> None:
        decoded = subprocess.run(["cliphist", "decode"], input=entry.encode(), capture_output=True).stdout
        subprocess.run(["wl-copy"], input=decoded)

    def wifi(self) -> list[Item]:
        from . import hypr, wifi

        def toggle(on: bool) -> object:
            wifi.set_enabled(on)
            if on:
                # The radio needs a moment before a scan returns anything.
                import time

                time.sleep(3)
            return BACK

        def join(net: "wifi.Network", password: str | None = None) -> object:
            hypr.notify(f"Connecting to {net.ssid}…")
            ok, message = wifi.connect(net, password)
            hypr.notify(f"Connected to {net.ssid}" if ok else f"Could not connect to {net.ssid}: {message}", error=not ok)
            return QUIT

        def signal(net: "wifi.Network") -> str:
            return self.i(f"wifi_{min(4, 1 + net.signal // 25)}")

        if not wifi.enabled():
            return [Item("Turn Wi-Fi on", self.i("wifi_off"), run=lambda: toggle(True)),
                    Item("Network connections", self.i("settings"), self.action("network.settings"))]
        items = []
        for net in wifi.networks():
            label = net.ssid + (f"  {self.i('lock')}" if net.secure and not net.active else "")
            if net.active:
                items.append(Item(f"{label}  {self.i('check')}", signal(net), children=lambda net=net: [
                    Item("Disconnect", self.i("close"), run=lambda: (wifi.disconnect(net), UP)[1]),
                    Item("Forget", self.i("trash"), run=lambda: (wifi.forget(net), UP)[1]),
                ]))
            elif net.secure and not net.known:
                items.append(Item(label, signal(net), children=lambda: [], extra={
                    "custom": lambda typed, net=net: join(net, typed),
                    "placeholder": f"Password for {net.ssid}",
                    "options": {"password": True},
                }))
            else:
                items.append(Item(label, signal(net), run=lambda net=net: join(net)))
        if not items:
            items.append(Item("No networks found", self.i("info"), run=lambda: BACK))
        return items + [
            Item("Rescan", self.i("refresh"), run=lambda: (wifi.networks(rescan=True), BACK)[1]),
            Item("Turn Wi-Fi off", self.i("wifi_off"), run=lambda: toggle(False)),
            Item("Network connections", self.i("settings"), self.action("network.settings")),
        ]

    def settings(self) -> list[Item]:
        terminal = self.actions.get("terminal.run")
        items = [
            Item("Edit cozyland.toml", self.i("pencil"),
                 (lambda: self.spawn(f"{terminal} ${{EDITOR:-nano}} {self.paths.user_config}")) if terminal else None),
            Item("Edit keybinds", self.i("keyboard"),
                 (lambda: self.spawn(f"{terminal} ${{EDITOR:-nano}} {self.paths.hypr_config / 'binds.lua'}")) if terminal else None),
            Item("Audio", self.i("volume_high"), self.action("audio.settings")),
            Item("Network connections", self.i("wifi_4"), self.action("network.settings")),
            Item("Bluetooth", self.i("bluetooth"), self.action("bluetooth.settings")),
            Item("Check installation", self.i("stethoscope"),
                 (lambda: self.spawn(f"{terminal} sh -c '{self.cozy} doctor; read -r -p \"Press Enter to close\" _'")) if terminal else None),
        ]
        return [item for item in items if item.run]


def run(paths: Paths, section: str | None = None) -> int:
    menu = Menu(paths)
    items = menu.root()
    if section:
        match = next((item for item in items if item.label.lower() == section.lower()), None)
        if match is None or match.children is None:
            raise SystemExit(f"cozy: unknown menu section {section!r}")
        menu.show(match.children, match.icon, grid=match.extra.get("grid", False),
                  custom=match.extra.get("custom"), placeholder=match.extra.get("placeholder"),
                  options=match.extra.get("options"))
        return 0
    menu.show(items, menu.i("menu"))
    return 0
