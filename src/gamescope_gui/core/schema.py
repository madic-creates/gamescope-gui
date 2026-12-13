"""Option schema: dataclasses and a validating YAML loader."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Literal

import yaml

CATEGORIES: tuple[str, ...] = (
    "Resolution",
    "Upscaling",
    "Frame rate",
    "Window",
    "Input",
    "HDR",
    "Overlay",
    "Advanced",
)

DETECT_HOOKS = {"monitor_width", "monitor_height", "monitor_refresh"}

TYPES = ("bool", "int", "float", "enum", "string", "path")
LEVELS = ("basic", "advanced")


class SchemaError(ValueError):
    """Raised when an options file is invalid. Message names the option id and field."""


@dataclass(frozen=True)
class Choice:
    value: str
    label: str
    description: str


@dataclass(frozen=True)
class Option:
    id: str
    flag: str
    short: str | None
    type: Literal["bool", "int", "float", "enum", "string", "path"]
    label: str
    summary: str
    explanation: str
    when_to_use: str
    category: str
    level: Literal["basic", "advanced"]
    default: Any = None
    min: float | None = None
    max: float | None = None
    step: float | None = None
    choices: tuple[Choice, ...] = ()
    warnings: tuple[str, ...] = ()
    since: str | None = None
    until: str | None = None
    requires: tuple[str, ...] = ()
    detect_default: str | None = None


_REQUIRED = (
    "id",
    "flag",
    "type",
    "label",
    "summary",
    "explanation",
    "when_to_use",
    "category",
    "level",
)
_OPTIONAL = (
    "short",
    "default",
    "min",
    "max",
    "step",
    "choices",
    "warnings",
    "since",
    "until",
    "requires",
    "detect_default",
)
_CHOICE_FIELDS = ("value", "label", "description")


def _parse_choices(oid: str, raw: Any) -> tuple[Choice, ...]:
    if not isinstance(raw, list):
        raise SchemaError(f"option '{oid}': field 'choices' must be a list")
    out = []
    for item in raw:
        if not isinstance(item, dict) or set(item) != set(_CHOICE_FIELDS):
            raise SchemaError(
                f"option '{oid}': field 'choices' entries need exactly {_CHOICE_FIELDS}"
            )
        out.append(Choice(**{k: str(item[k]) for k in _CHOICE_FIELDS}))
    return tuple(out)


def _parse_option(raw: Any) -> Option:
    if not isinstance(raw, dict):
        raise SchemaError(f"option entry is not a mapping: {raw!r}")
    oid = str(raw.get("id", "<missing id>"))
    for key in raw:
        if key not in _REQUIRED and key not in _OPTIONAL:
            raise SchemaError(f"option '{oid}': unknown field '{key}'")
    for key in _REQUIRED:
        if key not in raw:
            raise SchemaError(f"option '{oid}': missing field '{key}'")
    if raw["type"] not in TYPES:
        raise SchemaError(
            f"option '{oid}': field 'type' must be one of {TYPES}, got {raw['type']!r}"
        )
    if raw["level"] not in LEVELS:
        raise SchemaError(f"option '{oid}': field 'level' must be one of {LEVELS}")
    if raw["category"] not in CATEGORIES:
        raise SchemaError(f"option '{oid}': field 'category' unknown: {raw['category']!r}")
    detect = raw.get("detect_default")
    if detect is not None and detect not in DETECT_HOOKS:
        raise SchemaError(
            f"option '{oid}': field 'detect_default' must be one of {sorted(DETECT_HOOKS)}"
        )
    choices = _parse_choices(oid, raw["choices"]) if "choices" in raw else ()
    if raw["type"] == "enum" and not choices:
        raise SchemaError(f"option '{oid}': enum type requires non-empty field 'choices'")
    if raw["type"] == "enum" and "default" in raw:
        allowed = [c.value for c in choices]
        if raw["default"] not in allowed:
            raise SchemaError(
                f"option '{oid}': field 'default' {raw['default']!r} is not one of {allowed}"
            )
    for key in ("warnings", "requires"):
        if key in raw and not isinstance(raw[key], list):
            raise SchemaError(f"option '{oid}': field '{key}' must be a list")
    values: dict[str, Any] = {k: raw[k] for k in _REQUIRED + _OPTIONAL if k in raw}
    values["choices"] = choices
    values["warnings"] = tuple(raw.get("warnings", ()))
    values["requires"] = tuple(raw.get("requires", ()))
    return Option(**values)


def load_options(path: Path | None = None) -> list[Option]:
    """Load and validate options; defaults to the packaged data/options.yaml."""
    if path is None:
        text = (resources.files("gamescope_gui") / "data" / "options.yaml").read_text("utf-8")
    else:
        text = Path(path).read_text("utf-8")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise SchemaError(f"options file is not valid YAML: {exc}") from exc
    if not isinstance(data, list):
        raise SchemaError("options file must contain a list of options")
    options = [_parse_option(item) for item in data]
    ids: set[str] = set()
    for opt in options:
        if opt.id in ids:
            raise SchemaError(f"option '{opt.id}': duplicate id")
        ids.add(opt.id)
    for opt in options:
        for req in opt.requires:
            if req not in ids:
                raise SchemaError(f"option '{opt.id}': field 'requires' names unknown id '{req}'")
    return options
