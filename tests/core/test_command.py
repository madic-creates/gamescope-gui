import locale

import pytest

from gamescope_gui.core.command import (
    build_command,
    format_value,
    import_gamescope_args,
    split_launch_options,
)
from gamescope_gui.core.helpparse import HelpFlag
from gamescope_gui.core.schema import load_options
from gamescope_gui.core.state import State

OPTS = load_options()
BY_ID = {o.id: o for o in OPTS}


def build(values=None, available=None, **kw):
    other = kw.pop("other", "")
    extra = kw.pop("extra", {})
    return build_command(OPTS, State(values or {}, extra, other), available, **kw)


def test_empty_state():
    assert build() == "gamescope -- %command%"


BASIC = {
    "output_width": 2560,
    "output_height": 1440,
    "nested_width": 1920,
    "nested_height": 1080,
    "filter": "fsr",
}


def test_basic():
    assert build(BASIC) == "gamescope -W 2560 -H 1440 -w 1920 -h 1080 -F fsr -- %command%"


def test_long_flags():
    out = build(BASIC, prefer_short=False)
    assert out.startswith("gamescope --output-width 2560 --output-height 1440 ")
    assert "--filter fsr" in out


def test_bool_flag():
    assert build({"fullscreen": True}) == "gamescope -f -- %command%"
    assert build({"fullscreen": False}) == "gamescope -- %command%"


def test_float_format():
    try:
        locale.setlocale(locale.LC_NUMERIC, "de_DE.UTF-8")
    except locale.Error:
        pytest.skip("de_DE locale unavailable")
    try:
        assert "-s 1.5" in build({"mouse_sensitivity": 1.5})
        assert "--sharpness 5" in build({"sharpness": 5})
    finally:
        locale.setlocale(locale.LC_NUMERIC, "C")


def test_float_and_int_format_without_locale():
    assert format_value(BY_ID["mouse_sensitivity"], 1.5) == "1.5"
    assert format_value(BY_ID["sharpness"], 5) == "5"
    assert format_value(BY_ID["sharpness"], 5.0) == "5"
    assert "-s 1.5" in build({"mouse_sensitivity": 1.5})


def test_unavailable_not_emitted():
    avail = {"--fullscreen": HelpFlag("--fullscreen", "-f", (), "")}
    state = State({"hdr_enabled": True, "fullscreen": True})
    out = build_command(OPTS, state, avail)
    assert "--hdr-enabled" not in out
    assert out == "gamescope -f -- %command%"
    assert state.values["hdr_enabled"] is True


def test_quoting():
    path_opt = next(o for o in OPTS if o.type == "path")
    out = build({path_opt.id: "/tmp/my dir/x"})
    assert "'/tmp/my dir/x'" in out


def test_extra_flags():
    out = build({"fullscreen": True}, extra={"--new-flag": "3", "--toggle": ""})
    assert out == "gamescope -f --new-flag 3 --toggle -- %command%"


def test_env_and_wrappers():
    out = build(
        {"fullscreen": True},
        other="PROTON_LOG=1 DXVK_HUD=fps mangohud gamemoderun %command% -novid -dx11",
    )
    assert out == (
        "PROTON_LOG=1 DXVK_HUD=fps gamescope -f -- mangohud gamemoderun %command% -novid -dx11"
    )


def test_wrappers_without_command():
    assert build({"fullscreen": True}, other="mangohud") == (
        "gamescope -f -- mangohud %command%"
    )


def test_args_after_command_survive_exactly():
    src = "%command% --name 'a b' \"x\\\"y\""
    assert build(other=src) == "gamescope -- " + src


def test_existing_gamescope_detected():
    parts = split_launch_options("gamescope -W 1920 -f -- %command%")
    assert parts.gamescope_args == ["-W", "1920", "-f"]
    assert parts.parse_error is None


def test_unbalanced_quotes():
    parts = split_launch_options('FOO="bar %command%')
    assert parts.parse_error
    out = build({"fullscreen": True}, other='FOO="bar %command%')
    assert out == 'gamescope -f -- FOO="bar %command%'


def test_import_args():
    known, unknown = import_gamescope_args(
        OPTS, ["-W", "1920", "-F", "fsr", "-f", "--weird", "2"]
    )
    assert known == {"output_width": 1920, "filter": "fsr", "fullscreen": True}
    assert unknown == {"--weird": "2"}


def test_import_long_and_equals_forms():
    known, unknown = import_gamescope_args(
        OPTS, ["--output-width=1920", "--mouse-sensitivity", "1.5", "--toggle", "--sharpness=x"]
    )
    assert known == {"output_width": 1920, "mouse_sensitivity": 1.5, "sharpness": "x"}
    assert unknown == {"--toggle": ""}


def test_state_roundtrip():
    s = State({"output_width": 1, "fullscreen": True}, {"--a": "b"}, "mangohud %command%")
    assert State.from_dict(s.to_dict()) == s


