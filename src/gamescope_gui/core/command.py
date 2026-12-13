"""Build and parse Steam launch option strings."""

from __future__ import annotations

import os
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


def is_valid_value(option: Option, value: Any) -> bool:
    """True if `value` is something this option can emit (e.g. not a removed enum choice)."""
    if option.type == "bool":
        return isinstance(value, bool)
    if option.type == "enum":
        return isinstance(value, str) and value in {c.value for c in option.choices}
    if option.type in ("string", "path"):
        return isinstance(value, str) and value != ""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    if option.type == "int" and not isinstance(value, int):
        return False
    low = option.min if option.min is not None else float("-inf")
    high = option.max if option.max is not None else float("inf")
    return low <= value <= high


def is_flag_available(flag: str, available_flags: Mapping[str, HelpFlag] | None) -> bool:
    """None means unknown: everything counts as available. Matches long, alias and short."""
    if available_flags is None or flag in available_flags:
        return True
    return any(f.short == flag for f in available_flags.values())


@dataclass(frozen=True)
class LaunchParts:
    env: list[str]
    wrappers: list[str]
    after_command: list[str]
    gamescope_args: list[str] | None
    raw: str
    parse_error: str | None


def _scan(text: str) -> list[tuple[str, str]]:
    """Split on unquoted whitespace; return (verbatim source, unquoted value) pairs."""
    out: list[tuple[str, str]] = []
    start: int | None = None
    quote: str | None = None
    i = 0
    while i < len(text):
        ch = text[i]
        if quote is None and ch.isspace():
            if start is not None:
                out.append(_pair(text[start:i]))
                start = None
            i += 1
            continue
        if start is None:
            start = i
        if quote is None:
            if ch in "'\"":
                quote = ch
            elif ch == "\\":
                i += 1
                if i >= len(text):
                    raise ValueError("No escaped character")
        elif ch == quote:
            quote = None
        elif ch == "\\" and quote == '"':
            i += 1
        i += 1
    if quote is not None:
        raise ValueError("No closing quotation")
    if start is not None:
        out.append(_pair(text[start:]))
    return out


def _pair(src: str) -> tuple[str, str]:
    try:
        return src, " ".join(shlex.split(src)) if src.strip() else src
    except ValueError:
        return src, src


def split_launch_options(text: str) -> LaunchParts:
    """Split user launch options. Env/wrapper/after items keep their original source text."""
    try:
        toks = _scan(text)
    except ValueError as exc:
        return LaunchParts([], [], [], None, text, str(exc))
    env: list[str] = []
    while toks and _ENV_RE.match(toks[0][0]):
        env.append(toks.pop(0)[0])
    cmd_idx = next((i for i, t in enumerate(toks) if t[0] == _COMMAND), len(toks))
    gs_idx = next(
        (i for i, t in enumerate(toks[:cmd_idx]) if os.path.basename(t[1]) == "gamescope"),
        None,
    )
    gamescope_args: list[str] | None = None
    leading: list[str] = []
    if gs_idx is not None:
        leading = [t[0] for t in toks[:gs_idx]]
        rest = toks[gs_idx + 1 :]
        # Without "--" the gamescope args end at %command% (or at the end of the text).
        end = next((i for i, t in enumerate(rest) if t[0] == _COMMAND), len(rest))
        sep = next((i for i, t in enumerate(rest[:end]) if t[0] == "--"), None)
        if sep is None:
            gamescope_args, toks = [t[1] for t in rest[:end]], rest[end:]
        else:
            gamescope_args, toks = [t[1] for t in rest[:sep]], rest[sep + 1 :]
    srcs = [t[0] for t in toks]
    if _COMMAND in srcs:
        idx = srcs.index(_COMMAND)
    else:
        # No %command%: leading programs are wrappers (e.g. mangohud); from the first
        # token that looks like a game argument (-novid, +exec) on, it is game args.
        idx = next((i for i, s in enumerate(srcs) if s.startswith(("-", "+"))), len(srcs))
        srcs = [*srcs[:idx], _COMMAND, *srcs[idx:]]
    wrappers, after = srcs[:idx], srcs[idx + 1 :]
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
        if not is_valid_value(opt, value):
            continue
        name = opt.short if prefer_short and opt.short else opt.flag
        if opt.type == "bool":
            if value:
                flags.append(name)
        else:
            flags.extend([name, format_value(opt, value)])
    for flag, value in state.extra_flags.items():
        if not is_flag_available(flag, available_flags):
            continue
        flags.append(flag)
        if value != "":
            flags.append(value)

    parts = split_launch_options(state.other_launch_options)
    head = [*parts.env, "gamescope", *(shlex.quote(f) for f in flags), "--"]
    if parts.parse_error is not None:
        # Unreadable text is passed through; %command% is added if it is clearly missing.
        raw = parts.raw.strip()
        return " ".join([*head, raw] if _COMMAND in raw else [*head, _COMMAND, raw])
    tail = [*parts.wrappers, _COMMAND, *parts.after_command]
    return " ".join([*head, *tail])


def coerce_value(option: Option, value: Any) -> Any:
    """Turn an integral float (1920.0) into an int for int options; anything else as is."""
    if option.type == "int" and isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _convert(option: Option, text: str) -> Any:
    if option.type == "int":
        try:
            return int(text)
        except ValueError:
            number = float(text)
            if not number.is_integer():
                raise
            return int(number)
    if option.type == "float":
        return float(text)
    return text


def import_gamescope_args(
    options: list[Option], args: list[str]
) -> tuple[dict[str, Any], dict[str, str]]:
    """Map raw gamescope args to known option values and unknown flags.

    A known option whose value cannot be converted keeps the raw text as its value: the
    form shows it as invalid and it is never emitted, so it is not duplicated as an extra
    flag. %command% is never taken as a flag or a value."""
    args = [a for a in args if a != _COMMAND]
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
            if inline is None or inline.lower() not in ("false", "0", "no", "off"):
                known[opt.id] = True
            continue
        if opt is not None:
            if inline is None and i < len(args):
                inline, i = args[i], i + 1
            try:
                known[opt.id] = _convert(opt, inline or "")
            except ValueError:
                known[opt.id] = inline or ""
            continue
        if inline is None and i < len(args) and not args[i].startswith("-"):
            inline, i = args[i], i + 1
        unknown[name] = inline or ""
    return known, unknown
