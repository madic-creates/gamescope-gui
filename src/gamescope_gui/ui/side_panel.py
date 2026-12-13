"""Left side panel: presets on top, category navigation below."""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from gamescope_gui.core.presets import Preset

_ID = Qt.ItemDataRole.UserRole


class SidePanel(QWidget):
    preset_clicked = Signal(str)
    preset_hovered = Signal(str)
    category_clicked = Signal(str)

    def __init__(self, presets: Iterable[Preset], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.presets = QListWidget()
        self.presets.setMouseTracking(True)  # itemEntered needs it
        self.presets.setWordWrap(True)
        for preset in presets:
            item = QListWidgetItem(preset.name)
            item.setData(_ID, preset.id)
            item.setToolTip(preset.description)
            self.presets.addItem(item)
        self.presets.itemClicked.connect(lambda item: self.preset_clicked.emit(item.data(_ID)))
        self.presets.itemEntered.connect(lambda item: self.preset_hovered.emit(item.data(_ID)))

        self.categories = QListWidget()
        self.categories.itemClicked.connect(lambda item: self.category_clicked.emit(item.text()))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("<b>Presets</b>"))
        layout.addWidget(self.presets, 1)
        layout.addWidget(QLabel("<b>Categories</b>"))
        layout.addWidget(self.categories, 1)
        self.setMaximumWidth(260)

    def set_categories(self, names: Iterable[str]) -> None:
        self.categories.clear()
        self.categories.addItems(list(names))

    def set_category_visible(self, name: str, visible: bool) -> None:
        for item in self.categories.findItems(name, Qt.MatchFlag.MatchExactly):
            item.setHidden(not visible)
