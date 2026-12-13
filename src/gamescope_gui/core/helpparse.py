"""Parse `gamescope --help` output: version line and the flag table."""

from __future__ import annotations

import re
from dataclasses import dataclass

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_VERSION_RE = re.compile(r"gamescope version (\d+)\.(\d+)\.(\d+)")
# Flag spec ends at the first tab or run of 2+ spaces; the rest is the description.
_FLAG_LINE_RE = re.compile(r"^(\s+)(-\S.*?)(?:\t+|\s{2,})(.*)$")
_FLAG_ONLY_RE = re.compile(r"^(\s+)(-\S.*?)\s*$")
_STOP_HEADER = "Keyboard shortcuts:"


@dataclass(frozen=True)
class HelpFlag:
    long: str
    short: str | None
    aliases: tuple[str, ...]
    text: str


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def parse_version(text: str) -> tuple[int, int, int] | None:
    match = _VERSION_RE.search(strip_ansi(text))
    if match is None:
        return None
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch)


def _build_flag(spec: str, text: str) -> HelpFlag | None:
    short: str | None = None
    longs: list[str] = []
    for name in (part.strip() for part in spec.split(",")):
        name = name.split()[0] if name else name
        if name.startswith("--"):
            longs.append(name)
        elif name.startswith("-") and short is None:
            short = name
    if not longs:
        return None
    return HelpFlag(long=longs[0], short=short, aliases=tuple(longs[1:]), text=text)


def parse_help(text: str) -> dict[str, HelpFlag]:
    """Map every long flag (and alias) in the help text to its HelpFlag."""
    entries: list[tuple[str, list[str]]] = []
    current_indent = 0
    for line in strip_ansi(text).splitlines():
        if line.startswith(_STOP_HEADER):
            break
        match = _FLAG_LINE_RE.match(line) or _FLAG_ONLY_RE.match(line)
        if match:
            current_indent = len(match.group(1).expandtabs())
            entries.append((match.group(2), [match.group(3).strip()] if match.lastindex == 3 else []))
            continue
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if entries and stripped and indent > current_indent:
            entries[-1][1].append(stripped)

    flags: dict[str, HelpFlag] = {}
    for spec, parts in entries:
        flag = _build_flag(spec, " ".join(p for p in parts if p))
        if flag is None:
            continue
        flags[flag.long] = flag
        for alias in flag.aliases:
            flags[alias] = flag
    return flags
