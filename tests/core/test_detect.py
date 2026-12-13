from pathlib import Path

from gamescope_gui.core.detect import (
    FLATPAK_EXTENSION_INSTALL,
    GamescopeInfo,
    ProbeResult,
    SteamInstall,
    detect_installs,
    inside_gamescope_session,
    probe_gamescope,
)

FIXTURE = (Path(__file__).parent.parent / "fixtures" / "help-3.17.0.txt").read_text()

STEAM_INFO = ["flatpak", "info", "com.valvesoftware.Steam"]
EXT_INFO = ["flatpak", "info", "com.valvesoftware.Steam.Utility.gamescope"]
FLATPAK_HELP = ["flatpak", "run", "--command=gamescope", "com.valvesoftware.Steam", "--help"]


def make_which(*present: str):
    return lambda name: f"/usr/bin/{name}" if name in present else None


def make_runner(responses: dict[tuple[str, ...], ProbeResult], calls: list | None = None):
    def runner(cmd: list[str]) -> ProbeResult:
        if calls is not None:
            calls.append(cmd)
        return responses.get(tuple(cmd), ProbeResult(1, ""))

    return runner


def test_native_only():
    runner = make_runner({tuple(STEAM_INFO): ProbeResult(1, "")})
    assert detect_installs(runner, make_which("steam", "flatpak")) == [SteamInstall.NATIVE]


def test_both():
    runner = make_runner({tuple(STEAM_INFO): ProbeResult(0, "ok")})
    assert detect_installs(runner, make_which("steam", "flatpak")) == [
        SteamInstall.NATIVE,
        SteamInstall.FLATPAK,
    ]


def test_none():
    runner = make_runner({tuple(STEAM_INFO): ProbeResult(1, "")})
    assert detect_installs(runner, make_which("flatpak")) == []
    assert detect_installs(runner, make_which()) == []


def test_probe_native_parses_fixture():
    runner = make_runner({("gamescope", "--help"): ProbeResult(0, FIXTURE)})
    info = probe_gamescope(SteamInstall.NATIVE, runner, make_which("gamescope"))
    assert isinstance(info, GamescopeInfo)
    assert info.available
    assert info.version == (3, 17, 0)
    assert info.flags is not None and "--output-width" in info.flags
    assert info.hint is None


def test_probe_native_missing():
    info = probe_gamescope(SteamInstall.NATIVE, make_runner({}), make_which())
    assert not info.available
    assert info.flags is None
    assert info.hint is not None and "install gamescope" in info.hint.lower()


def test_probe_flatpak_without_extension():
    runner = make_runner({tuple(EXT_INFO): ProbeResult(1, "")})
    info = probe_gamescope(SteamInstall.FLATPAK, runner, make_which("flatpak"))
    assert not info.available
    assert info.hint == FLATPAK_EXTENSION_INSTALL


def test_probe_flatpak_uses_steam_env():
    calls: list = []
    runner = make_runner(
        {tuple(EXT_INFO): ProbeResult(0, "ok"), tuple(FLATPAK_HELP): ProbeResult(0, FIXTURE)},
        calls,
    )
    info = probe_gamescope(SteamInstall.FLATPAK, runner, make_which("flatpak"))
    assert FLATPAK_HELP in calls
    assert info.available and info.version == (3, 17, 0)


def test_probe_timeout():
    runner = make_runner({("gamescope", "--help"): ProbeResult(-1, "")})
    info = probe_gamescope(SteamInstall.NATIVE, runner, make_which("gamescope"))
    assert info.available
    assert info.version is None
    assert info.flags is None


def test_probe_nonzero_with_help_on_stderr():
    runner = make_runner({("gamescope", "--help"): ProbeResult(1, FIXTURE)})
    info = probe_gamescope(SteamInstall.NATIVE, runner, make_which("gamescope"))
    assert info.flags is not None and "--output-width" in info.flags


def test_inside_session():
    assert inside_gamescope_session({"GAMESCOPE_WAYLAND_DISPLAY": "gamescope-0"})
    assert inside_gamescope_session({"XDG_CURRENT_DESKTOP": "gamescope"})
    assert not inside_gamescope_session({})
