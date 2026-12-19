import pytest

from gamescope_gui.core.presets import Preset, apply_preset, load_presets
from gamescope_gui.core.schema import SchemaError, load_options
from gamescope_gui.core.state import Monitor, State

OPTS = load_options()
PRESETS = {p.id: p for p in load_presets(OPTS)}
MON = Monitor(2560, 1440, 144)


def test_packaged_presets():
    assert list(PRESETS) == [
        "fsr", "nis", "integer", "limit_fps", "fix_resolution", "wide_bars",
        "hdr", "overlay", "borderless_fullscreen",
    ]  # fmt: skip


def test_fsr_uses_monitor():
    state, conflicts = apply_preset(State(), PRESETS["fsr"], MON)
    v = state.values
    assert (v["output_width"], v["output_height"]) == (2560, 1440)
    assert v["nested_width"] < 2560 and v["nested_width"] % 2 == 0
    assert v["nested_height"] < 1440 and v["nested_height"] % 2 == 0
    assert v["filter"] == "fsr" and v["fullscreen"] is True
    assert conflicts == []


def test_combine_no_conflict():
    state, _ = apply_preset(State(), PRESETS["fsr"], MON)
    state, conflicts = apply_preset(state, PRESETS["limit_fps"], MON)
    assert state.values["filter"] == "fsr" and state.values["nested_refresh"] == 60
    assert conflicts == []


def test_conflict_reported():
    state, _ = apply_preset(State(), PRESETS["fsr"], MON)
    state, conflicts = apply_preset(state, PRESETS["nis"], MON)
    assert state.values["filter"] == "nis"
    assert "filter" in conflicts


def test_no_monitor():
    state, _ = apply_preset(State(), PRESETS["fsr"], None)
    assert not any("width" in k or "height" in k for k in state.values)
    assert state.values["filter"] == "fsr"


def test_apply_does_not_mutate_input():
    original = State({"filter": "linear"})
    apply_preset(original, PRESETS["fsr"], MON)
    assert original.values == {"filter": "linear"}


def test_width_always_has_height():
    for p in PRESETS.values():
        assert ("output_width" in p.values) == ("output_height" in p.values)
        assert ("nested_width" in p.values) == ("nested_height" in p.values)


def _load(tmp_path, body):
    f = tmp_path / "p.yaml"
    f.write_text(body)
    return load_presets(OPTS, f)


def test_unknown_option_rejected(tmp_path):
    with pytest.raises(SchemaError, match="nope"):
        _load(tmp_path, "- {id: x, name: X, description: d, values: {nope: true}}")


def test_invalid_enum_value_rejected(tmp_path):
    with pytest.raises(SchemaError, match="filter"):
        _load(tmp_path, "- {id: x, name: X, description: d, values: {filter: bogus}}")


def test_missing_id_and_duplicate_rejected(tmp_path):
    with pytest.raises(SchemaError, match="missing field 'id'"):
        _load(tmp_path, "- {name: X, description: d, values: {fullscreen: true}}")
    row = "- {id: x, name: X, description: d, values: {fullscreen: true}}\n"
    with pytest.raises(SchemaError, match="duplicate"):
        _load(tmp_path, row * 2)


def test_width_without_height_rejected(tmp_path):
    with pytest.raises(SchemaError, match="together"):
        _load(tmp_path, "- {id: x, name: X, description: d, values: {output_width: 100}}")


def _applied(pid, monitor=MON):
    return apply_preset(State(), PRESETS[pid], monitor)[0].values


def test_hdr_values():
    assert _applied("hdr") == {"hdr_enabled": True}


def test_borderless_fullscreen_values():
    assert _applied("borderless_fullscreen") == {
        "borderless": True, "output_width": 2560, "output_height": 1440,
    }  # fmt: skip


def test_integer_values():
    assert _applied("integer") == {"scaler": "integer", "filter": "pixel"}


def test_fix_resolution_values():
    assert _applied("fix_resolution") == {
        "output_width": 2560, "output_height": 1440,
        "nested_width": 2560, "nested_height": 1440, "nested_refresh": 144,
    }  # fmt: skip


def test_apply_user_preset_merges_extras():
    preset = Preset(
        id="user:x",
        name="x",
        description="",
        values={"fullscreen": True},
        extra_flags={"--foo": "1"},
        other_launch_options="mangohud %command%",
        user=True,
    )
    start = State(values={"output_width": 1920}, extra_flags={"--bar": ""})
    state, overridden = apply_preset(start, preset, None)
    assert state.values == {"output_width": 1920, "fullscreen": True}
    assert state.extra_flags == {"--bar": "", "--foo": "1"}
    assert state.other_launch_options == "mangohud %command%"
    assert overridden == []


def test_apply_preset_keeps_other_launch_options_when_empty():
    preset = Preset(id="p", name="p", description="", values={})
    state, _ = apply_preset(State(other_launch_options="gamemoderun %command%"), preset, None)
    assert state.other_launch_options == "gamemoderun %command%"


@pytest.mark.parametrize(
    ("monitor", "game"),
    [((3440, 1440), (2560, 1440)), ((2560, 1080), (1920, 1080)), ((5120, 1440), (2560, 1440))],
)
def test_wide_bars_preset(monitor, game):
    state, _ = apply_preset(State(), PRESETS["wide_bars"], Monitor(*monitor, 144))
    v = state.values
    assert (v["output_width"], v["output_height"]) == monitor
    assert (v["nested_width"], v["nested_height"]) == game
    assert v["scaler"] == "fit" and v["fullscreen"] is True


@pytest.mark.parametrize("monitor", [MON, None])
def test_user_preset_dollar_path_is_literal(monitor):
    # A saved path such as "$HOME/cursor.png" is not a monitor hook: keep it as typed.
    preset = Preset("user:x", "x", "", {"cursor": "$HOME/cursor.png"}, user=True)
    state, _ = apply_preset(State(), preset, monitor)
    assert state.values["cursor"] == "$HOME/cursor.png"
