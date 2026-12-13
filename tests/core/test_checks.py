import pytest

from gamescope_gui.core.checks import CheckContext, run_checks
from gamescope_gui.core.schema import load_options
from gamescope_gui.core.state import Monitor, State

OPTS = load_options()
MON = Monitor(1920, 1080, 144)


def check(values=None, other="", monitor=MON, inside=False, version=(3, 17, 0)):
    return run_checks(OPTS, State(values or {}, {}, other), CheckContext(monitor, inside, version))


def test_clean():
    assert check() == []


def test_upscale_no_effect():
    v = {
        "filter": "fsr",
        "nested_width": 2560,
        "nested_height": 1440,
        "output_width": 2560,
        "output_height": 1440,
    }
    issues = check(v)
    assert [(i.severity, i.option_ids) for i in issues] == [("warning", ("filter",))]


def test_upscale_no_effect_monitor_counts_as_known():
    v = {"filter": "fsr", "nested_width": 1920, "nested_height": 1080}
    issues = check(v)
    assert [i.option_ids for i in issues] == [("filter",)]


def test_game_larger_than_output():
    v = {"output_width": 1920, "output_height": 1080, "nested_width": 2560, "nested_height": 1440}
    issues = check(v)
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert "nested_width" in issues[0].option_ids


def test_only_width_set():
    for w, h in (("output_width", "output_height"), ("nested_width", "nested_height")):
        issues = check({w: 1920})
        assert [(i.severity, i.option_ids) for i in issues] == [("warning", (w, h))]
        assert "will not start" in issues[0].message
        assert check({h: 1080}) == []


def test_requires():
    issues = check({"hdr_itm_enabled": True})
    req = [i for i in issues if i.option_ids == ("hdr_itm_enabled", "hdr_enabled")]
    assert len(req) == 1 and req[0].severity == "warning"
    labels = {o.id: o.label for o in OPTS}
    assert labels["hdr_itm_enabled"] in req[0].message
    assert labels["hdr_enabled"] in req[0].message


def test_hdr_reminder():
    issues = check({"hdr_enabled": True})
    assert [i.severity for i in issues] == ["info"]
    assert "WSI" in issues[0].message


def test_double_overlay():
    issues = check({"mangoapp": True}, other="mangohud %command%")
    assert [(i.severity, i.option_ids) for i in issues] == [("warning", ("mangoapp",))]


def test_refresh_above_monitor():
    issues = check({"nested_refresh": 240})
    assert [(i.severity, i.option_ids) for i in issues] == [("info", ("nested_refresh",))]


def test_inside_gamescope():
    issues = check(inside=True)
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert "gamescope" in issues[0].message


def test_old_version():
    issues = check(version=(3, 14, 0))
    assert len(issues) == 1 and issues[0].severity == "info"
    assert "3.17" in issues[0].message


def test_launch_options_parse_error():
    issues = check(other='mangohud "oops %command%')
    assert len(issues) == 1 and issues[0].severity == "warning"


def test_hdr_reminder_skipped_when_flag_unavailable():
    from gamescope_gui.core.helpparse import HelpFlag

    available = {"--fullscreen": HelpFlag("--fullscreen", "-f", (), "")}
    ctx = CheckContext(MON, False, (3, 17, 0), available_flags=available)
    assert run_checks(OPTS, State({"hdr_enabled": True}, {}, ""), ctx) == []


def test_invalid_values_skipped_by_checks():
    # An imported value the option cannot use is never emitted, so no hints about it.
    assert check({"nested_refresh": "59.94"}) == []
    assert check({"output_width": "abc", "output_height": 1080}) == []


def test_double_overlay_mangohud_env():
    for env in ("MANGOHUD=1", "MANGOHUD='1'", "MANGOHUD=yes"):
        issues = check({"mangoapp": True}, other=f"{env} %command%")
        assert [i.option_ids for i in issues] == [("mangoapp",)], env
    assert check({"mangoapp": True}, other="MANGOHUD=0 %command%") == []


def test_refresh_above_monitor_wording():
    issues = check({"nested_refresh": 240})
    assert "Game refresh rate (-r)" in issues[0].message
    assert "frame rate limit" not in issues[0].message


WIDE = Monitor(3440, 1440, 144)
GAME_16_9 = {"nested_width": 2560, "nested_height": 1440}


def shape_issues(values, monitor=WIDE):
    return [i for i in check(values, monitor=monitor) if "shape" in i.message]


@pytest.mark.parametrize("scaler", [None, "auto"])
def test_shape_mismatch_unset_scaler(scaler):
    values = dict(GAME_16_9, **({"scaler": scaler} if scaler else {}))
    [issue] = shape_issues(values)
    assert issue.severity == "info"
    assert "16:9" in issue.message and "21:9" in issue.message and "Fit" in issue.message
    assert issue.option_ids == ("scaler",)


def test_shape_mismatch_stretch_warns():
    [issue] = shape_issues(dict(GAME_16_9, scaler="stretch"))
    assert issue.severity == "warning" and "distorted" in issue.message


def test_shape_mismatch_fill_cuts():
    [issue] = shape_issues(dict(GAME_16_9, scaler="fill"))
    assert "cuts off the edges" in issue.message


@pytest.mark.parametrize("scaler", ["fit", "integer"])
def test_shape_mismatch_fine_with_fit(scaler):
    assert shape_issues(dict(GAME_16_9, scaler=scaler)) == []


def test_same_shape_no_hint():
    assert shape_issues({"nested_width": 2648, "nested_height": 1108}) == []


def test_shape_unknown_without_game_size():
    assert shape_issues({"nested_width": 2560}) == []
