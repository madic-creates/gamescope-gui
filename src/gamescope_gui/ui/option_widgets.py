"""One editor widget per option type. Every widget starts "not set" and can be cleared."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gamescope_gui.core.helpparse import HelpFlag
from gamescope_gui.core.schema import Option

NOT_SET = "not set"
_INT_LIMIT = 2**31 - 2
_FLOAT_LIMIT = 1e6


class OptionWidget(QWidget):
    """Label, editor and clear button for one option. `value()` is None while not set."""

    value_changed = Signal(str, object)

    def __init__(self, option: Option, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._option = option
        self._suggestion: Any | None = None
        self._last: Any | None = None
        self.label = QLabel(option.label)
        self.editor = self._make_editor()
        self.clear_button = QToolButton()
        self.clear_button.setText("Clear")
        self.clear_button.setToolTip("Remove this option from the command")
        self.clear_button.clicked.connect(lambda: self.set_value(None))
        self.issue_marker = QLabel()
        icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxWarning)
        self.issue_marker.setPixmap(icon.pixmap(16, 16))
        self.issue_marker.hide()
        # The marker shares the label's fixed-width column, so showing it never moves the editor.
        label_box = QWidget()
        label_box.setMinimumWidth(200)
        label_row = QHBoxLayout(label_box)
        label_row.setContentsMargins(0, 0, 0, 0)
        label_row.addWidget(self.label)
        label_row.addWidget(self.issue_marker)
        label_row.addStretch(1)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label_box)
        layout.addWidget(self.editor, 1)
        self._add_extra_buttons(layout)
        layout.addWidget(self.clear_button)
        self.setToolTip(option.summary)
        self._refresh_marking()

    @property
    def option(self) -> Option:
        return self._option

    @property
    def suggestion(self) -> Any | None:
        return self._suggestion

    def value(self) -> Any | None:
        return self._editor_value()

    def is_set(self) -> bool:
        return self.value() is not None

    def set_value(self, value: Any | None) -> None:
        self._set_editor_value(value)
        self._editor_changed()

    def set_available(self, available: bool, reason: str | None) -> None:
        self.setEnabled(available)
        self.setToolTip(self._option.summary if available or not reason else reason)

    def set_suggestion(self, value: Any | None) -> None:
        self._suggestion = value
        self._show_suggestion()

    def set_issues(self, messages: list[str]) -> None:
        """Show a warning marker after the label with the messages as its tooltip."""
        self.issue_marker.setToolTip("\n\n".join(messages))
        self.issue_marker.setVisible(bool(messages))

    def set_overridden(self, overridden: bool) -> None:
        """Highlight a value that a later preset replaced."""
        self.setProperty("overridden", overridden)
        self.label.setStyleSheet(
            "QLabel { border-left: 3px solid #e0a000; padding-left: 4px; }" if overridden else ""
        )
        self.label.setToolTip("A later preset changed this value." if overridden else "")

    # Subclass hooks.
    def _make_editor(self) -> QWidget:
        raise NotImplementedError

    def _editor_value(self) -> Any | None:
        raise NotImplementedError

    def _set_editor_value(self, value: Any | None) -> None:
        raise NotImplementedError

    def _show_suggestion(self) -> None:
        pass

    def _add_extra_buttons(self, layout: QHBoxLayout) -> None:
        pass

    def _editor_changed(self, *_: Any) -> None:
        value = self._editor_value()
        self._refresh_marking()
        if value != self._last or type(value) is not type(self._last):
            self._last = value
            self.value_changed.emit(self._option.id, value)

    def _refresh_marking(self) -> None:
        font = self.label.font()
        font.setBold(self.is_set())
        self.label.setFont(font)
        self.clear_button.setEnabled(self.is_set())


class BoolOptionWidget(OptionWidget):
    """Checked means the flag is emitted; unchecked means not set."""

    def _make_editor(self) -> QWidget:
        box = QCheckBox("On")
        box.toggled.connect(self._editor_changed)
        return box

    def _editor_value(self) -> Any | None:
        return True if self.editor.isChecked() else None

    def _set_editor_value(self, value: Any | None) -> None:
        self.editor.blockSignals(True)
        self.editor.setChecked(bool(value))
        self.editor.blockSignals(False)


def _decimals(option: Option) -> int:
    """At least 4 places, so values from a saved preset or an import (e.g. 0.125) survive."""
    places = 4
    for number in (option.step, option.min, option.max):
        if number is None:
            continue
        text = repr(float(number)).rstrip("0")
        if "." in text:
            places = max(places, len(text.split(".")[1]))
    return min(places, 6)


class _NullableSpinMixin:
    """The spin box minimum is a sentinel shown as "not set". The first step up from it
    jumps to the suggestion (or the gamescope default, or the lowest valid value)."""

    start_value: Any | None = None

    def is_null(self) -> bool:
        return self.value() <= self.minimum()

    def stepBy(self, steps: int) -> None:
        if self.is_null():
            if steps > 0:
                self.setValue(self.start_value)
            return
        super().stepBy(steps)

    def wheelEvent(self, event) -> None:
        # Scrolling the form must not change values by accident.
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class _NullableSpinBox(_NullableSpinMixin, QSpinBox):
    pass


class _NullableDoubleSpinBox(_NullableSpinMixin, QDoubleSpinBox):
    pass


class NumberOptionWidget(OptionWidget):
    """Spin box with a "not set" state below the valid range."""

    def _make_editor(self) -> QWidget:
        opt = self._option
        if opt.type == "int":
            spin: QSpinBox | QDoubleSpinBox = _NullableSpinBox()
            low = int(opt.min) if opt.min is not None else -_INT_LIMIT
            high = int(opt.max) if opt.max is not None else _INT_LIMIT
            spin.setRange(low - 1, high)
            spin.setSingleStep(int(opt.step) if opt.step else 1)
        else:
            spin = _NullableDoubleSpinBox()
            spin.setDecimals(_decimals(opt))
            step = float(opt.step) if opt.step else 0.1
            low = float(opt.min) if opt.min is not None else -_FLOAT_LIMIT
            high = float(opt.max) if opt.max is not None else _FLOAT_LIMIT
            spin.setRange(low - step, high)
            spin.setSingleStep(step)
        self._low = low
        spin.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        spin.setValue(spin.minimum())
        spin.valueChanged.connect(self._editor_changed)
        self._update_start(spin)
        spin.setSpecialValueText(NOT_SET)
        return spin

    def _update_start(self, spin: QSpinBox | QDoubleSpinBox) -> None:
        for candidate in (self._suggestion, self._option.default, self._low):
            if candidate is not None and spin.minimum() < candidate <= spin.maximum():
                spin.start_value = candidate
                return

    def _editor_value(self) -> Any | None:
        if self.editor.is_null():
            return None
        return self.editor.value()

    def _set_editor_value(self, value: Any | None) -> None:
        self.editor.blockSignals(True)
        self.editor.setValue(self.editor.minimum() if value is None else value)
        self.editor.blockSignals(False)

    def _show_suggestion(self) -> None:
        self._update_start(self.editor)
        text = NOT_SET if self._suggestion is None else f"{NOT_SET} (suggested: {self._suggestion})"
        self.editor.setSpecialValueText(text)


class EnumOptionWidget(OptionWidget):
    """Combo box whose first entry means "not set"."""

    def _make_editor(self) -> QWidget:
        combo = QComboBox()
        combo.addItem(self._not_set_text(), None)
        for choice in self._option.choices:
            combo.addItem(choice.label, choice.value)
            combo.setItemData(combo.count() - 1, choice.description, Qt.ItemDataRole.ToolTipRole)
        combo.currentIndexChanged.connect(self._editor_changed)
        return combo

    def _not_set_text(self) -> str:
        hint = self._suggestion if self._suggestion is not None else self._option.default
        return f"({NOT_SET})" if hint is None else f"({NOT_SET}, gamescope uses {hint})"

    def _editor_value(self) -> Any | None:
        return self.editor.currentData()

    def _set_editor_value(self, value: Any | None) -> None:
        index = self.editor.findData(value) if value is not None else 0
        self.editor.blockSignals(True)
        self.editor.setCurrentIndex(max(index, 0))
        self.editor.blockSignals(False)

    def _show_suggestion(self) -> None:
        self.editor.setItemText(0, self._not_set_text())


class TextOptionWidget(OptionWidget):
    """Line edit; empty means not set. Paths get a browse button."""

    def _make_editor(self) -> QWidget:
        edit = QLineEdit()
        edit.setPlaceholderText(NOT_SET)
        edit.textChanged.connect(self._editor_changed)
        return edit

    def _add_extra_buttons(self, layout: QHBoxLayout) -> None:
        if self._option.type != "path":
            return
        self.browse_button = QToolButton()
        self.browse_button.setText("Browse...")
        self.browse_button.clicked.connect(self._browse)
        layout.addWidget(self.browse_button)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self._option.label, self.editor.text())
        if path:
            self.set_value(path)

    def _editor_value(self) -> Any | None:
        return self.editor.text() or None

    def _set_editor_value(self, value: Any | None) -> None:
        self.editor.blockSignals(True)
        self.editor.setText("" if value is None else str(value))
        self.editor.blockSignals(False)

    def _show_suggestion(self) -> None:
        text = NOT_SET if self._suggestion is None else f"{NOT_SET} (suggested: {self._suggestion})"
        self.editor.setPlaceholderText(text)


_WIDGETS: dict[str, type[OptionWidget]] = {
    "bool": BoolOptionWidget,
    "int": NumberOptionWidget,
    "float": NumberOptionWidget,
    "enum": EnumOptionWidget,
    "string": TextOptionWidget,
    "path": TextOptionWidget,
}


def make_option_widget(option: Option) -> OptionWidget:
    return _WIDGETS[option.type](option)


class UnknownFlagsSection(QGroupBox):
    """Flags the installed gamescope offers that the app does not know yet: flag, raw help
    text and a free value field. A non-empty field, or a ticked box, adds the flag."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Unknown options", parent)
        self._rows: dict[str, tuple[QCheckBox, QLineEdit]] = {}
        layout = QVBoxLayout(self)
        intro = QLabel(
            "Your gamescope offers these options, but this app does not know them yet. "
            "Only the gamescope help text is available. Tick an option to add it, and "
            "type a value if it needs one."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self._grid = QGridLayout()
        layout.addLayout(self._grid)

    def flags(self) -> list[str]:
        return list(self._rows)

    def editor(self, flag: str) -> QLineEdit:
        return self._rows[flag][1]

    def set_flags(
        self, flags: list[HelpFlag], values: dict[str, str], unused: set[str] = frozenset()
    ) -> None:
        """Rebuild the rows for `flags`, filled from `values` (extra flags of the state).
        Flags in `unused` are kept but marked: the installed gamescope does not list them."""
        while self._grid.count():
            item = self._grid.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._rows.clear()
        mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        for row, flag in enumerate(flags):
            box = QCheckBox(flag.long if not flag.short else f"{flag.long} ({flag.short})")
            box.setFont(mono)
            edit = QLineEdit()
            edit.setPlaceholderText("value (leave empty for an on/off option)")
            note = flag.text or "(no help text)"
            if flag.long in unused:
                note = (
                    "Not used: your installed gamescope does not list this option, so it is "
                    f"left out of the command. {note}"
                )
                box.setStyleSheet("QCheckBox { color: palette(mid); }")
            help_text = QLabel(note)
            help_text.setWordWrap(True)
            self._grid.addWidget(box, row * 2, 0)
            self._grid.addWidget(edit, row * 2, 1)
            self._grid.addWidget(help_text, row * 2 + 1, 0, 1, 2)
            self._rows[flag.long] = (box, edit)
            if flag.long in values:
                edit.setText(values[flag.long])
                box.setChecked(True)
            # Typing a value ticks the box, clearing it unticks; tick alone for on/off flags.
            edit.textChanged.connect(lambda text, b=box: b.setChecked(bool(text)))
            edit.textChanged.connect(self.changed)
            box.toggled.connect(self.changed)

    def values(self) -> dict[str, str]:
        return {
            flag: edit.text()
            for flag, (box, edit) in self._rows.items()
            if box.isChecked() or edit.text()
        }
