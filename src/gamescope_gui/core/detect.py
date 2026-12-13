"""Detect Steam installs and probe gamescope. Only read-only probes, 5 s timeout each."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum

from gamescope_gui.core.helpparse import HelpFlag, parse_help, parse_version

FLATPAK_STEAM = "com.valvesoftware.Steam"
FLATPAK_EXTENSION = "com.valvesoftware.Steam.Utility.gamescope"
FLATPAK_EXTENSION_INSTALL = f"flatpak install flathub {FLATPAK_EXTENSION}"
NATIVE_INSTALL_HINT = "Install gamescope with your distribution's package manager."
PROBE_TIMEOUT_SECONDS = 5


class SteamInstall(Enum):
    NATIVE = "native"
    FLATPAK = "flatpak"


@dataclass(frozen=True)
class ProbeResult:
    returncode: int
    output: str


Runner = Callable[[list[str]], ProbeResult]
Which = Callable[[str], str | None]


@dataclass(frozen=True)
class GamescopeInfo:
    install: SteamInstall
    available: bool
    version: tuple[int, int, int] | None
    # None means unknown: treat all schema flags as available.
    flags: dict[str, HelpFlag] | None
    hint: str | None


def default_runner(cmd: list[str]) -> ProbeResult:
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=PROBE_TIMEOUT_SECONDS,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return ProbeResult(-1, "")
    return ProbeResult(proc.returncode, proc.stdout or "")


def detect_installs(
    runner: Runner = default_runner, which: Which = shutil.which
) -> list[SteamInstall]:
    installs: list[SteamInstall] = []
    if which("steam"):
        installs.append(SteamInstall.NATIVE)
    if which("flatpak") and runner(["flatpak", "info", FLATPAK_STEAM]).returncode == 0:
        installs.append(SteamInstall.FLATPAK)
    return installs


def probe_gamescope(
    install: SteamInstall,
    runner: Runner = default_runner,
    which: Which = shutil.which,
) -> GamescopeInfo:
    if install is SteamInstall.NATIVE:
        if not which("gamescope"):
            return GamescopeInfo(install, False, None, None, NATIVE_INSTALL_HINT)
        cmd = ["gamescope", "--help"]
    else:
        missing = GamescopeInfo(install, False, None, None, FLATPAK_EXTENSION_INSTALL)
        if not which("flatpak"):
            return missing
        if runner(["flatpak", "info", FLATPAK_EXTENSION]).returncode != 0:
            return missing
        cmd = ["flatpak", "run", "--command=gamescope", FLATPAK_STEAM, "--help"]

    result = runner(cmd)
    # gamescope may exit non-zero on --help, so judge by the output only.
    flags = parse_help(result.output) or None
    return GamescopeInfo(install, True, parse_version(result.output), flags, None)


def inside_gamescope_session(env: Mapping[str, str]) -> bool:
    return bool(env.get("GAMESCOPE_WAYLAND_DISPLAY")) or (
        env.get("XDG_CURRENT_DESKTOP", "").lower() == "gamescope"
    )
