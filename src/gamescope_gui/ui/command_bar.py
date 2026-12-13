"""Bottom bar: issues, other launch options, live command preview, Copy and Reset."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gamescope_gui.core.checks import Issue

_SEVERITY_PREFIX = {"warning": "Warning: ", "info": "Note: "}


class CommandBar(QWidget):
    reset_requested = Signal()
    import_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.issues = QListWidget()
        self.issues.setMaximumHeight(90)
        self.issues.setWordWrap(True)
        self.issues.hide()

        self.other_launch_options = QLineEdit()
        self.other_launch_options.setPlaceholderText(
            "Anything else you had in Steam, e.g. mangohud or PROTON_LOG=1"
        )
        self.other_launch_options.setToolTip(
            "Environment variables go in front of gamescope, wrappers like mangohud go "
            "right before %command%, and anything after %command% stays after it."
        )
        self.import_button = QPushButton("Import")
        self.import_button.setToolTip(
            "These launch options already contain gamescope. Move its settings into the "
            "form so you can edit them here."
        )
        self.import_button.clicked.connect(self.import_requested)
        self.import_button.hide()
        other_row = QHBoxLayout()
        other_row.addWidget(QLabel("Other launch options:"))
        other_row.addWidget(self.other_launch_options, 1)
        other_row.addWidget(self.import_button)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.preview.setMaximumHeight(70)
        self.preview.setToolTip("Paste this into the game's Steam launch options")

        self.copy_button = QPushButton("Copy")
        self.copy_button.setToolTip("Copy the launch options to the clipboard")
        self.copy_button.clicked.connect(self._copy)
        self.reset_button = QPushButton("Reset")
        self.reset_button.setToolTip("Clear every option and the other launch options")
        self.reset_button.clicked.connect(self.reset_requested)
        self.advanced_toggle = QCheckBox("Show advanced options")
        self.advanced_toggle.setToolTip(
            "Also show expert options: backends, embedded/session mode, VR, debugging"
        )
        buttons = QHBoxLayout()
        buttons.addWidget(self.advanced_toggle)
        buttons.addStretch(1)
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.reset_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self.issues)
        layout.addLayout(other_row)
        layout.addWidget(self.preview)
        layout.addLayout(buttons)

    def set_command(self, text: str) -> None:
        self.preview.setPlainText(text)

    def set_issues(self, issues: list[Issue]) -> None:
        self.issues.clear()
        for issue in issues:
            self.issues.addItem(_SEVERITY_PREFIX.get(issue.severity, "") + issue.message)
        self.issues.setVisible(bool(issues))

    def set_import_available(self, available: bool) -> None:
        self.import_button.setVisible(available)

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.preview.toPlainText())
