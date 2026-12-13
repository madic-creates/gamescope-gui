from pathlib import Path

import pytest

from gamescope_gui.core.schema import SchemaError, load_options

FIXTURE = Path(__file__).parent.parent / "fixtures" / "seed_options.yaml"

BASE = """
- id: a
  flag: --a
  short: null
  type: bool
  label: A
  summary: s
  explanation: e
  when_to_use: w
  category: Window
  level: basic
"""


def write(tmp_path, text):
    p = tmp_path / "o.yaml"
    p.write_text(text)
    return p


def test_loads_packaged_options():
    ids = [o.id for o in load_options(FIXTURE)]
    assert ids == ["output_width", "filter", "fullscreen"]
    packaged = load_options()
    assert packaged
    assert "output_width" in [o.id for o in packaged]


def test_enum_choices_parsed():
    filt = next(o for o in load_options(FIXTURE) if o.id == "filter")
    assert "fsr" in [c.value for c in filt.choices]


def test_unknown_field_rejected(tmp_path):
    with pytest.raises(SchemaError, match=r"a.*foo|foo.*a"):
        load_options(write(tmp_path, BASE + "  foo: 1\n"))


def test_bad_type_rejected(tmp_path):
    with pytest.raises(SchemaError, match="type"):
        load_options(write(tmp_path, BASE.replace("type: bool", "type: number")))


def test_enum_without_choices_rejected(tmp_path):
    with pytest.raises(SchemaError, match="choices"):
        load_options(write(tmp_path, BASE.replace("type: bool", "type: enum")))


def test_unknown_category_rejected(tmp_path):
    with pytest.raises(SchemaError, match="category"):
        load_options(write(tmp_path, BASE.replace("Window", "Nope")))


def test_duplicate_id_rejected(tmp_path):
    with pytest.raises(SchemaError, match="duplicate"):
        load_options(write(tmp_path, BASE + BASE))


def test_requires_unknown_id_rejected(tmp_path):
    with pytest.raises(SchemaError, match="requires"):
        load_options(write(tmp_path, BASE + "  requires: [missing]\n"))


def test_unknown_detect_hook_rejected(tmp_path):
    with pytest.raises(SchemaError, match="detect_default"):
        load_options(write(tmp_path, BASE + "  detect_default: bogus\n"))


def test_invalid_yaml_wrapped_in_schema_error(tmp_path):
    with pytest.raises(SchemaError, match="YAML"):
        load_options(write(tmp_path, "- id: a\n  flag: [unclosed\n"))


ENUM = BASE.replace("type: bool", "type: enum") + (
    "  choices:\n"
    "    - {value: x, label: X, description: dx}\n"
    "    - {value: y, label: Y, description: dy}\n"
)


def test_enum_default_must_be_a_choice(tmp_path):
    with pytest.raises(SchemaError, match=r"a.*default"):
        load_options(write(tmp_path, ENUM + "  default: z\n"))


def test_enum_default_valid_choice_accepted(tmp_path):
    assert load_options(write(tmp_path, ENUM + "  default: y\n"))[0].default == "y"
