"""Main window: presets and categories, generated option form, explanations, command bar."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from PySide6.QtCore import QByteArray, QEvent, QObject, QSettings, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from gamescope_gui.core import user_presets
from gamescope_gui.core.checks import RECOMMENDED_VERSION, CheckContext, Issue, run_checks
from gamescope_gui.core.command import (
    build_command,
    coerce_value,
    import_gamescope_args,
    is_flag_available,
    is_valid_value,
    split_launch_options,
)
from gamescope_gui.core.detect import GamescopeInfo, SteamInstall, inside_gamescope_session
from gamescope_gui.core.helpparse import HelpFlag
from gamescope_gui.core.presets import Preset
from gamescope_gui.core.presets import apply_preset as apply_preset_values
from gamescope_gui.core.schema import CATEGORIES, Option
from gamescope_gui.core.state import Monitor, State
from gamescope_gui.ui.command_bar import CommandBar
from gamescope_gui.ui.explanation_panel import ExplanationPanel
from gamescope_gui.ui.option_widgets import OptionWidget, UnknownFlagsSection, make_option_widget
from gamescope_gui.ui.resolution_helper import ResolutionHelper
from gamescope_gui.ui.side_panel import SidePanel

_SHOW_ADVANCED_KEY = "ui/show_advanced"
_INSTALL_KEY = "ui/install"
_STATE_KEY = "state/last"
_SPLITTER_KEY = "ui/form_splitter"
_INSTALL_NAMES = {SteamInstall.NATIVE: "Native", SteamInstall.FLATPAK: "Flatpak"}
_BANNER_STYLE = "QLabel { border: 1px solid #e0a000; border-radius: 4px; padding: 6px; }"


def _version_text(version: tuple[int, int, int] | None) -> str:
    return ".".join(map(str, version)) if version else "unknown"


class MainWindow(QMainWindow):
    def __init__(
        self,
        options: list[Option],
        presets: list[Preset],
        infos: list[GamescopeInfo],
        monitor: Monitor | None,
        env: Mapping[str, str],
        settings: QSettings | None = None,
        user_presets_dir: Path | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("gamescope-gui")
        self.resize(1200, 900)
        self._options = options
        self._builtin_presets = list(presets)
        # None disables saving own presets (e.g. in tests that don't care about them).
        self._user_presets_dir = user_presets_dir
        self._presets: dict[str, Preset] = {}
        self._infos = infos
        self._monitor = monitor
        self._settings = settings
        self._inside_gamescope = inside_gamescope_session(env)
        self._info: GamescopeInfo | None = None
        self._flags = None
        self._context = CheckContext(monitor, self._inside_gamescope, None)
        self._context_issues: list[Issue] = []
        self._issues: list[Issue] = []
        self._state = State()
        self._widgets: dict[str, OptionWidget] = {}
        self._groups: dict[str, QGroupBox] = {}

        self.explanation = ExplanationPanel()
        self.side_panel = SidePanel()
        self.side_panel.set_user_presets_enabled(user_presets_dir is not None)
        self.side_panel.save_requested.connect(self._ask_save_preset)
        self.side_panel.delete_requested.connect(self._ask_delete_preset)
        self._reload_presets()
        self.side_panel.preset_clicked.connect(self.apply_preset)
        self.side_panel.preset_hovered.connect(
            lambda pid: self.explanation.show_preset(self._presets[pid])
        )
        self.side_panel.category_clicked.connect(self._scroll_to_category)

        self.install_selector = QComboBox()
        self.install_selector.setToolTip(
            "Native and Flatpak Steam use different gamescope builds. Pick the Steam you "
            "launch your games from."
        )
        for info in infos:
            self.install_selector.addItem(_INSTALL_NAMES[info.install], info.install.value)
        install_box = QWidget()
        install_row = QHBoxLayout(install_box)
        install_row.setContentsMargins(0, 0, 0, 0)
        install_row.addWidget(QLabel("Steam installation:"))
        install_row.addWidget(self.install_selector)
        install_box.setVisible(len(infos) > 1)
        header = QHBoxLayout()
        header.addStretch(1)
        header.addWidget(install_box)

        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(_BANNER_STYLE)

        self.monitor_button = QPushButton(
            f"Use my monitor ({monitor.width} x {monitor.height})" if monitor else "Use my monitor"
        )
        self.monitor_button.setToolTip("Set the output resolution to your monitor's resolution")
        self.monitor_button.clicked.connect(self._use_monitor)
        self.monitor_button.setVisible(monitor is not None)
        self.resolution_helper = ResolutionHelper(monitor)
        self.resolution_helper.size_chosen.connect(self._set_game_size)
        self.resolution_helper.fit_requested.connect(
            lambda: self._widgets["scaler"].set_value("fit")
        )
        self.unknown_section = UnknownFlagsSection()
        self.unknown_section.changed.connect(self._unknown_changed)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        # No frame: the option groups and the explanation box below share one left and right edge.
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.viewport().installEventFilter(self)
        self._scroll.setWidget(self._build_form())
        self.side_panel.set_categories(self._groups)

        self.command_bar = CommandBar()
        self.command_bar.other_launch_options.textChanged.connect(self._other_changed)
        self.command_bar.reset_requested.connect(lambda: self.set_state(State()))
        self.command_bar.import_requested.connect(self._import_from_launch_options)
        self.advanced_toggle = self.command_bar.advanced_toggle
        self.advanced_toggle.toggled.connect(self.show_advanced)

        # The explanation panel's height is user-adjustable by dragging the splitter handle.
        self.form_splitter = QSplitter(Qt.Orientation.Vertical)
        self.form_splitter.addWidget(self._scroll)
        self.form_splitter.addWidget(self.explanation)
        self.form_splitter.setStretchFactor(0, 1)
        self.form_splitter.setStretchFactor(1, 0)
        self.form_splitter.setCollapsible(0, False)
        self.form_splitter.setCollapsible(1, False)
        self.form_splitter.setSizes([600, 170])
        # Plain gap as handle: some styles (Breeze) draw a line across the full width,
        # which sticks out under the scroll bar next to the explanation box.
        self.form_splitter.setHandleWidth(6)
        self.form_splitter.setStyleSheet("QSplitter::handle { background: transparent; }")
        saved_splitter = settings.value(_SPLITTER_KEY) if settings else None
        if isinstance(saved_splitter, QByteArray):
            self.form_splitter.restoreState(saved_splitter)
        body = QHBoxLayout()
        body.addWidget(self.side_panel)
        body.addWidget(self.form_splitter, 1)
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(header)
        layout.addWidget(self.banner)
        layout.addLayout(body, 1)
        layout.addWidget(self.command_bar)
        self.setCentralWidget(central)

        self.install_selector.currentIndexChanged.connect(self._select_install)
        saved_install = settings.value(_INSTALL_KEY, "", str) if settings else ""
        index = self.install_selector.findData(saved_install)
        self.install_selector.setCurrentIndex(max(index, 0))
        self._select_install(self.install_selector.currentIndex())
        advanced = bool(settings.value(_SHOW_ADVANCED_KEY, False, bool)) if settings else False
        self.advanced_toggle.setChecked(advanced)
        self.show_advanced(advanced)
        self.set_state(self._saved_state() or State())

    # Building.
    def _build_form(self) -> QWidget:
        form = QWidget()
        layout = QVBoxLayout(form)
        layout.setContentsMargins(0, 0, 0, 0)
        for category in CATEGORIES:
            members = [o for o in self._options if o.category == category]
            if not members:
                continue
            group = QGroupBox(category)
            group_layout = QVBoxLayout(group)
            if category == "Resolution":
                group_layout.addWidget(self.monitor_button)
            for option in members:
                group_layout.addWidget(self._make_widget(option))
            if category == "Resolution":
                group_layout.addWidget(self.resolution_helper)
            self._groups[category] = group
            layout.addWidget(group)
        layout.addWidget(self.unknown_section)
        layout.addStretch(1)
        return form

    def _make_widget(self, option: Option) -> OptionWidget:
        widget = make_option_widget(option)
        suggestion = self._suggestion(option)
        if suggestion is not None:
            widget.set_suggestion(suggestion)
        widget.value_changed.connect(self._value_changed)
        # Hovering the row or focusing its editor shows the explanation.
        widget.installEventFilter(self)
        for child in widget.findChildren(QWidget):
            child.installEventFilter(self)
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
        state = State.from_dict(state.to_dict())
        for option_id, value in state.values.items():
            if option_id in self._widgets:
                state.values[option_id] = coerce_value(self._widgets[option_id].option, value)
        self._state = State.from_dict(state.to_dict())
        for option_id, widget in self._widgets.items():
            value = state.values.get(option_id)
            widget.blockSignals(True)
            widget.set_value(value if is_valid_value(widget.option, value) else None)
            widget.blockSignals(False)
            widget.set_overridden(False)
        # Widgets decide valid values. Ids without a widget (options removed from the schema)
        # and values the form cannot show (e.g. a removed choice) stay in the state, unused,
        # so saving it as a preset again loses nothing.
        values = {
            k: v
            for k, v in state.values.items()
            if k not in self._widgets or not is_valid_value(self._widgets[k].option, v)
        }
        values.update({k: w.value() for k, w in self._widgets.items() if w.value() is not None})
        self._state.values = values
        line = self.command_bar.other_launch_options
        line.blockSignals(True)
        line.setText(state.other_launch_options)
        line.blockSignals(False)
        self._rebuild_unknown_section()
        self._refresh()

    def apply_preset(self, preset_id: str) -> None:
        preset = self._presets[preset_id]
        state, overridden = apply_preset_values(self._state, preset, self._monitor)
        self.set_state(state)
        for option_id in overridden:
            if option_id in self._widgets:
                self._widgets[option_id].set_overridden(True)
        self.explanation.show_preset(preset)

    def selected_install(self) -> SteamInstall | None:
        if not self._infos:
            return None
        return self._infos[max(self.install_selector.currentIndex(), 0)].install

    def issues(self) -> list[Issue]:
        return list(self._issues)

    def command_text(self) -> str:
        return build_command(self._options, self._state, self._flags, prefer_short=True)

    def show_advanced(self, show: bool) -> None:
        if self.advanced_toggle.isChecked() != show:
            self.advanced_toggle.setChecked(show)  # re-enters via toggled
            return
        for widget in self._widgets.values():
            widget.setVisible(show or widget.option.level != "advanced")
        for name, group in self._groups.items():
            visible = any(not w.isHidden() for w in group.findChildren(OptionWidget))
            group.setVisible(visible)
            self.side_panel.set_category_visible(name, visible)
        self.unknown_section.setVisible(show and bool(self.unknown_section.flags()))
        if self._settings is not None:
            self._settings.setValue(_SHOW_ADVANCED_KEY, show)

    def save_user_preset(self, name: str) -> None:
        if self._user_presets_dir is None:
            raise RuntimeError("saving own presets is disabled")
        user_presets.save_user_preset(name, self.state(), self._user_presets_dir)
        self._reload_presets()

    def delete_user_preset(self, name: str) -> None:
        if self._user_presets_dir is None:
            raise RuntimeError("saving own presets is disabled")
        user_presets.delete_user_preset(name, self._user_presets_dir)
        self._reload_presets()

    # Install selection, availability and banners.
    def _select_install(self, index: int) -> None:
        selected = self._infos[index] if self._infos and index >= 0 else None
        self._info = selected if selected is not None and selected.available else None
        self._flags = self._info.flags if self._info else None
        version = self._info.version if self._info else None
        self._context = CheckContext(
            self._monitor, self._inside_gamescope, version, available_flags=self._flags
        )
        for widget in self._widgets.values():
            available = self._flags is None or widget.option.flag in self._flags
            reason = "Not available in your gamescope version"
            widget.set_available(
                available, f"{reason} {_version_text(version)}" if version else reason
            )
        # Issues that depend only on the system (old version, nesting) go in the banner.
        self._context_issues = run_checks(self._options, State(), self._context)
        self._update_banner(selected)
        if self._settings is not None and selected is not None:
            self._settings.setValue(_INSTALL_KEY, selected.install.value)
        self._rebuild_unknown_section()
        self._refresh()

    def _update_banner(self, selected: GamescopeInfo | None) -> None:
        lines = []
        if self._info is None:
            lines.append(
                "gamescope not found; showing all options for version "
                f"{_version_text(RECOMMENDED_VERSION)}."
            )
            if selected is not None and selected.hint:
                if selected.install is SteamInstall.FLATPAK:
                    lines.append(
                        "Flatpak Steam needs its own gamescope extension. Install it with: "
                        f"{selected.hint}"
                    )
                else:
                    lines.append(selected.hint)
        elif self._flags is None:
            lines.append(
                "Could not read your gamescope's version and options; showing all options "
                f"for gamescope {_version_text(RECOMMENDED_VERSION)}."
            )
        lines.extend(issue.message for issue in self._context_issues)
        self.banner.setText("\n".join(lines))
        self.banner.setVisible(bool(lines))

    # Unknown options.
    def _unknown_help_flags(self) -> list[HelpFlag]:
        if self._flags is None:
            return []
        known = {o.flag for o in self._options} | {"--help"}
        unknown: dict[str, HelpFlag] = {}
        for flag in self._flags.values():
            if flag.long not in known and not known.intersection(flag.aliases):
                unknown[flag.long] = flag
        return list(unknown.values())

    def _rebuild_unknown_section(self) -> None:
        rows = self._unknown_help_flags()
        listed = {f.long for f in rows}
        # Extra flags from an import or a saved preset get a row too, so they can be edited.
        rows += [
            HelpFlag(flag, None, (), "Added from your launch options or a saved preset.")
            for flag in self._state.extra_flags
            if flag not in listed
        ]
        unused = {f for f in self._state.extra_flags if not is_flag_available(f, self._flags)}
        section = self.unknown_section
        section.blockSignals(True)
        section.set_flags(rows, self._state.extra_flags, unused)
        section.blockSignals(False)
        section.setVisible(self.advanced_toggle.isChecked() and bool(rows))

    def _unknown_changed(self) -> None:
        self._state.extra_flags = self.unknown_section.values()
        self._refresh()

    # Slots.
    def _value_changed(self, option_id: str, value: Any) -> None:
        if value is None:
            self._state.values.pop(option_id, None)
        else:
            self._state.values[option_id] = value
        self._widgets[option_id].set_overridden(False)
        self._refresh()

    def _other_changed(self, text: str) -> None:
        self._state.other_launch_options = text
        self._refresh()

    def _use_monitor(self) -> None:
        if self._monitor is not None:
            self._widgets["output_width"].set_value(self._monitor.width)
            self._widgets["output_height"].set_value(self._monitor.height)

    def _set_game_size(self, width: int, height: int) -> None:
        self._widgets["nested_width"].set_value(width)
        self._widgets["nested_height"].set_value(height)

    def _update_resolution_helper(self) -> None:
        values = self._state.values

        def valid(option_id: str) -> Any | None:
            # Invalid values (e.g. imported text) stay in the state but are never emitted.
            value = values.get(option_id)
            return value if is_valid_value(self._widgets[option_id].option, value) else None

        def size(prefix: str) -> tuple[int, int] | None:
            w, h = valid(f"{prefix}_width"), valid(f"{prefix}_height")
            return (int(w), int(h)) if w is not None and h is not None else None

        output = size("output")
        monitor = (self._monitor.width, self._monitor.height) if self._monitor else None
        if output is None and "output_width" not in values and "output_height" not in values:
            output = monitor
        self.resolution_helper.update_sizes(
            size("nested"), output, output is not None and output == monitor, values.get("scaler")
        )

    def _import_from_launch_options(self) -> None:
        parts = split_launch_options(self._state.other_launch_options)
        if parts.gamescope_args is None:
            return
        known, unknown = import_gamescope_args(self._options, parts.gamescope_args)
        state = self.state()
        state.values.update(known)
        state.extra_flags.update(unknown)
        rest = [*parts.env, *parts.wrappers]
        has_rest = rest or parts.after_command
        state.other_launch_options = (
            " ".join([*rest, "%command%", *parts.after_command]) if has_rest else ""
        )
        self.set_state(state)

    def _scroll_to_category(self, name: str) -> None:
        group = self._groups.get(name)
        if group is not None:
            self._scroll.verticalScrollBar().setValue(group.y())

    def _refresh(self) -> None:
        self._update_resolution_helper()
        self._issues = run_checks(self._options, self._state, self._context)
        self.command_bar.set_command(self.command_text())
        self.command_bar.set_issues([i for i in self._issues if i not in self._context_issues])
        for option_id, widget in self._widgets.items():
            messages = [i.message for i in self._issues if option_id in i.option_ids]
            value = self._state.values.get(option_id)
            if value is not None and not is_valid_value(widget.option, value):
                messages.append(
                    f"The saved value {value!r} is not valid for this option, so it is left "
                    "out of the command. Pick a new value to replace it."
                )
            widget.set_issues(messages)
        parts = split_launch_options(self._state.other_launch_options)
        self.command_bar.set_import_available(parts.gamescope_args is not None)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._scroll.viewport() and event.type() == QEvent.Type.Resize:
            self._align_explanation()
        if event.type() in (QEvent.Type.Enter, QEvent.Type.FocusIn):
            node: QObject | None = watched
            while node is not None and not isinstance(node, OptionWidget):
                node = node.parent()
            if node is not None:
                self.explanation.show_option(node.option)
        return super().eventFilter(watched, event)

    def _align_explanation(self) -> None:
        """Keep the explanation box under the option groups, not under the scroll bar."""
        viewport = self._scroll.viewport().geometry()
        right = self._scroll.width() - viewport.right() - 1
        self.explanation.layout().setContentsMargins(viewport.left(), 0, right, 0)

    # Persistence.
    def _saved_state(self) -> State | None:
        if self._settings is None:
            return None
        try:
            data = json.loads(self._settings.value(_STATE_KEY, "", str) or "null")
            return State.from_dict(data) if isinstance(data, dict) else None
        except (ValueError, TypeError, AttributeError):
            return None

    def closeEvent(self, event) -> None:
        if self._settings is not None:
            self._settings.setValue(_STATE_KEY, json.dumps(self._state.to_dict()))
            self._settings.setValue(_SPLITTER_KEY, self.form_splitter.saveState())
        super().closeEvent(event)

    # Own presets.
    def _reload_presets(self) -> None:
        own = (
            user_presets.load_user_presets(self._options, self._user_presets_dir)
            if self._user_presets_dir is not None
            else []
        )
        all_presets = [*self._builtin_presets, *own]
        self._presets = {p.id: p for p in all_presets}
        self.side_panel.set_presets(all_presets)

    def _ask_save_preset(self) -> None:
        name, ok = QInputDialog.getText(
            self, "Save as preset", "Name for your preset (e.g. the game it is for):"
        )
        name = name.strip()
        if not ok or not name:
            return
        if user_presets.USER_PRESET_PREFIX + name in self._presets:
            answer = QMessageBox.question(
                self, "Save as preset", f"A preset named '{name}' exists. Replace it?"
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._preset_action("save", lambda: self.save_user_preset(name))

    def _ask_delete_preset(self, name: str) -> None:
        answer = QMessageBox.question(self, "Delete preset", f"Delete your preset '{name}'?")
        if answer == QMessageBox.StandardButton.Yes:
            self._preset_action("delete", lambda: self.delete_user_preset(name))

    def _preset_action(self, verb: str, action) -> None:
        try:
            action()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Presets", f"Could not {verb} the preset: {exc}")
