import json
import os
import shlex
import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import CozyError, autostart, build, hypr, inject, pacman, services, stills, units
from .color import roles, scheme
from .actions import inline as inline_actions
from .actions import inline_json
from .config import load_icons, load_user_config, read_toml
from .luaser import to_lua_module
from .paths import Paths
from .render import RenderError, environment, render_string, render_tree
from .tokens import deep_merge, resolve_tokens


@dataclass
class Plan:
    theme: str
    tokens: dict[str, Any]
    units: list[units.Unit]
    warnings: list[str] = field(default_factory=list)
    icons: dict[str, str] = field(default_factory=dict)
    palette: str = "theme"


def load_theme(paths: Paths, name: str) -> dict[str, Any]:
    # A user theme with a shipped name is a partial override, so dots updates still reach it.
    layers = [base / "themes" / name / "theme.toml" for base in reversed(paths.search)]
    found = [path for path in layers if path.exists()]
    if not found:
        searched = ", ".join(str(base / "themes") for base in paths.search)
        raise CozyError(f"theme '{name}' not found (searched {searched})")
    theme: dict[str, Any] = {}
    for path in found:
        theme = deep_merge(theme, read_toml(path))
    return theme


def _recolor(paths: Paths, theme: dict[str, Any], config, warnings: list[str]) -> dict[str, Any]:
    from . import state

    if config.palette == "theme":
        return theme
    saved = state.load(paths).get("wallpaper", {}).get(config.theme)
    if not saved or not Path(saved).is_file():
        warnings.append(f"palette = \"{config.palette}\" needs a wallpaper; using the theme's colors until one is set")
        return theme
    shade = theme.get("gtk", {}).get("scheme", "dark")
    try:
        image = stills.still(Path(saved), paths.cache)
        colors = scheme.wallpaper_colors(image, config.palette, theme["colors"], shade, paths.cache / "palette")
    except CozyError as err:
        warnings.append(f"{err}; using the theme's colors")
        return theme
    return {**theme, "colors": colors}


def current_tokens(paths: Paths, config=None, warnings: list[str] | None = None) -> dict[str, Any]:
    config = config or load_user_config(paths.user_config)
    return resolve_tokens(_recolor(paths, load_theme(paths, config.theme), config, warnings if warnings is not None else []), config.vars)


def plan(paths: Paths, check_packages=units.missing_packages) -> Plan:
    config = load_user_config(paths.user_config)
    warnings: list[str] = []
    tokens = current_tokens(paths, config, warnings)
    selected = units.components(paths, config.components, warnings) + units.modules(paths, config.modules, warnings)
    selected = units.drop_conflicts(selected, warnings)
    selected = units.drop_uninstalled(selected, warnings, check_packages, pacman.aur_helper(paths))
    selected = units.drop_unmet(selected, warnings)
    return Plan(config.theme, tokens, selected, warnings, load_icons(paths), config.palette)


def bar_placement(p: Plan) -> tuple[str, str]:
    # (where corner panels go, which screen edge the bar sits on); floating bars send panels to the center.
    bar = next((u for u in p.units if u.role == "bar"), None)
    if bar is None:
        return "center", "top"
    table = bar.manifest.get("panels", {})
    sides = table.get("side", {})
    side = str(sides.get(bar.style, sides.get("default", "top"))).format(**bar.options)
    return ("center" if bar.style in table.get("floating", []) else side), side


def bar_button(p: Plan) -> str:
    # Which part of the bar holds the control center button: the "end" of it, or the "center".
    bar = next((u for u in p.units if u.role == "bar"), None)
    where = bar.manifest.get("panels", {}).get("button", {}) if bar else {}
    return where.get(bar.style, where.get("default", "end")) if bar else "center"


def _context(paths: Paths, p: Plan, unit: units.Unit) -> dict[str, Any]:
    return {
        **p.tokens,
        # base16 slots of the same colors, so templates written for tinted-theming work unchanged.
        "base16": roles.base16(p.tokens["colors"]),
        "syntax": roles.syntax(p.tokens["colors"]),
        "ui": roles.ui(p.tokens["colors"]),
        "theme": p.theme,
        "palette": p.palette,
        "icons": p.icons,
        "cozy": str(paths.dots / "bin" / "cozy"),
        "style": unit.style,
        "roles": {u.role: u.name for u in p.units if u.role},
        "popup": bar_placement(p)[0],
        "bar_side": bar_placement(p)[1],
        "bar_button": bar_button(p),
        "modules": [u.name for u in p.units if u.kind == "module"],
        "options": unit.options,
        "paths": {
            "build": str(paths.build),
            "unit": str(paths.build / unit.name),
            "dots": str(paths.dots),
            "unit_src": str(unit.dir),
            "config": str(paths.config),
            "home": str(Path.home()),
            "config_home": str(paths.config.parent),
            "data_home": os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share"),
            "state": str(paths.state),
        },
    }


