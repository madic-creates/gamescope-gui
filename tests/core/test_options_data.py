from pathlib import Path

import pytest

from gamescope_gui.core.helpparse import parse_help
from gamescope_gui.core.schema import load_options

HELP = parse_help((Path(__file__).parent.parent / "fixtures" / "help-3.17.0.txt").read_text())
OPTIONS = load_options()
BY_ID = {o.id: o for o in OPTIONS}

BASIC_IDS = [
    "output_width",
    "output_height",
    "nested_width",
    "nested_height",
    "nested_refresh",
    "scaler",
    "filter",
    "sharpness",
    "framerate_limit",
    "fullscreen",
    "borderless",
    "grab",
    "force_grab_cursor",
    "mouse_sensitivity",
    "hide_cursor_delay",
    "hdr_enabled",
    "hdr_itm_enabled",
    "hdr_sdr_content_nits",
    "hdr_itm_sdr_nits",
    "hdr_itm_target_nits",
    "mangoapp",
    "adaptive_sync",
    "expose_wayland",
    "force_windows_fullscreen",
    "backend",
    "steam",
    "rt",
]


def test_every_help_flag_covered():
    option_flags = {o.flag for o in OPTIONS}
    expected = {f.long for f in HELP.values()} - {"--help"}
    assert expected - option_flags == set()


def test_help_flag_excluded():
    assert "--help" not in {o.flag for o in OPTIONS}


def test_every_option_in_help():
    missing = [o.flag for o in OPTIONS if o.flag not in HELP]
    assert missing == []


def test_option_flags_are_canonical_not_aliases():
    assert all(HELP[o.flag].long == o.flag for o in OPTIONS)


def test_flags_unique():
    flags = [o.flag for o in OPTIONS]
    assert len(flags) == len(set(flags))


def test_short_flags_match_help():
    mismatched = [
        (o.flag, o.short, HELP[o.flag].short) for o in OPTIONS if o.short != HELP[o.flag].short
    ]
    assert mismatched == []


@pytest.mark.parametrize("opt", OPTIONS, ids=lambda o: o.id)
def test_explanations_meaningful(opt):
    assert len(opt.explanation) >= 60
    assert opt.explanation.lower() != opt.label.lower()
    assert opt.when_to_use.strip()


def test_basic_ids_present():
    for oid in BASIC_IDS:
        assert oid in BY_ID, oid
        assert BY_ID[oid].level == "basic", oid


def test_everything_else_is_advanced():
    others = [o for o in OPTIONS if o.id not in BASIC_IDS]
    assert others
    assert all(o.level == "advanced" and o.category == "Advanced" for o in others)


def test_option_order_starts_with_resolution_and_upscaling():
    assert [o.id for o in OPTIONS[:8]] == BASIC_IDS[:8]


def test_detect_hooks():
    assert BY_ID["output_width"].detect_default == "monitor_width"
    assert BY_ID["output_height"].detect_default == "monitor_height"
    assert BY_ID["nested_refresh"].detect_default == "monitor_refresh"


def test_sharpness_range():
    sharp = BY_ID["sharpness"]
    assert (sharp.flag, sharp.short, sharp.min, sharp.max) == ("--sharpness", None, 0, 20)


def test_hdr_itm_requires_hdr():
    assert "hdr_enabled" in BY_ID["hdr_itm_enabled"].requires


def test_hdr_nits_ranges_from_help():
    assert (BY_ID["hdr_itm_sdr_nits"].default, BY_ID["hdr_itm_sdr_nits"].max) == (100, 1000)
    assert (BY_ID["hdr_itm_target_nits"].default, BY_ID["hdr_itm_target_nits"].max) == (1000, 10000)
    assert BY_ID["hdr_sdr_content_nits"].default == 400


def test_enum_choices_match_help():
    assert [c.value for c in BY_ID["scaler"].choices] == [
        "auto",
        "integer",
        "fit",
        "fill",
        "stretch",
    ]
    assert [c.value for c in BY_ID["backend"].choices] == [
        "auto",
        "drm",
        "sdl",
        "openvr",
        "headless",
        "wayland",
    ]
    assert [c.value for c in BY_ID["force_orientation"].choices] == [
        "left",
        "right",
        "normal",
        "upsidedown",
    ]
