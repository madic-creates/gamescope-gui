"""UI tests for the generated option form and live preview."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from gamescope_gui.core.detect import GamescopeInfo, SteamInstall
from gamescope_gui.core.helpparse import parse_help
from gamescope_gui.core.schema import load_options
from gamescope_gui.core.state import Monitor, State
from gamescope_gui.ui.main_window import MainWindow
from gamescope_gui.ui.option_widgets import make_option_widget

FIXTURE = (Path(__file__).parent.parent / "fixtures" / "help-3.17.0.txt").read_text()
MONITOR = Monitor(2560, 1440, 144)


@pytest.fixture(scope="module")
def options():
    return load_options()


def make_info(flags=None, version=(3, 17, 0)):
    flags = parse_help(FIXTURE) if flags is None else flags
    return GamescopeInfo(SteamInstall.NATIVE, True, version, flags, None)


@pytest.fixture
def window(qtbot, options):
    win = MainWindow(options, [], [make_info()], MONITOR, {})
    qtbot.addWidget(win)
    win.show()
    return win


def test_form_has_basic_only(window):
    assert window.option_widget("output_width").isVisible()
    assert not window.option_widget("expose_wayland").isVisible()  # advanced (system)
    assert not window.option_widget("max_scale").isVisible()
    window.show_advanced(True)
    assert window.option_widget("max_scale").isVisible()
    window.show_advanced(False)
    assert not window.option_widget("max_scale").isVisible()


def test_preview_updates(window):
    window.option_widget("output_width").set_value(1920)
    assert "-W 1920" in window.command_text()
    assert window.state().values == {"output_width": 1920}


def test_untouched_emits_nothing(window):
    assert window.command_text() == "gamescope -- %command%"
    assert window.state().values == {}
    width = window.option_widget("output_width")
    assert width.suggestion == 2560
    assert "2560" in width.editor.text()
    assert width.value() is None


def test_unavailable_greyed(qtbot, options):
    flags = dict(parse_help(FIXTURE))
    del flags["--hdr-enabled"]
    win = MainWindow(options, [], [make_info(flags, (3, 16, 1))], MONITOR, {})
    qtbot.addWidget(win)
    widget = win.option_widget("hdr_enabled")
    assert not widget.isEnabled()
    assert "3.16.1" in widget.toolTip()
    assert win.option_widget("output_width").isEnabled()


def test_unknown_flags_means_all_available(qtbot, options):
    info = GamescopeInfo(SteamInstall.NATIVE, True, None, None, None)
    win = MainWindow(options, [], [info], MONITOR, {})
    qtbot.addWidget(win)
    assert win.option_widget("hdr_enabled").isEnabled()
    win.option_widget("hdr_enabled").set_value(True)
    assert "--hdr-enabled" in win.command_text()


def test_copy(window, qtbot):
    window.option_widget("output_width").set_value(1920)
    qtbot.mouseClick(window.command_bar.copy_button, Qt.MouseButton.LeftButton)
    assert QGuiApplication.clipboard().text() == window.command_text()


def test_reset(window, qtbot):
    window.option_widget("output_width").set_value(1920)
    window.option_widget("fullscreen").set_value(True)
    window.command_bar.other_launch_options.setText("mangohud %command%")
    qtbot.mouseClick(window.command_bar.reset_button, Qt.MouseButton.LeftButton)
    assert window.state() == State()
    assert window.option_widget("output_width").value() is None
    assert window.command_text() == "gamescope -- %command%"


def test_other_launch_options(window, qtbot):
    window.command_bar.other_launch_options.clear()
    qtbot.keyClicks(window.command_bar.other_launch_options, "mangohud %command%")
    assert window.command_text().endswith("-- mangohud %command%")
    assert window.command_bar.preview.toPlainText() == window.command_text()


def test_set_state_round_trip(window):
    state = State(
        values={"output_width": 2560, "output_height": 1440, "filter": "fsr"},
        extra_flags={"--foo": "1"},
        other_launch_options="mangohud %command%",
    )
    window.set_state(state)
    assert window.state() == state
    # --foo is not in the installed gamescope's --help: kept in the state, never emitted.
    assert window.command_text() == ("gamescope -W 2560 -H 1440 -F fsr -- mangohud %command%")
    window.set_state(State())
    assert window.state() == State()


def test_issues_listed(window):
    window.option_widget("nested_width").set_value(2560)
    window.option_widget("nested_height").set_value(1440)
    window.option_widget("filter").set_value("fsr")
    assert window.command_bar.issues.count() >= 1


@pytest.mark.parametrize(
    ("option_id", "value"),
    [
        ("output_width", 1920),
        ("mouse_sensitivity", 1.5),
        ("filter", "fsr"),
        ("fullscreen", True),
        ("prefer_output", "DP-1"),
        ("cursor", "/tmp/cursor.png"),
    ],
)
def test_widgets_clearable(qtbot, options, option_id, value):
    option = next(o for o in options if o.id == option_id)
    widget = make_option_widget(option)
    qtbot.addWidget(widget)
    assert widget.value() is None
    with qtbot.waitSignal(widget.value_changed) as blocker:
        widget.set_value(value)
    assert blocker.args == [option_id, value]
    assert widget.value() == value
    assert widget.is_set()
    with qtbot.waitSignal(widget.value_changed) as blocker:
        qtbot.mouseClick(widget.clear_button, Qt.MouseButton.LeftButton)
    assert blocker.args == [option_id, None]
    assert widget.value() is None
    assert not widget.is_set()


def test_spin_untouched_until_user_steps(qtbot, options):
    option = next(o for o in options if o.id == "output_width")
    widget = make_option_widget(option)
    qtbot.addWidget(widget)
    widget.set_suggestion(2560)
    assert widget.value() is None
    widget.editor.stepUp()  # first step from "not set" jumps to the suggestion
    assert widget.value() == 2560


def test_set_label_is_bold(qtbot, options):
    option = next(o for o in options if o.id == "fullscreen")
    widget = make_option_widget(option)
    qtbot.addWidget(widget)
    assert not widget.label.font().bold()
    widget.set_value(True)
    assert widget.label.font().bold()


@pytest.mark.parametrize(("option_id", "value"), [("sdr_gamut_wideness", 0.125)])
def test_float_values_round_trip(qtbot, options, option_id, value):
    widget = make_option_widget(next(o for o in options if o.id == option_id))
    qtbot.addWidget(widget)
    widget.set_value(value)
    assert widget.value() == value
