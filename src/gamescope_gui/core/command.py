"""Build and parse Steam launch option strings."""

from __future__ import annotations

import re
import shlex
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from gamescope_gui.core.helpparse import HelpFlag
from gamescope_gui.core.schema import Option
from gamescope_gui.core.state import State

_ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_COMMAND = "%command%"


def format_value(option: Option, value: Any) -> str:
    """Render a value for the command line; always locale-independent."""
    if option.type == "int":
        return str(int(value))
    if option.type == "float":
        return repr(float(value))
    return str(value)


@dataclass(frozen=True)
class LaunchParts:
    env: list[str]
    wrappers: list[str]
    after_command: list[str]
    gamescope_args: list[str] | None
    raw: str
    parse_error: str | None


def split_launch_options(text: str) -> LaunchParts:
    try:
        tokens = shlex.split(text)
    except ValueError as exc:
        return LaunchParts([], [], [], None, text, str(exc))
    env: list[str] = []
    while tokens and _ENV_RE.match(tokens[0]):
        env.append(tokens.pop(0))
    gamescope_args: list[str] | None = None
    leading: list[str] = []
    if "gamescope" in tokens:
        idx = tokens.index("gamescope")
        leading, tokens = tokens[:idx], tokens[idx + 1 :]
        if "--" in tokens:
            sep = tokens.index("--")
            gamescope_args, tokens = tokens[:sep], tokens[sep + 1 :]
        else:
            gamescope_args, tokens = tokens, []
    if _COMMAND in tokens:
        idx = tokens.index(_COMMAND)
        wrappers, after = tokens[:idx], tokens[idx + 1 :]
    else:
        wrappers, after = tokens, []
    return LaunchParts(env, leading + wrappers, after, gamescope_args, text, None)


def build_command(
    options: list[Option],
    state: State,
    available_flags: Mapping[str, HelpFlag] | None,
    prefer_short: bool = True,
) -> str:
    flags: list[str] = []
    for opt in options:
        if opt.id not in state.values:
            continue
        if available_flags is not None and opt.flag not in available_flags:
            continue
        value = state.values[opt.id]
        name = opt.short if prefer_short and opt.short else opt.flag
        if opt.type == "bool":
            if value:
                flags.append(name)
        else:
            flags.extend([name, format_value(opt, value)])
    for flag, value in state.extra_flags.items():
        flags.append(flag)
        if value != "":
            flags.append(value)

    parts = split_launch_options(state.other_launch_options)
    head = [*parts.env, "gamescope", *(shlex.quote(f) for f in flags), "--"]
    if parts.parse_error is not None:
        return " ".join([*head, parts.raw.strip()])
    tail = [
        *(shlex.quote(t) for t in parts.wrappers),
        _COMMAND,
        *(shlex.quote(t) for t in parts.after_command),
    ]
    head[: len(parts.env)] = [shlex.quote(t) for t in parts.env]
    return " ".join([*head, *tail])


def _convert(option: Option, text: str) -> Any:
    if option.type == "int":
        return int(text)
    if option.type == "float":
        return float(text)
    return text


def import_gamescope_args(
    options: list[Option], args: list[str]
) -> tuple[dict[str, Any], dict[str, str]]:
    """Map raw gamescope args to known option values and unknown flags."""
    by_flag: dict[str, Option] = {}
    for opt in options:
        by_flag[opt.flag] = opt
        if opt.short:
            by_flag[opt.short] = opt
    known: dict[str, Any] = {}
    unknown: dict[str, str] = {}
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        inline: str | None = None
        name = arg
        if arg.startswith("--") and "=" in arg:
            name, inline = arg.split("=", 1)
        opt = by_flag.get(name)
        if opt is not None and opt.type == "bool":
            known[opt.id] = True
            continue
        if opt is not None:
            if inline is None and i < len(args):
                inline, i = args[i], i + 1
            if inline is not None:
                try:
                    known[opt.id] = _convert(opt, inline)
                    continue
                except ValueError:
                    pass
            unknown[name] = inline or ""
            continue
        if inline is None and i < len(args) and not args[i].startswith("-"):
            inline, i = args[i], i + 1
        unknown[name] = inline or ""
    return known, unknown