def test_state_defaults_not_shared():
    a, b = State(), State()
    a.values["x"] = 1
    assert b.values == {}


@pytest.mark.parametrize(
    "other",
    [
        "~/bin/w %command%",
        "%command% && echo hi",
        "w1 %command% -a 'b c' --x=\"d\"",
        "env 'A B' %command%",
    ],
)
def test_user_text_kept_verbatim(other):
    assert build(other=other) == "gamescope -- " + other


def test_gamescope_by_path_detected():
    parts = split_launch_options("/usr/bin/gamescope -f -- %command%")
    assert parts.gamescope_args == ["-f"]
    assert build({"hdr_enabled": True}, other="/usr/bin/gamescope -f -- %command%") == (
        "gamescope --hdr-enabled -- %command%"
    )


def test_gamescope_after_command_not_detected():
    parts = split_launch_options("%command% --use gamescope")
    assert parts.gamescope_args is None
    assert parts.after_command == ["--use", "gamescope"]


def test_parsed_gamescope_args_dropped_by_build():
    out = build({"hdr_enabled": True}, other="gamescope -W 1920 -- %command%")
    assert out == "gamescope --hdr-enabled -- %command%"


def test_import_false_bool_inline():
    known, _ = import_gamescope_args(OPTS, ["--fullscreen=false", "--borderless=1"])
    assert "fullscreen" not in known


def test_env_kept_verbatim():
    assert build(other='MANGOHUD_CONFIG="fps, cpu" mangohud %command%') == (
        'MANGOHUD_CONFIG="fps, cpu" gamescope -- mangohud %command%'
    )
    assert build(other="FOO=$HOME/x %command%") == "FOO=$HOME/x gamescope -- %command%"


def test_extra_flags_only_when_available():
    flag = HelpFlag("--new-flag", "-n", ("--new-alias",), "help")
    available = {"--new-flag": flag, "--new-alias": flag}
    extra = {"--new-flag": "3", "--not-listed": "1", "--new-alias": "", "-n": ""}
    out = build(extra=extra, available=available)
    assert out == "gamescope --new-flag 3 --new-alias -n -- %command%"
    assert "--not-listed" not in out
    assert "--not-listed 1" in build(extra={"--not-listed": "1"}, available=None)


@pytest.mark.parametrize(
    ("option_id", "value"),
    [("filter", "removed-choice"), ("output_width", "abc"), ("fullscreen", "yes"), ("cursor", "")],
)
def test_invalid_values_not_emitted(option_id, value):
    assert build({option_id: value}) == "gamescope -- %command%"


# Final review fixes.


def test_game_args_without_command_go_after_command():
    assert build(other="-novid -dx11") == "gamescope -- %command% -novid -dx11"
    assert build(other="+exec autoexec.cfg") == "gamescope -- %command% +exec autoexec.cfg"


def test_wrapper_then_game_args_without_command():
    assert build(other="mangohud -novid") == "gamescope -- mangohud %command% -novid"
    assert build(other="FOO=1 mangohud gamemoderun -novid +x") == (
        "FOO=1 gamescope -- mangohud gamemoderun %command% -novid +x"
    )


def test_pasted_gamescope_without_separator_stops_at_command():
    parts = split_launch_options("gamescope -W 1920 -H 1080 -f %command% -novid")
    assert parts.gamescope_args == ["-W", "1920", "-H", "1080", "-f"]
    assert parts.wrappers == []
    assert parts.after_command == ["-novid"]
    assert build(other="gamescope -W 1920 -H 1080 -f %command% -novid") == (
        "gamescope -- %command% -novid"
    )


def test_import_never_turns_command_into_flag():
    known, unknown = import_gamescope_args(OPTS, ["-f", "%command%", "--weird", "%command%"])
    assert known == {"fullscreen": True}
    assert unknown == {"--weird": ""}


def test_import_integral_float_coerced_for_int_option():
    known, unknown = import_gamescope_args(OPTS, ["-W", "1920.0"])
    assert known == {"output_width": 1920}
    assert type(known["output_width"]) is int
    assert unknown == {}


def test_import_unconvertible_value_kept_as_invalid_option_value():
    known, unknown = import_gamescope_args(OPTS, ["-r", "59.94"])
    assert unknown == {}
    assert known == {"nested_refresh": "59.94"}
    # Kept in the state but never emitted, so setting the option gives no duplicate.
    assert build(known) == "gamescope -- %command%"
    assert build({**known, "nested_refresh": 60}) == "gamescope -r 60 -- %command%"


def test_unbalanced_quotes_without_command():
    out = build({"fullscreen": True}, other='-novid "oops')
    assert out == 'gamescope -f -- %command% -novid "oops'


@pytest.mark.parametrize(
    "data",
    [
        {"values": 5},
        {"extra_flags": []},
        {"values": [], "extra_flags": {}},
        [],
        "x",
    ],
)
def test_state_from_dict_wrong_types_raise_value_error(data):
    with pytest.raises(ValueError, match="profile|state"):
        State.from_dict(data)
