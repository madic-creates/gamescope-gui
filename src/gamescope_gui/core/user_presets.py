"""User presets: the current settings saved by name as JSON under the config directory."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from gamescope_gui.core.presets import Preset
from gamescope_gui.core.schema import Option
from gamescope_gui.core.state import State

FORMAT_VERSION = 1


def user_presets_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "gamescope-gui" / "presets"


def _slug(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return slug or "preset"


def _candidates(name: str, directory: Path) -> list[Path]:
    """Plain slug path first, then the hashed fallback used on slug collisions."""
    slug = _slug(name)
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
    return [directory / f"{slug}.json", directory / f"{slug}-{digest}.json"]


def _read(path: Path) -> dict[str, Any]:
    """Parse a preset file; ValueError if corrupt or of an unknown format."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"corrupt preset {path.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"corrupt preset {path.name}: not an object")  # noqa: TRY004 (callers catch ValueError)
    if data.get("format") != FORMAT_VERSION:
        raise ValueError(f"unsupported preset format in {path.name}: {data.get('format')!r}")
    if not isinstance(data.get("name"), str) or not isinstance(data.get("state"), dict):
        raise ValueError(f"corrupt preset {path.name}: missing name or state")  # noqa: TRY004 (callers catch ValueError)
    return data


def _owner(path: Path) -> str | None:
    """Display name stored in an existing, valid preset file (None if absent or invalid)."""
    if not path.is_file():
        return None
    try:
        return _read(path)["name"]
    except (ValueError, OSError):
        return None


def _find(name: str, directory: Path) -> Path | None:
    for path in _candidates(name, directory):
        if _owner(path) == name:
            return path
    return None


def save_user_preset(name: str, state: State, directory: Path | None = None) -> Path:
    directory = directory or user_presets_dir()
    directory.mkdir(parents=True, exist_ok=True)
    target = _find(name, directory)
    if target is None:
        plain, hashed = _candidates(name, directory)
        # Never replace a different preset's file, nor silently clobber a corrupt one.
        target = hashed if plain.exists() else plain
    payload = {"name": name, "state": state.to_dict(), "format": FORMAT_VERSION}
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".preset-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return target


def load_user_preset(name: str, directory: Path | None = None) -> State:
    directory = directory or user_presets_dir()
    path = _find(name, directory)
    if path is None:
        # Surface corruption / unknown format of the plain-slug file as ValueError.
        plain = _candidates(name, directory)[0]
        if plain.is_file():
            _read(plain)
        raise FileNotFoundError(f"no saved preset named {name!r}")
    return State.from_dict(_read(path)["state"])


def list_user_preset_names(directory: Path | None = None) -> list[str]:
    directory = directory or user_presets_dir()
    if not directory.is_dir():
        return []
    names = []
    for path in directory.glob("*.json"):
        try:
            names.append(_read(path)["name"])
        except (ValueError, OSError):
            continue
    return sorted(names)


def delete_user_preset(name: str, directory: Path | None = None) -> None:
    path = _find(name, directory or user_presets_dir())
    if path is not None:
        path.unlink(missing_ok=True)


USER_PRESET_PREFIX = "user:"


def _describe_value(option: Option, value: Any) -> str:
    if option.type == "bool":
        return "on" if value else "off"
    if option.type == "enum":
        for choice in option.choices:
            if choice.value == value:
                return choice.label
    return str(value)


def describe_state(options: list[Option], state: State) -> str:
    """Plain-language summary of what applying this saved state will set."""
    by_id = {o.id: o for o in options}
    parts = []
    for oid, value in state.values.items():
        option = by_id.get(oid)
        label = option.label if option else oid
        parts.append(f"{label}: {_describe_value(option, value) if option else value}")
    parts += [f"{flag} {value}".strip() for flag, value in state.extra_flags.items()]
    text = "Your saved preset. "
    text += "Sets " + ", ".join(parts) + "." if parts else "It sets no options."
    if state.other_launch_options:
        text += f" Other launch options: {state.other_launch_options}"
    return text


def load_user_presets(options: list[Option], directory: Path | None = None) -> list[Preset]:
    """All saved user presets as Preset objects, sorted by name; unreadable files are skipped."""
    directory = directory or user_presets_dir()
    presets = []
    for name in list_user_preset_names(directory):
        try:
            state = load_user_preset(name, directory)
        except (ValueError, OSError):
            continue
        presets.append(
            Preset(
                id=USER_PRESET_PREFIX + name,
                name=name,
                description=describe_state(options, state),
                values=dict(state.values),
                extra_flags=dict(state.extra_flags),
                other_launch_options=state.other_launch_options,
                user=True,
            )
        )
    return presets
