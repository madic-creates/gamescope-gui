"""UI tests for presets, explanations, warnings, installs, import and persistence."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QCheckBox, QLabel

from gamescope_gui import __main__ as app_main
from gamescope_gui.core import user_presets
from gamescope_gui.core.detect import FLATPAK_EXTENSION_INSTALL, GamescopeInfo, SteamInstall
from gamescope_gui.core.helpparse import HelpFlag, parse_help
from gamescope_gui.core.presets import load_presets
from gamescope_gui.core.schema import load_options
from gamescope_gui.core.state import Monitor, State
from gamescope_gui.ui.main_window import MainWindow

FIXTURE = (Path(__file__).parent.parent / "fixtures" / "help-3.17.0.txt").read_text()
MONITOR = Monitor(2560, 1440, 144)


@pytest.fixture(scope="module")
def options():
    return load_options()


@pytest.fixture(scope="module")
def presets(options):
    return load_presets(options)


def make_info(install=SteamInstall.NATIVE, flags=None, version=(3, 17, 0)):
    flags = parse_help(FIXTURE) if flags is None else flags
    return GamescopeInfo(install, True, version, flags, None)


@pytest.fixture
def make_window(qtbot, options, presets):
    def make(infos=None, env=None, settings=None, monitor=MONITOR, user_presets_dir=None):
        infos = [make_info()] if infos is None else infos
        win = MainWindow(options, presets, infos, monitor, env or {}, settings, user_presets_dir)
        qtbot.addWidget(win)
        win.show()
        return win

    return make


@pytest.fixture
def window(make_window):
    return make_window()


def click_preset(qtbot, window, preset_id):
    view = window.side_panel.presets
    item = next(
        view.item(i)
        for i in range(view.count())
        if view.item(i).data(Qt.ItemDataRole.UserRole) == preset_id
    )
    rect = view.visualItemRect(item)
    qtbot.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())


def test_preset_fills_form(qtbot, window):
    click_preset(qtbot, window, "fsr")
    assert window.option_widget("filter").value() == "fsr"
    assert window.option_widget("output_width").value() == 2560
    assert window.option_widget("output_height").value() == 1440
    assert "-F fsr" in window.command_text()
    assert window.option_widget("filter").property("overridden") is not True
    assert "AMD FSR" in window.explanation.text()

    click_preset(qtbot, window, "nis")
    assert window.option_widget("filter").value() == "nis"
    assert window.option_widget("filter").property("overridden") is True
    assert window.option_widget("nested_width").property("overridden") is True
    assert window.option_widget("output_width").property("overridden") is not True


def test_explanation_on_focus(qtbot, window, options):
    option = next(o for o in options if o.id == "filter")
    window.activateWindow()
    qtbot.waitUntil(window.isActiveWindow)
    window.option_widget("filter").editor.setFocus()

    def shown():
        text = window.explanation.text()
        assert option.label in text
        assert option.explanation.split()[0] in text
        assert "When to use" in text
        assert option.when_to_use[:30] in text
        for warning in option.warnings:
            assert warning[:30] in text

    qtbot.waitUntil(shown)


def test_issues_shown(window):
    window.set_state(
        State(
            values={
                "output_width": 1920,
                "output_height": 1080,
                "nested_width": 1920,
                "nested_height": 1080,
                "filter": "fsr",
            }
        )
    )
    issue = next(i for i in window.issues() if "filter" in i.option_ids)
    listed = [
        window.command_bar.issues.item(i).text() for i in range(window.command_bar.issues.count())
    ]
    assert any(issue.message in text for text in listed)
    marker = window.option_widget("filter").issue_marker
    assert marker.isVisible()
    assert issue.message in marker.toolTip()
    assert not window.option_widget("fullscreen").issue_marker.isVisible()


def test_install_selector(make_window):
    flatpak_flags = dict(parse_help(FIXTURE))
    del flatpak_flags["--hdr-enabled"]
    infos = [
        make_info(SteamInstall.NATIVE),
        make_info(SteamInstall.FLATPAK, flatpak_flags, (3, 16, 1)),
    ]
    win = make_window(infos)
    assert win.install_selector.isVisible()
    assert win.selected_install() is SteamInstall.NATIVE
    assert win.option_widget("hdr_enabled").isEnabled()
    win.option_widget("hdr_enabled").set_value(True)

    win.install_selector.setCurrentIndex(1)
    assert win.selected_install() is SteamInstall.FLATPAK
    assert not win.option_widget("hdr_enabled").isEnabled()
    assert "3.16.1" in win.option_widget("hdr_enabled").toolTip()
    assert "--hdr-enabled" not in win.command_text()
    assert win.state().values["hdr_enabled"] is True  # kept, just not emitted
    assert "3.17" in win.banner.text()

    win.install_selector.setCurrentIndex(0)
    assert win.option_widget("hdr_enabled").isEnabled()
    assert "--hdr-enabled" in win.command_text()

    single = make_window([make_info()])
    assert not single.install_selector.isVisible()
    assert single.selected_install() is SteamInstall.NATIVE


def test_banners(make_window):
    missing = GamescopeInfo(SteamInstall.NATIVE, False, None, None, "Install it.")
    win = make_window([missing])
    assert win.banner.isVisible()
    assert "gamescope not found" in win.banner.text()

    no_ext = GamescopeInfo(SteamInstall.FLATPAK, False, None, None, FLATPAK_EXTENSION_INSTALL)
    win = make_window([no_ext])
    assert FLATPAK_EXTENSION_INSTALL in win.banner.text()

    win = make_window(env={"GAMESCOPE_WAYLAND_DISPLAY": "gamescope-0"})
    assert "nest" in win.banner.text().lower()

    old = make_window([make_info(version=(3, 16, 1))])
    assert "3.17" in old.banner.text()
    listed = [old.command_bar.issues.item(i).text() for i in range(old.command_bar.issues.count())]
    assert not any("3.17" in text for text in listed)  # shown once, in the banner

    ok = make_window()
    assert not ok.banner.isVisible()


def flags_with(*names):
    flags = dict(parse_help(FIXTURE))
    for name in names:
        flags[name] = HelpFlag(name, None, (), "Does something brand new")
    return flags


def import_text(qtbot, window, text):
    window.command_bar.other_launch_options.setText(text)
    assert window.command_bar.import_button.isVisible()
    qtbot.mouseClick(window.command_bar.import_button, Qt.MouseButton.LeftButton)
    assert not window.command_bar.import_button.isVisible()


def test_import_offer(qtbot, make_window):
    window = make_window([make_info(flags=flags_with("--new-thing"))])
    assert not window.command_bar.import_button.isVisible()
    import_text(
        qtbot, window, "PROTON_LOG=1 gamescope -W 1920 --new-thing 3 -- mangohud %command% -dx11"
    )
    assert window.option_widget("output_width").value() == 1920
    assert window.state().extra_flags == {"--new-thing": "3"}
    assert window.command_bar.other_launch_options.text() == (
        "PROTON_LOG=1 mangohud %command% -dx11"
    )
    assert window.command_text() == (
        "PROTON_LOG=1 gamescope -W 1920 --new-thing 3 -- mangohud %command% -dx11"
    )


def test_import_flag_not_in_help(qtbot, window):
    """Kept in the state (and shown as unused), but never emitted."""
    import_text(qtbot, window, "gamescope -W 1920 --new-thing 3 -- %command%")
    assert window.state().extra_flags == {"--new-thing": "3"}
    assert window.command_text() == "gamescope -W 1920 -- %command%"
    window.show_advanced(True)
    texts = [w.text() for w in window.unknown_section.findChildren(QLabel)]
    assert any("not used" in t.lower() for t in texts)


def test_set_state_keeps_invalid_values(window):
    """A saved value the form cannot show (e.g. a removed choice) is kept, not emitted."""
    state = State(values={"filter": "removed-choice", "output_width": 1920})
    window.set_state(state)
    assert window.state() == state
    assert window.option_widget("filter").value() is None
    assert window.command_text() == "gamescope -W 1920 -- %command%"
    marker = window.option_widget("filter").issue_marker
    assert marker.isVisible()
    assert "removed-choice" in marker.toolTip()


def test_invalid_size_value_does_not_break_refresh(qtbot, window):
    """An imported size that is not a number is kept as invalid, not turned into a crash."""
    window.command_bar.other_launch_options.setText("gamescope -w abc -h 720 -- %command%")
    qtbot.mouseClick(window.command_bar.import_button, Qt.MouseButton.LeftButton)
    assert window.state().values["nested_width"] == "abc"
    assert window.option_widget("nested_width").issue_marker.isVisible()
    assert window.command_text() == "gamescope -h 720 -- %command%"


def test_import_plain(qtbot, window):
    window.command_bar.other_launch_options.setText("gamescope -W 1920 -- %command%")
    qtbot.mouseClick(window.command_bar.import_button, Qt.MouseButton.LeftButton)
    assert window.option_widget("output_width").value() == 1920
    assert window.command_bar.other_launch_options.text() == ""


def test_unknown_options_section(make_window):
    win = make_window([make_info(flags=flags_with("--new-flag"))])
    section = win.unknown_section
    assert not section.isVisible()
    win.show_advanced(True)
    assert section.isVisible()
    texts = [w.text() for w in section.findChildren(QLabel) + section.findChildren(QCheckBox)]
    assert any("--new-flag" in t for t in texts)
    assert any("Does something brand new" in t for t in texts)
    section.editor("--new-flag").setText("5")
    assert win.state().extra_flags == {"--new-flag": "5"}
    assert "--new-flag 5" in win.command_text()
    section.editor("--new-flag").setText("")
    assert win.state().extra_flags == {}


def test_set_state_keeps_unknown_ids(window):
    state = State(values={"output_width": 1920, "gone_option": 3})
    window.set_state(state)
    assert window.state().values == {"output_width": 1920, "gone_option": 3}
    assert window.command_text() == "gamescope -W 1920 -- %command%"


def test_use_my_monitor(qtbot, window):
    qtbot.mouseClick(window.monitor_button, Qt.MouseButton.LeftButton)
    assert window.state().values == {"output_width": 2560, "output_height": 1440}


def test_state_restored(make_window, tmp_path):
    path = str(tmp_path / "settings.ini")
    settings = QSettings(path, QSettings.Format.IniFormat)
    win = make_window(settings=settings)
    state = State(
        values={"output_width": 1920, "output_height": 1080, "filter": "fsr"},
        extra_flags={"--foo": "1"},
        other_launch_options="mangohud %command%",
    )
    win.set_state(state)
    win.close()
    settings.sync()

    again = make_window(settings=QSettings(path, QSettings.Format.IniFormat))
    assert again.state() == state
    assert again.option_widget("filter").value() == "fsr"


def preset_names(window):
    view = window.side_panel.presets
    return [view.item(i).text() for i in range(view.count())]


def test_user_preset_save_apply_delete(make_window, tmp_path):
    win = make_window(user_presets_dir=tmp_path)
    assert win.side_panel.save_button.isVisible()
    state = State(
        values={"output_width": 1920, "output_height": 1080},
        extra_flags={"--x": ""},
        other_launch_options="mangohud %command%",
    )
    win.set_state(state)
    win.save_user_preset("Elden Ring")
    assert user_presets.list_user_preset_names(tmp_path) == ["Elden Ring"]
    assert "Elden Ring" in preset_names(win)

    win.set_state(State())
    win.apply_preset("user:Elden Ring")
    assert win.state() == state
    assert win.option_widget("output_width").value() == 1920
    assert "Your saved preset" in win.explanation.text()

    win.delete_user_preset("Elden Ring")
    assert user_presets.list_user_preset_names(tmp_path) == []
    assert "Elden Ring" not in preset_names(win)


def test_user_presets_loaded_at_start(make_window, tmp_path):
    user_presets.save_user_preset("Mine", State(values={"fullscreen": True}), tmp_path)
    win = make_window(user_presets_dir=tmp_path)
    assert preset_names(win)[-1] == "Mine"


def test_delete_button_only_for_user_presets(make_window, qtbot, tmp_path):
    user_presets.save_user_preset("Mine", State(values={"fullscreen": True}), tmp_path)
    win = make_window(user_presets_dir=tmp_path)
    view = win.side_panel.presets
    view.setCurrentRow(0)
    assert not win.side_panel.delete_button.isEnabled()
    view.setCurrentRow(view.count() - 1)
    assert win.side_panel.delete_button.isEnabled()


def test_user_presets_hidden_without_directory(window):
    assert not window.side_panel.save_button.isVisible()
    assert not window.side_panel.delete_button.isVisible()


def test_no_profiles_menu_and_no_title_label(window):
    titles = [a.text() for a in window.menuBar().actions()]
    assert "Profiles" not in titles
    assert window.windowTitle() == "gamescope-gui"
    assert not [lbl for lbl in window.findChildren(QLabel) if "gamescope-gui" in lbl.text()]


def test_advanced_toggle_next_to_copy_and_reset(window):
    bar = window.command_bar
    assert bar.isAncestorOf(window.advanced_toggle)
    assert window.advanced_toggle.parentWidget() is bar.copy_button.parentWidget()


def test_startup_path(qtbot, monkeypatch, tmp_path):
    """main() builds the window through create_window; it must load presets for real."""
    monkeypatch.setattr(user_presets, "user_presets_dir", lambda: tmp_path)
    monkeypatch.setattr(app_main, "detect_installs", lambda: [SteamInstall.NATIVE])
    monkeypatch.setattr(app_main, "probe_gamescope", lambda install: make_info(install))
    win = app_main.create_window(settings=None, env={})
    qtbot.addWidget(win)
    assert win.side_panel.presets.count() > 0


def test_banner_when_probe_unreadable(make_window):
    unreadable = GamescopeInfo(SteamInstall.NATIVE, True, None, None, None)
    win = make_window([unreadable])
    assert win.banner.isVisible()
    assert (
        "Could not read your gamescope's version and options; showing all options for "
        "gamescope 3.17.0."
    ) in win.banner.text()


def test_import_without_separator(qtbot, window):
    import_text(qtbot, window, "gamescope -W 1920 -H 1080 -f %command% -novid")
    state = window.state()
    assert state.values == {"output_width": 1920, "output_height": 1080, "fullscreen": True}
    assert state.extra_flags == {}
    assert window.command_bar.other_launch_options.text() == "%command% -novid"
    assert window.command_text() == "gamescope -W 1920 -H 1080 -f -- %command% -novid"


def test_import_unconvertible_value_marked_not_duplicated(qtbot, window):
    import_text(qtbot, window, "gamescope -r 59.94 -- %command%")
    assert window.state().extra_flags == {}
    assert window.state().values == {"nested_refresh": "59.94"}
    marker = window.option_widget("nested_refresh").issue_marker
    assert marker.isVisible() and "59.94" in marker.toolTip()
    assert window.command_text() == "gamescope -- %command%"
    window.option_widget("nested_refresh").set_value(60)
    assert window.command_text() == "gamescope -r 60 -- %command%"


def test_saved_integral_float_coerced(window):
    window.set_state(State(values={"output_width": 1920.0}))
    assert window.option_widget("output_width").value() == 1920
    assert window.command_text() == "gamescope -W 1920 -- %command%"


def test_checks_skip_unavailable_options(make_window):
    flags = {k: v for k, v in parse_help(FIXTURE).items() if v.long != "--hdr-enabled"}
    win = make_window([make_info(flags=flags)])
    win.set_state(State(values={"hdr_enabled": True}))
    assert not any("WSI" in i.message for i in win.issues())


def test_system_options_hidden_for_beginners(window):
    window.show_advanced(False)
    for option_id in ("expose_wayland", "backend", "rt"):
        assert window.option_widget(option_id).isHidden(), option_id
    assert not window._groups["Advanced"].isVisible()


def test_explanation_height_adjustable(window):
    splitter = window.form_splitter
    assert splitter.orientation() == Qt.Orientation.Vertical
    assert splitter.widget(1) is window.explanation
    assert window.explanation.browser.maximumHeight() > 10_000
    splitter.setSizes([200, 400])
    assert splitter.sizes()[1] > 300


def test_explanation_height_restored(make_window, tmp_path):
    path = str(tmp_path / "settings.ini")
    win = make_window(settings=QSettings(path, QSettings.Format.IniFormat))
    win.resize(1000, 900)
    win.form_splitter.setSizes([300, 350])
    sizes = win.form_splitter.sizes()
    win.close()
    win._settings.sync()

    again = make_window(settings=QSettings(path, QSettings.Format.IniFormat))
    again.resize(1000, 900)
    assert again.form_splitter.sizes() == sizes


def test_explanation_box_flush_with_option_groups(window, qtbot):
    window.resize(1100, 800)
    qtbot.wait(10)
    group = window._groups["Resolution"]
    box = window.explanation.browser
    g_left = group.mapTo(window, group.rect().topLeft()).x()
    g_right = group.mapTo(window, group.rect().topRight()).x()
    b_left = box.mapTo(window, box.rect().topLeft()).x()
    b_right = box.mapTo(window, box.rect().topRight()).x()
    assert (b_left, b_right) == (g_left, g_right)


def test_splitter_handle_draws_no_line(window, qtbot):
    """Styles like Breeze draw a line across the handle; it stuck out past the boxes."""
    window.resize(1100, 800)
    qtbot.wait(10)
    image = window.form_splitter.handle(1).grab().toImage()
    colors = {image.pixel(x, y) for x in range(image.width()) for y in range(image.height())}
    assert len(colors) == 1


def suggestion_index(helper, text):
    combo = helper.suggest
    return next(i for i in range(combo.count()) if combo.itemText(i).strip().startswith(text))


def test_resolution_helper_shows_shapes(make_window):
    win = make_window(monitor=Monitor(3440, 1440, 144))
    helper = win.resolution_helper
    assert "3440 x 1440 (21:9, your monitor)" in helper.shapes.text()
    win.option_widget("nested_width").set_value(2560)
    win.option_widget("nested_height").set_value(1440)
    assert "2560 x 1440 (16:9)" in helper.shapes.text()


def test_resolution_suggestion_sets_game_size(make_window):
    win = make_window(monitor=Monitor(3440, 1440, 144))
    combo = win.resolution_helper.suggest
    header = suggestion_index(win.resolution_helper, "16:9 with black bars")
    assert not combo.model().item(header).isEnabled()
    combo.setCurrentIndex(suggestion_index(win.resolution_helper, "2560 x 1440"))
    assert win.state().values["nested_width"] == 2560
    assert win.state().values["nested_height"] == 1440
    assert combo.currentIndex() == 0


def test_fit_button_on_shape_mismatch(make_window):
    win = make_window(monitor=Monitor(3440, 1440, 144))
    button = win.resolution_helper.fit_button
    assert button.isHidden()
    game = {"nested_width": 2560, "nested_height": 1440}
    win.set_state(State(values=game))
    assert button.isHidden()  # Auto already keeps the proportions.
    win.set_state(State(values=dict(game, scaler="stretch")))
    assert not button.isHidden()
    button.click()
    assert win.state().values["scaler"] == "fit"
    assert button.isHidden()


def test_wide_bars_preset_in_window(make_window):
    win = make_window(monitor=Monitor(3440, 1440, 144))
    win.apply_preset("wide_bars")
    assert "gamescope -W 3440 -H 1440 -w 2560 -h 1440 -S fit -f" in win.command_text()


def test_issue_marker_does_not_shift_editor(window, qtbot):
    widget = window.option_widget("scaler")
    window.show()
    qtbot.wait(10)
    before = widget.editor.geometry()
    widget.set_issues(["Something to look at"])
    qtbot.wait(10)
    assert widget.issue_marker.isVisible()
    assert widget.editor.geometry() == before


def test_explanation_lists_choices(window):
    window.explanation.show_option(window.option_widget("scaler").option)
    text = window.explanation.text()
    for label in ("Auto", "Integer", "Fit", "Fill", "Stretch"):
        assert f"{label}:" in text
    assert "Same as Fit" in text


def test_app_identity_matches_desktop_file(qapp, monkeypatch):
    from importlib.resources import files

    desktop = (files("gamescope_gui") / "data" / "gamescope-gui.desktop").read_text()
    entries = dict(line.split("=", 1) for line in desktop.splitlines() if "=" in line)
    calls = {}
    monkeypatch.setattr(qapp, "setDesktopFileName", lambda name: calls.update(desktop=name))
    monkeypatch.setattr(qapp, "setWindowIcon", lambda icon: calls.update(icon=icon))
    monkeypatch.setattr(qapp, "setOrganizationName", lambda name: None)
    monkeypatch.setattr(qapp, "setApplicationName", lambda name: None)
    app_main.configure_app(qapp)
    assert calls["desktop"] == "gamescope-gui"
    assert entries["Icon"] == app_main.ICON_NAME
    assert calls["icon"].name() == app_main.ICON_NAME or calls["icon"].isNull()
