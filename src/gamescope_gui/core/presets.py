"""Goal-oriented presets: named bundles of option values that can be combined."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from gamescope_gui.core.schema import Option, SchemaError
from gamescope_gui.core.state import Monitor, State

_HOOK = re.compile(r"^\$(monitor_width|monitor_height|monitor_refresh)(?:\*(\d+(?:\.\d+)?))?$")
_PAIRS = (("output_width", "output_height"), ("nested_width", "nested_height"))


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    description: str
    values: dict[str, Any]
    # Only user presets (saved from the form) carry these; built-in presets set options only.
    extra_flags: dict[str, str] = field(default_factory=dict)
    other_launch_options: str = ""
    user: bool = False


def _validate_value(pid: str, opt: Option, value: Any) -> None:
    where = f"preset '{pid}': option '{opt.id}'"
    if isinstance(value, str) and value.startswith("$"):
        if not _HOOK.match(value):
            raise SchemaError(f"{where}: invalid monitor hook {value!r}")
        if opt.type != "int":
            raise SchemaError(f"{where}: monitor hooks need an int option")
    elif opt.type == "enum":
        allowed = [c.value for c in opt.choices]
        if str(value) not in allowed:
            raise SchemaError(f"{where}: value {value!r} is not one of {allowed}")
    elif opt.type == "bool":
        if not isinstance(value, bool):
            raise SchemaError(f"{where}: value must be true or false")
    elif opt.type == "int" and (isinstance(value, bool) or not isinstance(value, int)):
        raise SchemaError(f"{where}: value must be an integer")


def load_presets(options: list[Option], path: Path | None = None) -> list[Preset]:
    """Load and validate presets against the options; defaults to the packaged file."""
    if path is None:
        text = (resources.files("gamescope_gui") / "data" / "presets.yaml").read_text("utf-8")
    else:
        text = Path(path).read_text("utf-8")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise SchemaError(f"presets file is not valid YAML: {exc}") from exc
    if not isinstance(data, list):
        raise SchemaError("presets file must contain a list of presets")
    by_id = {o.id: o for o in options}
    presets: list[Preset] = []
    seen: set[str] = set()
    for raw in data:
        if not isinstance(raw, dict):
            raise SchemaError(f"preset entry is not a mapping: {raw!r}")
        pid = str(raw.get("id", "<missing id>"))
        for key in ("id", "name", "description", "values"):
            if key not in raw:
                raise SchemaError(f"preset '{pid}': missing field '{key}'")
        if pid in seen:
            raise SchemaError(f"preset '{pid}': duplicate id")
        seen.add(pid)
        values = raw["values"]
        if not isinstance(values, dict) or not values:
            raise SchemaError(f"preset '{pid}': field 'values' must be a non-empty mapping")
        for oid, value in values.items():
            if oid not in by_id:
                raise SchemaError(f"preset '{pid}': unknown option '{oid}'")
            _validate_value(pid, by_id[oid], value)
        for w, h in _PAIRS:
            if (w in values) != (h in values):
                raise SchemaError(f"preset '{pid}': '{w}' and '{h}' must be set together")
        presets.append(Preset(pid, str(raw["name"]), str(raw["description"]), dict(values)))
    return presets


def _hook(value: Any) -> re.Match[str] | None:
    """Monitor hook match, or None for a literal value.

    Built-in presets are validated at load time, but user presets store what was typed,
    so a path such as "$HOME/cursor.png" must stay a plain value."""
    return _HOOK.match(value) if isinstance(value, str) else None


def _resolve(value: Any, monitor: Monitor) -> Any:
    m = _hook(value)
    if m is None:
        return value
    base = getattr(monitor, m.group(1).removeprefix("monitor_"))
    if m.group(2) is None:
        return base
    return round(base * float(m.group(2)) / 2) * 2


def apply_preset(state: State, preset: Preset, monitor: Monitor | None) -> tuple[State, list[str]]:
    """Return a new state with the preset applied and the ids whose value was overridden."""
    values = dict(state.values)
    overridden: list[str] = []
    for oid, raw in preset.values.items():
        if monitor is None and _hook(raw) is not None:
            continue
        value = _resolve(raw, monitor) if monitor is not None else raw
        if oid in values and values[oid] != value:
            overridden.append(oid)
        values[oid] = value
    extra_flags = {**state.extra_flags, **preset.extra_flags}
    other = preset.other_launch_options or state.other_launch_options
    return (
        replace(state, values=values, extra_flags=extra_flags, other_launch_options=other),
        overridden,
    )
