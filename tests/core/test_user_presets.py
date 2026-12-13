import json

import pytest

from gamescope_gui.core.schema import load_options
from gamescope_gui.core.state import State
from gamescope_gui.core.user_presets import (
    delete_user_preset,
    list_user_preset_names,
    load_user_preset,
    load_user_presets,
    save_user_preset,
    user_presets_dir,
)


def make_state(**values):
    return State(values=values, extra_flags={"--foo": "1"}, other_launch_options="MANGOHUD=1")


def test_round_trip(tmp_path):
    st = make_state(output_width=1920, scaler="fsr")
    path = save_user_preset("Default", st, tmp_path)
    assert path.parent == tmp_path and path.suffix == ".json"
    assert load_user_preset("Default", tmp_path) == st
    data = json.loads(path.read_text())
    assert data["name"] == "Default" and data["format"] == 1
    assert data["state"] == st.to_dict()


def test_name_with_spaces_and_slashes(tmp_path):
    name = "Elden Ring / DX12"
    path = save_user_preset(name, make_state(), tmp_path)
    assert path.parent == tmp_path
    assert list_user_preset_names(tmp_path) == [name]
    assert load_user_preset(name, tmp_path) == make_state()


def test_overwrite_same_name(tmp_path):
    save_user_preset("A", make_state(scaler="fsr"), tmp_path)
    save_user_preset("A", make_state(scaler="nis"), tmp_path)
    assert list_user_preset_names(tmp_path) == ["A"]
    assert load_user_preset("A", tmp_path).values["scaler"] == "nis"


def test_slug_collision_does_not_overwrite(tmp_path):
    save_user_preset("a/b", make_state(scaler="fsr"), tmp_path)
    save_user_preset("a b", make_state(scaler="nis"), tmp_path)
    assert list_user_preset_names(tmp_path) == ["a b", "a/b"]
    assert load_user_preset("a/b", tmp_path).values["scaler"] == "fsr"
    assert load_user_preset("a b", tmp_path).values["scaler"] == "nis"
    delete_user_preset("a/b", tmp_path)
    assert list_user_preset_names(tmp_path) == ["a b"]
    assert load_user_preset("a b", tmp_path).values["scaler"] == "nis"


def test_delete(tmp_path):
    save_user_preset("A", make_state(), tmp_path)
    save_user_preset("B", make_state(), tmp_path)
    delete_user_preset("A", tmp_path)
    assert list_user_preset_names(tmp_path) == ["B"]
    delete_user_preset("missing", tmp_path)


def test_list_sorted_and_missing_dir(tmp_path):
    assert list_user_preset_names(tmp_path / "nope") == []
    for n in ("b", "a", "c"):
        save_user_preset(n, make_state(), tmp_path)
    assert list_user_preset_names(tmp_path) == ["a", "b", "c"]


def test_corrupt_file(tmp_path):
    save_user_preset("Good", make_state(), tmp_path)
    (tmp_path / "bad.json").write_text("{not json")
    (tmp_path / "wrongshape.json").write_text("[1, 2]")
    assert list_user_preset_names(tmp_path) == ["Good"]
    save_user_preset("bad", make_state(), tmp_path)  # must not clobber corrupt file silently
    assert "bad" in list_user_preset_names(tmp_path)
    (tmp_path / "broken.json").write_text("{not json")
    with pytest.raises(ValueError):
        load_user_preset("broken", tmp_path)


def test_unknown_format(tmp_path):
    (tmp_path / "X.json").write_text(
        json.dumps({"name": "X", "state": State().to_dict(), "format": 2})
    )
    assert list_user_preset_names(tmp_path) == []
    with pytest.raises(ValueError):
        load_user_preset("X", tmp_path)


def test_load_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_user_preset("nope", tmp_path)


def test_unknown_flag_survives(tmp_path):
    st = State(values={"future_flag": "v", "output_width": 1280}, extra_flags={"--newthing": "7"})
    save_user_preset("Future", st, tmp_path)
    loaded = load_user_preset("Future", tmp_path)
    assert loaded.values["future_flag"] == "v"
    assert loaded.extra_flags == {"--newthing": "7"}


def test_atomic_write_leaves_no_temp_files(tmp_path):
    save_user_preset("A", make_state(), tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["A.json"]


def test_user_presets_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert user_presets_dir() == tmp_path / "gamescope-gui" / "presets"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert user_presets_dir() == tmp_path / ".config" / "gamescope-gui" / "presets"


@pytest.mark.parametrize("bad", [{"values": 5}, {"extra_flags": []}])
def test_wrong_state_types_raise_value_error(tmp_path, bad):
    path = save_user_preset("Bad", make_state(), tmp_path)
    data = json.loads(path.read_text())
    data["state"].update(bad)
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="saved state field"):
        load_user_preset("Bad", tmp_path)


def test_load_user_presets_as_presets(tmp_path):
    options = load_options()
    st = State(
        values={"output_width": 2560, "output_height": 1440, "filter": "fsr"},
        extra_flags={"--foo": "1"},
        other_launch_options="mangohud %command%",
    )
    save_user_preset("Elden Ring", st, tmp_path)
    (tmp_path / "broken.json").write_text("{")
    [preset] = load_user_presets(options, tmp_path)
    assert preset.id == "user:Elden Ring"
    assert preset.name == "Elden Ring"
    assert preset.user is True
    assert preset.values == st.values
    assert preset.extra_flags == {"--foo": "1"}
    assert preset.other_launch_options == "mangohud %command%"
    assert "Output width: 2560" in preset.description
    assert "Upscale filter: FSR" in preset.description
    assert "mangohud %command%" in preset.description


def test_load_user_presets_missing_dir(tmp_path):
    assert load_user_presets(load_options(), tmp_path / "nope") == []
