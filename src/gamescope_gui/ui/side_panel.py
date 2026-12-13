"""Left side panel: presets on top, category navigation below."""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gamescope_gui.core.presets import Preset

_ID = Qt.ItemDataRole.UserRole
_USER = Qt.ItemDataRole.UserRole + 1


class SidePanel(QWidget):
    preset_clicked = Signal(str)
    preset_hovered = Signal(str)
    category_clicked = Signal(str)
    save_requested = Signal()
    delete_requested = Signal(str)  # name of the user preset

    def __init__(self, presets: Iterable[Preset] = (), parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.presets = QListWidget()
        self.presets.setMouseTracking(True)  # itemEntered needs it
        self.presets.setWordWrap(True)
        self.presets.itemClicked.connect(lambda item: self.preset_clicked.emit(item.data(_ID)))
        self.presets.itemEntered.connect(lambda item: self.preset_hovered.emit(item.data(_ID)))
        self.presets.currentItemChanged.connect(self._update_delete_button)

        self.save_button = QPushButton("Save as preset...")
        self.save_button.setToolTip(
            "Save the current settings as your own preset, e.g. for one game. It shows up "
            "at the end of this list."
        )
        self.save_button.clicked.connect(self.save_requested)
        self.delete_button = QPushButton("Delete")
        self.delete_button.setToolTip("Delete the selected preset (only your own presets)")
        self.delete_button.clicked.connect(self._request_delete)
        self.delete_button.setEnabled(False)
        preset_buttons = QHBoxLayout()
        preset_buttons.addWidget(self.save_button, 1)
        preset_buttons.addWidget(self.delete_button)

        self.categories = QListWidget()
        self.categories.itemClicked.connect(lambda item: self.category_clicked.emit(item.text()))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("<b>Presets</b>"))
        layout.addWidget(self.presets, 1)
        layout.addLayout(preset_buttons)
        layout.addWidget(QLabel("<b>Categories</b>"))
        layout.addWidget(self.categories, 1)
        self.setMaximumWidth(260)
        self.set_presets(presets)

    def set_presets(self, presets: Iterable[Preset]) -> None:
        self.presets.clear()
        for preset in presets:
            item = QListWidgetItem(preset.name)
            item.setData(_ID, preset.id)
            item.setData(_USER, preset.user)
            item.setToolTip(preset.description)
            if preset.user:
                font = item.font()
                font.setItalic(True)
                item.setFont(font)
            self.presets.addItem(item)
        self._update_delete_button()

    def set_user_presets_enabled(self, enabled: bool) -> None:
        self.save_button.setVisible(enabled)
        self.delete_button.setVisible(enabled)

    def _selected_user_preset(self) -> QListWidgetItem | None:
        item = self.presets.currentItem()
        return item if item is not None and item.data(_USER) else None

    def _update_delete_button(self, *_args) -> None:
        self.delete_button.setEnabled(self._selected_user_preset() is not None)

    def _request_delete(self) -> None:
        item = self._selected_user_preset()
        if item is not None:
            self.delete_requested.emit(item.text())

    def set_categories(self, names: Iterable[str]) -> None:
        self.categories.clear()
        self.categories.addItems(list(names))

    def set_category_visible(self, name: str, visible: bool) -> None:
        for item in self.categories.findItems(name, Qt.MatchFlag.MatchExactly):
            item.setHidden(not visible)
