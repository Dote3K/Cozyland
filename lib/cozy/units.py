import hashlib
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import CozyError
from .config import read_toml
from .paths import Paths


@dataclass
class Unit:
    kind: str
    name: str
    dir: Path
    manifest: dict[str, Any]
    role: str | None = None
    style: str | None = None
    options: dict[str, Any] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return f"{self.role} ({self.name})" if self.role else self.name

    @property
    def packages(self) -> list[str]:
        return list(self.manifest.get("packages", []))

    @property
    def action_prefix(self) -> str:
        return self.role or self.name

    def template_dirs(self, paths: Paths) -> list[Path]:
        dirs = [self.dir / "templates"]
        if self.style:
            dirs.append(self.dir / "styles" / self.style)
        dirs.append(paths.config / "templates" / self.name)
        return dirs


def _options(unit_dir: Path, schema: dict[str, Any], given: dict[str, Any], label: str, warnings: list[str]) -> dict[str, Any]:
    options = {}
    for key, spec in schema.items():
        value = given.get(key, spec.get("default"))
        choices = spec.get("choices")
        if choices and value not in choices:
            warnings.append(f"{label}: option {key}={value!r} is not one of {choices}, using {spec.get('default')!r}")
            value = spec.get("default")
        options[key] = value
    for key in sorted(set(given) - set(schema)):
        warnings.append(f"{label}: unknown option {key!r}")
    return options


def _find_dirs(paths: Paths, *parts: str) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for base in paths.search:
        root = base.joinpath(*parts)
        if root.is_dir():
            for child in sorted(root.iterdir()):
                if child.is_dir():
                    found.setdefault(child.name, child)
    return found


def components(paths: Paths, config: dict[str, Any], warnings: list[str]) -> list[Unit]:
    units = []
    for role, role_dir in _find_dirs(paths, "components").items():
        role_meta = read_toml(role_dir / "role.toml") if (role_dir / "role.toml").exists() else {}
        choice = config.get(role, {})
        impl = choice.get("impl", role_meta.get("default"))
        if impl in (None, "none"):
            continue
        impls = _find_dirs(paths, "components", role)
        if impl not in impls or not (impls[impl] / "impl.toml").exists():
            warnings.append(f"{role}: unknown impl {impl!r}, available: {', '.join(sorted(impls))}")
            continue
        impl_dir = impls[impl]
        manifest = read_toml(impl_dir / "impl.toml")
        style = choice.get("style", manifest.get("default_style"))
        styles = impl_dir / "styles"
        if styles.is_dir() and not (styles / str(style)).is_dir():
            fallback = manifest.get("default_style")
            warnings.append(f"{role}: unknown style {style!r}, using {fallback!r}")
            style = fallback
        unit = Unit("component", impl, impl_dir, manifest, role=role, style=style if styles.is_dir() else None)
        unit.options = _options(impl_dir, manifest.get("options", {}), choice.get("options", {}), unit.label, warnings)
        missing = sorted(set(role_meta.get("actions", [])) - set(manifest.get("actions", {})))
        if missing:
            warnings.append(f"{unit.label}: missing required actions {', '.join(missing)}, skipped")
            continue
        units.append(unit)
    return units


def modules(paths: Paths, config: dict[str, Any], warnings: list[str]) -> list[Unit]:
    enable, disable = set(config.get("enable", [])), set(config.get("disable", []))
    available = {n: d for n, d in _find_dirs(paths, "modules").items() if (d / "module.toml").exists()}
    for name in sorted((enable | disable) - set(available)):
        warnings.append(f"unknown module {name!r}")
    units = []
    for name, module_dir in available.items():
        manifest = read_toml(module_dir / "module.toml")
        on = (manifest.get("default", False) or name in enable) and name not in disable
        if not on:
            continue
        unit = Unit("module", name, module_dir, manifest)
        given = config.get(name, {}) if isinstance(config.get(name), dict) else {}
        unit.options = _options(module_dir, manifest.get("options", {}), given, name, warnings)
        units.append(unit)
    return units


def drop_conflicts(units: list[Unit], warnings: list[str]) -> list[Unit]:
    active = {u.name for u in units}
    kept = []
    for unit in units:
        clash = sorted(set(unit.manifest.get("conflicts", [])) & active)
        if clash:
            warnings.append(f"{unit.label} conflicts with {', '.join(clash)}, skipped")
            active.discard(unit.name)
            continue
        kept.append(unit)
    return kept


def drop_unmet(units: list[Unit], warnings: list[str]) -> list[Unit]:
    roles = {u.role for u in units if u.role}
    kept = []
    for unit in units:
        lacking = sorted(set(unit.manifest.get("requires", [])) - roles)
        if lacking:
            warnings.append(f"{unit.label} disabled, it needs {', '.join(lacking)}")
            continue
        kept.append(unit)
    return kept


def missing_packages(names: list[str]) -> set[str]:
    if not names:
        return set()
    try:
        result = subprocess.run(["pacman", "-T", *names], capture_output=True, text=True)
    except FileNotFoundError as err:
        raise CozyError("pacman not found; cozyland only supports Arch-based systems") from err
    return set(result.stdout.split())


def drop_uninstalled(units: list[Unit], warnings: list[str], check=missing_packages,
                     helper: str | None = None) -> list[Unit]:
    missing = check(sorted({p for u in units for p in u.packages}))
    kept = []
    for unit in units:
        lacking = [p for p in unit.packages if p in missing]
        if lacking and unit.manifest.get("optional"):
            continue
        if lacking:
            if helper:
                how = f"install: {helper} -S"
            else:
                how = "install from the AUR:" if unit.manifest.get("aur") else "install: sudo pacman -S"
            warnings.append(f"{unit.label} disabled, {how} {' '.join(lacking)}")
            continue
        kept.append(unit)
    return kept


def digest(directory: Path, *extra: str) -> str:
    h = hashlib.sha256()
    for item in extra:
        h.update(item.encode() + b"\0")
    if directory.is_dir():
        for path in sorted(p for p in directory.rglob("*") if p.is_file() and p.suffix != ".pyc"):
            h.update(str(path.relative_to(directory)).encode() + b"\0" + path.read_bytes())
    return h.hexdigest()


def source_digest(unit_dir: Path, command: str) -> list[str]:
    # A service running a program from the dots must restart when an update changes that program.
    return [digest(Path(word).parent) for word in command.split() if word.startswith(f"{unit_dir}/")]
