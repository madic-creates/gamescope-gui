"""Aspect ratio display, game resolution suggestions and a "keep proportions" shortcut."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from gamescope_gui.core.resolution import aspect_name, same_shape, suggest_game_resolutions
from gamescope_gui.core.state import Monitor

_PLACEHOLDER = "Suggest a game resolution..."
_SIZE_ROLE = Qt.ItemDataRole.UserRole + 1


def _describe(size: tuple[int, int] | None, note: str = "") -> str:
    if size is None:
        return "not set"
    shape = aspect_name(*size)
    extra = ", ".join(part for part in (shape, note) if part)
    return f"{size[0]} x {size[1]}" + (f" ({extra})" if extra else "")


class ResolutionHelper(QWidget):
    size_chosen = Signal(int, int)
    fit_requested = Signal()

    def __init__(self, monitor: Monitor | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.shapes = QLabel()
        self.shapes.setToolTip(
            "The shape (aspect ratio) of the picture gamescope shows and of the picture the "
            "game renders. When they differ, the scaling mode decides between black bars, "
            "cut-off edges or a distorted picture."
        )

        self.suggest = QComboBox()
        self.suggest.setToolTip(
            "Sets game width and height in one step. Sizes with a different shape than your "
            "monitor are shown with black bars when the scaling mode is Fit."
        )
        model = QStandardItemModel(self.suggest)
        model.appendRow(QStandardItem(_PLACEHOLDER))
        for group in suggest_game_resolutions(monitor):
            header = QStandardItem(group.title)
            header.setEnabled(False)
            font = header.font()
            font.setBold(True)
            header.setFont(font)
            model.appendRow(header)
            for size in group.sizes:
                item = QStandardItem("    " + size.label)
                item.setData((size.width, size.height), _SIZE_ROLE)
                model.appendRow(item)
        self.suggest.setModel(model)
        self.suggest.currentIndexChanged.connect(self._chosen)

        self.fit_button = QPushButton("Keep proportions (Fit)")
        self.fit_button.setToolTip(
            "Game and output have a different shape. Set the scaling mode to Fit so the "
            "picture keeps its proportions, with black bars instead of stretching."
        )
        self.fit_button.clicked.connect(self.fit_requested)
        self.fit_button.hide()

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.suggest, 1)
        row.addWidget(self.fit_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.shapes)
        layout.addLayout(row)

    def update_sizes(
        self,
        game: tuple[int, int] | None,
        output: tuple[int, int] | None,
        output_is_monitor: bool,
        scaler: str | None,
    ) -> None:
        out_text = _describe(output, "your monitor" if output_is_monitor else "")
        self.shapes.setText(f"Output: {out_text}    Game: {_describe(game)}")
        mismatch = (
            game is not None
            and output is not None
            and min(*game, *output) > 0
            and not same_shape(game, output)
        )
        self.fit_button.setVisible(mismatch and scaler not in ("fit", "integer"))

    def _chosen(self, index: int) -> None:
        size = self.suggest.itemData(index, _SIZE_ROLE)
        if size is None:
            return
        self.suggest.blockSignals(True)
        self.suggest.setCurrentIndex(0)
        self.suggest.blockSignals(False)
        self.size_chosen.emit(*size)
