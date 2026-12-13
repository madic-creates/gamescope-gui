from pathlib import Path

from gamescope_gui.core.helpparse import parse_help, parse_version, strip_ansi

FIXTURE = (Path(__file__).parent.parent / "fixtures" / "help-3.17.0.txt").read_text()


def test_parse_version_from_fixture():
    assert parse_version(FIXTURE) == (3, 17, 0)
    assert parse_version(strip_ansi(FIXTURE)) == (3, 17, 0)


def test_parse_version_none():
    assert parse_version("foo") is None


def test_short_and_long():
    assert parse_help(FIXTURE)["--output-width"].short == "-W"


def test_alias():
    flags = parse_help(FIXTURE)
    assert "--fsr-sharpness" in flags and "--sharpness" in flags
    assert flags["--fsr-sharpness"].long == flags["--sharpness"].long


def test_continuation_lines():
    assert "AMD FidelityFX" in parse_help(FIXTURE)["--filter"].text


def test_sections_covered():
    flags = parse_help(FIXTURE)
    for name in (
        "--vr-app-overlay-key",
        "--vr-overlay-physical-pre-curve-pitch",
        "--hdr-debug-heatmap",
        "--keep-alive",
        "--mura-map",
    ):
        assert name in flags


def test_keyboard_shortcuts_ignored():
    flags = parse_help(FIXTURE)
    assert not any(key.startswith("Super") for key in flags)
    assert len(flags) == 78  # 78 flag lines + 1 alias (--fsr-sharpness) - 1 broken flag


def test_tab_separated_line():
    flag = parse_help(FIXTURE)["--vr-app-overlay-key"]
    assert "overlay key" in flag.text


def test_single_space_description():
    assert "unfocused" in parse_help(FIXTURE)["--nested-unfocused-refresh"].text
    assert "keyboard" in parse_help(FIXTURE)["--vr-overlay-enable-control-bar-keyboard"].text


def test_every_flag_has_text():
    assert all(flag.text for flag in parse_help(FIXTURE).values())


def test_broken_help_flags_skipped():
    flags = parse_help(FIXTURE)
    assert "--vr-scrolls-speed" not in flags
    assert "--vr-scroll-speed" not in flags
    assert "--vr-overlay-key" in flags