def _validate(target: Path) -> list[str]:
    errors = []
    for path in sorted(p for p in target.rglob("*") if p.is_file()):
        rel = path.relative_to(target)
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        if "{{" in text:
            errors.append(f"{rel}: leftover template braces")
        if path.suffix in (".json", ".jsonc"):
            try:
                json.loads(text)
            except json.JSONDecodeError as err:
                errors.append(f"{rel}:{err.lineno}: {err.msg}")
    return errors


def _watched(watch: bool | str, out: Path) -> Path:
    # A name watches another unit's files instead: a Qt app only reads the colors the qt module writes when it starts.
    return out.parent / watch if isinstance(watch, str) else out if watch else Path("/nonexistent")


def render(paths: Paths, p: Plan) -> Path:
    target = build.create(paths.state)
    env = environment()
    defaults = paths.dots / "core" / "actions.toml"
    base = {"cozy": str(paths.dots / "bin" / "cozy"), "icons": p.icons, "paths": {"build": str(paths.build)}}
    actions = {k: render_string(env, v, base, f"core action {k}") for k, v in (read_toml(defaults) if defaults.exists() else {}).items()}
    service_specs: dict[str, dict[str, Any]] = {}
    load: list[str] = []
    injects: list[dict[str, Any]] = []
    on_apply: list[str] = []
    session_env: dict[str, str] = {}
    modes: dict[str, dict[str, str]] = {}
    hidden: list[str] = []
    popups: list[dict[str, Any]] = []
    try:
        for unit in p.units:
            context = _context(paths, p, unit)
            out = target / unit.name
            try:
                render_tree(env, unit.template_dirs(paths), out, context)
                for key, command in unit.manifest.get("actions", {}).items():
                    name = key if "." in key else f"{unit.action_prefix}.{key}"
                    actions[name] = render_string(env, command, context, f"{unit.label} action {key}")
                if "popup" in unit.manifest:
                    spec = unit.manifest["popup"]
                    close = actions.get(f"{unit.action_prefix}.{spec['close']}")
                    if close:
                        popups.append({"namespaces": list(spec["namespaces"]), "close": close,
                                       "close_on_window": bool(spec.get("close_on_window", False))})
                for spec in unit.manifest.get("services", []):
                    name = spec.get("name", unit.name)
                    command = render_string(env, spec["command"], context, f"{unit.label} service {name}")
                    service_specs[name] = {
                        "command": command,
                        "reload": spec.get("reload", "restart"),
                        "watch": _watched(spec.get("watch", True), out),
                        "code": units.source_digest(unit.dir, command),
                    }
                for i, command in enumerate(unit.manifest.get("on_apply", [])):
                    on_apply.append(render_string(env, command, context, f"{unit.label} on_apply {i}"))
                for key, value in unit.manifest.get("env", {}).items():
                    session_env[key] = render_string(env, str(value), context, f"{unit.label} env {key}")
                hidden += unit.manifest.get("hide_autostart", [])
                if "mode" in unit.manifest:
                    spec = unit.manifest["mode"]
                    modes[spec.get("name", unit.name)] = {
                        k: render_string(env, str(v), context, f"{unit.label} mode {k}") for k, v in spec.items() if k != "name"
                    }
                raw = unit.manifest.get("inject", [])
                for spec in [raw] if isinstance(raw, dict) else raw:
                    spec = dict(spec)
                    spec["line"] = render_string(env, spec["line"], context, f"{unit.label} inject")
                    spec["file"] = render_string(env, spec["file"], context, f"{unit.label} inject")
                    if "profiles" in spec:
                        spec["profiles"] = render_string(env, spec["profiles"], context, f"{unit.label} inject")
                    injects.append(spec)
                # For apps that cannot include another file: the whole file becomes a link into the build.
                for spec in unit.manifest.get("link", []):
                    injects.append({key: render_string(env, str(spec[key]), context, f"{unit.label} link")
                                    for key in ("file", "source")} | {"link": True})
                # For apps that watch the file itself: a link never changes, so they would miss a new build.
                for spec in unit.manifest.get("copy", []):
                    injects.append({key: render_string(env, str(spec[key]), context, f"{unit.label} copy")
                                    for key in ("file", "source")} | {"copy": True})
                for spec in unit.manifest.get("settings", []):
                    injects.append({"file": render_string(env, spec["file"], context, f"{unit.label} settings"),
                                    "settings": spec["values"]})
            except RenderError as err:
                raise CozyError(f"{unit.label}: {err}") from err
            if (unit.dir / "hypr.lua").exists():
                load.append(str(unit.dir / "hypr.lua"))
        if (paths.config / "actions.toml").exists():
            actions.update(read_toml(paths.config / "actions.toml"))
        actions = inline_actions(actions, base["cozy"])
        for path in (f for f in target.rglob("*.json*") if f.is_file()):
            text = path.read_text()
            if (direct := inline_json(text, actions, base["cozy"])) != text:
                path.write_text(direct)
        for spec in service_specs.values():
            spec["digest"] = units.digest(spec.pop("watch"), spec["command"], *spec.pop("code"))
        resolved = {
            "theme": p.theme,
            "tokens": p.tokens,
            "actions": actions,
            "services": [{"name": n, "command": s["command"]} for n, s in service_specs.items()],
            "load": load,
            "popups": popups,
            "options": {u.name: u.options for u in p.units if u.options},
        }
        (target / "resolved.lua").write_text(to_lua_module(resolved))
        services.write(target, service_specs)
        (target / "actions.json").write_text(json.dumps(actions, indent=2) + "\n")
        (target / "injects.json").write_text(json.dumps(injects, indent=2) + "\n")
        (target / "on_apply.json").write_text(json.dumps(on_apply, indent=2) + "\n")
        (target / "env.json").write_text(json.dumps(session_env, indent=2) + "\n")
        (target / "modes.json").write_text(json.dumps(modes, indent=2) + "\n")
        (target / "autostart.json").write_text(json.dumps(sorted(set(hidden))) + "\n")
        (target / "meta.json").write_text(json.dumps({"theme": p.theme, "roles": sorted(u.role for u in p.units if u.role)}) + "\n")
        errors = _validate(target) or hypr.verify(paths.dots, target)
        if errors:
            raise CozyError("the new build failed validation, keeping the current one:\n" + "\n".join(f"  {e}" for e in errors))
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return target


