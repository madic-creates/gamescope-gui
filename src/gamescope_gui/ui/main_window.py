"""Main window: generated option form per category plus the command bar."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from gamescope_gui.core.checks import RECOMMENDED_VERSION, CheckContext, run_checks
from gamescope_gui.core.command import build_command
from gamescope_gui.core.detect import GamescopeInfo, inside_gamescope_session
from gamescope_gui.core.schema import CATEGORIES, Option
from gamescope_gui.core.state import Monitor, State
from gamescope_gui.ui.command_bar import CommandBar
from gamescope_gui.ui.option_widgets import OptionWidget, make_option_widget

_SHOW_ADVANCED_KEY = "ui/show_advanced"


def _version_text(version: tuple[int, int, int] | None) -> str:
    return ".".join(map(str, version)) if version else "unknown"


class MainWindow(QMainWindow):
    def __init__(
        self,
        options: list[Option],
        presets: list[Any],
        infos: list[GamescopeInfo],
        monitor: Monitor | None,
        env: Mapping[str, str],
        settings: QSettings | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("gamescope-gui")
        self.resize(1000, 800)
        self._options = options
        self._presets = presets  # TODO(Task 10): preset list in the side panel.
        self._monitor = monitor
        self._settings = settings
        # TODO(Task 10): install selector when several infos exist; first one wins for now.
        self._info = infos[0] if infos and infos[0].available else None
        self._flags = self._info.flags if self._info else None
        self._context = CheckContext(
            monitor=monitor,
            inside_gamescope=inside_gamescope_session(env),
            version=self._info.version if self._info else None,
        )
        self._state = State()
        self._widgets: dict[str, OptionWidget] = {}
        self._groups: list[QGroupBox] = []

        self.advanced_toggle = QCheckBox("Show advanced options")
        self.advanced_toggle.toggled.connect(self.show_advanced)
        header = QHBoxLayout()
        title = QLabel("<b>gamescope-gui</b>")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.advanced_toggle)

        self.banner = QLabel()
        self.banner.setWordWrap(True)
        if self._info is None:
            self.banner.setText(
                "gamescope not found; showing all options for version "
                f"{_version_text(RECOMMENDED_VERSION)}."
            )
        self.banner.setVisible(bool(self.banner.text()))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._build_form())

        self.command_bar = CommandBar()
        self.command_bar.other_launch_options.textChanged.connect(self._other_changed)
        self.command_bar.reset_requested.connect(lambda: self.set_state(State()))

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(header)
        layout.addWidget(self.banner)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.command_bar)
        self.setCentralWidget(central)

        advanced = bool(settings.value(_SHOW_ADVANCED_KEY, False, bool)) if settings else False
        self.advanced_toggle.setChecked(advanced)
        self.show_advanced(advanced)
        self._refresh()

    def _build_form(self) -> QWidget:
        form = QWidget()
        layout = QVBoxLayout(form)
        for category in CATEGORIES:
            members = [o for o in self._options if o.category == category]
            if not members:
                continue
            group = QGroupBox(category)
            group_layout = QVBoxLayout(group)
            for option in members:
                widget = self._make_widget(option)
                group_layout.addWidget(widget)
            self._groups.append(group)
            layout.addWidget(group)
        layout.addStretch(1)
        return form

    def _make_widget(self, option: Option) -> OptionWidget:
        widget = make_option_widget(option)
        if self._flags is not None and option.flag not in self._flags:
            version = self._info.version if self._info else None
            reason = "Not available in your gamescope version"
            widget.set_available(False, f"{reason} {_version_text(version)}" if version else reason)
        suggestion = self._suggestion(option)
        if suggestion is not None:
            widget.set_suggestion(suggestion)
        widget.value_changed.connect(self._value_changed)
        self._widgets[option.id] = widget
        return widget

    def _suggestion(self, option: Option) -> int | None:
        if self._monitor is None or option.detect_default is None:
            return None
        return {
            "monitor_width": self._monitor.width,
            "monitor_height": self._monitor.height,
            "monitor_refresh": self._monitor.refresh,
        }[option.detect_default]

    # Public API.
    def option_widget(self, option_id: str) -> OptionWidget:
        return self._widgets[option_id]

    def state(self) -> State:
        return State.from_dict(self._state.to_dict())

    def set_state(self, state: State) -> None:
        self._state = State.from_dict(state.to_dict())
        for option_id, widget in self._widgets.items():
            widget.blockSignals(True)
            widget.set_value(state.values.get(option_id))
            widget.blockSignals(False)
        # Keep only what the widgets accepted, so the form and the state never disagree.
        self._state.values = {
            oid: w.value() for oid, w in self._widgets.items() if w.value() is not None
        }
        line = self.command_bar.other_launch_options
        line.blockSignals(True)
        line.setText(state.other_launch_options)
        line.blockSignals(False)
        self._refresh()

    def command_text(self) -> str:
        return build_command(self._options, self._state, self._flags, prefer_short=True)

    def show_advanced(self, show: bool) -> None:
        if self.advanced_toggle.isChecked() != show:
            self.advanced_toggle.setChecked(show)  # re-enters via toggled
            return
        for widget in self._widgets.values():
            widget.setVisible(show or widget.option.level != "advanced")
        for group in self._groups:
            group.setVisible(any(not w.isHidden() for w in group.findChildren(OptionWidget)))
        if self._settings is not None:
            self._settings.setValue(_SHOW_ADVANCED_KEY, show)

    # Slots.
    def _value_changed(self, option_id: str, value: Any) -> None:
        if value is None:
            self._state.values.pop(option_id, None)
        else:
            self._state.values[option_id] = value
        self._refresh()

    def _other_changed(self, text: str) -> None:
        self._state.other_launch_options = text
        self._refresh()

    def _refresh(self) -> None:
        self.command_bar.set_command(self.command_text())
        self.command_bar.set_issues(run_checks(self._options, self._state, self._context))
