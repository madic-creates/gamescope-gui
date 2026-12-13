import json

import pytest

from gamescope_gui.core.profiles import (
    delete_profile,
    list_profiles,
    load_profile,
    profiles_dir,
    save_profile,
)
from gamescope_gui.core.state import State


def make_state(**values):
    return State(values=values, extra_flags={"--foo": "1"}, other_launch_options="MANGOHUD=1")


def test_round_trip(tmp_path):
    st = make_state(output_width=1920, scaler="fsr")
    path = save_profile("Default", st, tmp_path)
    assert path.parent == tmp_path and path.suffix == ".json"
    assert load_profile("Default", tmp_path) == st
    data = json.loads(path.read_text())
    assert data["name"] == "Default" and data["format"] == 1
    assert data["state"] == st.to_dict()


def test_name_with_spaces_and_slashes(tmp_path):
    name = "Elden Ring / DX12"
    path = save_profile(name, make_state(), tmp_path)
    assert path.parent == tmp_path
    assert list_profiles(tmp_path) == [name]
    assert load_profile(name, tmp_path) == make_state()


def test_overwrite_same_name(tmp_path):
    save_profile("A", make_state(scaler="fsr"), tmp_path)
    save_profile("A", make_state(scaler="nis"), tmp_path)
    assert list_profiles(tmp_path) == ["A"]
    assert load_profile("A", tmp_path).values["scaler"] == "nis"


def test_slug_collision_does_not_overwrite(tmp_path):
    save_profile("a/b", make_state(scaler="fsr"), tmp_path)
    save_profile("a b", make_state(scaler="nis"), tmp_path)
    assert list_profiles(tmp_path) == ["a b", "a/b"]
    assert load_profile("a/b", tmp_path).values["scaler"] == "fsr"
    assert load_profile("a b", tmp_path).values["scaler"] == "nis"
    delete_profile("a/b", tmp_path)
    assert list_profiles(tmp_path) == ["a b"]
    assert load_profile("a b", tmp_path).values["scaler"] == "nis"


def test_delete(tmp_path):
    save_profile("A", make_state(), tmp_path)
    save_profile("B", make_state(), tmp_path)
    delete_profile("A", tmp_path)
    assert list_profiles(tmp_path) == ["B"]
    delete_profile("missing", tmp_path)


def test_list_sorted_and_missing_dir(tmp_path):
    assert list_profiles(tmp_path / "nope") == []
    for n in ("b", "a", "c"):
        save_profile(n, make_state(), tmp_path)
    assert list_profiles(tmp_path) == ["a", "b", "c"]


def test_corrupt_file(tmp_path):
    save_profile("Good", make_state(), tmp_path)
    (tmp_path / "bad.json").write_text("{not json")
    (tmp_path / "wrongshape.json").write_text("[1, 2]")
    assert list_profiles(tmp_path) == ["Good"]
    save_profile("bad", make_state(), tmp_path)  # must not clobber corrupt file silently
    assert "bad" in list_profiles(tmp_path)
    (tmp_path / "broken.json").write_text("{not json")
    with pytest.raises(ValueError):
        load_profile("broken", tmp_path)


def test_unknown_format(tmp_path):
    (tmp_path / "X.json").write_text(
        json.dumps({"name": "X", "state": State().to_dict(), "format": 2})
    )
    assert list_profiles(tmp_path) == []
    with pytest.raises(ValueError):
        load_profile("X", tmp_path)


def test_load_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_profile("nope", tmp_path)


def test_unknown_flag_survives(tmp_path):
    st = State(values={"future_flag": "v", "output_width": 1280}, extra_flags={"--newthing": "7"})
    save_profile("Future", st, tmp_path)
    loaded = load_profile("Future", tmp_path)
    assert loaded.values["future_flag"] == "v"
    assert loaded.extra_flags == {"--newthing": "7"}


def test_atomic_write_leaves_no_temp_files(tmp_path):
    save_profile("A", make_state(), tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["A.json"]


def test_profiles_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert profiles_dir() == tmp_path / "gamescope-gui" / "profiles"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert profiles_dir() == tmp_path / ".config" / "gamescope-gui" / "profiles"


@pytest.mark.parametrize("bad", [{"values": 5}, {"extra_flags": []}])
def test_wrong_state_types_raise_value_error(tmp_path, bad):
    path = save_profile("Bad", make_state(), tmp_path)
    data = json.loads(path.read_text())
    data["state"].update(bad)
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="saved state field"):
        load_profile("Bad", tmp_path)