@dataclass
class Result:
    build: Path | None
    warnings: list[str]
    changes: list[str]


def _switch(paths: Paths, target: Path) -> list[str]:
    previous = build.current(paths.state)
    old = services.read(previous)
    build.activate(paths.state, target)
    hypr.reload()
    injects = _read_json(target / "injects.json", [])
    changes = _write_env(paths, _read_json(target / "env.json", {}))
    changes += autostart.sync(paths, _read_json(target / "autostart.json", []))
    changes += inject.apply_all(paths, injects) + services.sync(old, services.read(target))
    if hypr.in_session():
        changes += _run_on_apply(target)
        meta = _read_json(target / "meta.json", {})
        old_meta = _read_json(previous / "meta.json", {}) if previous else {}
        new_services = set(services.read(target)) - set(old)
        if "wallpaper" in meta.get("roles", []) and (meta.get("theme") != old_meta.get("theme") or new_services):
            # Detached: the first restore may download the theme's default wallpaper.
            subprocess.Popen([str(paths.dots / "bin" / "cozy"), "wallpaper", "restore"], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return changes


def _run_on_apply(target: Path) -> list[str]:
    changes = []
    for command in _read_json(target / "on_apply.json", []):
        if subprocess.run(command, shell=True, capture_output=True).returncode != 0:
            changes.append(f"failed: {command}")
    (target / "on_apply.done").touch()
    return changes


def finish_pending(paths: Paths) -> list[str]:
    # An apply outside a session, such as the installer's, has no desktop to talk to yet.
    with _lock(paths):
        target = build.current(paths.state)
        if target is None or (target / "on_apply.done").exists():
            return []
        return _run_on_apply(target)


def _write_env(paths: Paths, env: dict[str, str]) -> list[str]:
    # uwsm sources env.d at login; set-environment covers apps started before the next login.
    file = paths.config.parent / "uwsm" / "env.d" / "cozyland"
    text = "".join(f"export {k}={shlex.quote(v)}\n" for k, v in sorted(env.items()))
    if (file.read_text() if file.exists() else "") == text:
        return []
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    if hypr.in_session() and env:
        subprocess.run(["systemctl", "--user", "set-environment", *(f"{k}={v}" for k, v in env.items())], capture_output=True)
    return [f"updated session environment in {file}"]


def _read_json(path: Path, default: Any) -> Any:
    return json.loads(path.read_text()) if path.exists() else default


@contextmanager
def _lock(paths: Paths) -> Iterator[None]:
    import fcntl

    # Wallpaper changes re-apply in the background; quick successive changes must not swap builds concurrently.
    paths.state.mkdir(parents=True, exist_ok=True)
    with open(paths.state / "apply.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def apply(paths: Paths, dry_run: bool = False) -> Result:
    with _lock(paths):
        return _apply(paths, dry_run)


def _apply(paths: Paths, dry_run: bool) -> Result:
    p = plan(paths)
    target = render(paths, p)
    if dry_run:
        shutil.rmtree(target)
        return Result(None, p.warnings, [])
    changes = _switch(paths, target)
    build.prune(paths.state)
    changes += run_hook(paths, "post-apply", {"COZY_THEME": p.theme, "COZY_BUILD": str(target)})
    return Result(target, p.warnings, changes)


def run_hook(paths: Paths, name: str, env: dict[str, str]) -> list[str]:
    hook = paths.config / "hooks" / name
    if not hook.is_file() or not os.access(hook, os.X_OK):
        return []
    result = subprocess.run([str(hook)], env={**os.environ, **env}, capture_output=True, text=True, timeout=60)
    return [] if result.returncode == 0 else [f"hook {name} failed ({result.returncode}): {result.stderr.strip()[:200]}"]


def rollback(paths: Paths) -> Path:
    target = build.previous(paths.state)
    if target is None:
        raise CozyError("no previous build to roll back to")
    _switch(paths, target)
    return target
