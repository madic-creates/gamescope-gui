"""Explanation panel: plain-language help for the focused/hovered option or preset."""

from __future__ import annotations

from html import escape

from PySide6.QtWidgets import QTextBrowser, QVBoxLayout, QWidget

from gamescope_gui.core.presets import Preset
from gamescope_gui.core.schema import Option

_PLACEHOLDER = (
    "Point at or click an option to see what it does, when to use it and what to "
    "watch out for. Pick a preset on the left to get a sensible starting point."
)


class ExplanationPanel(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.setMinimumHeight(60)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.browser)
        self.clear()

    def text(self) -> str:
        return self.browser.toPlainText()

    def clear(self) -> None:
        self.browser.setHtml(f"<p>{escape(_PLACEHOLDER)}</p>")

    def show_option(self, option: Option) -> None:
        parts = [
            f"<h3>{escape(option.label)}</h3>",
            f"<p><i>{escape(option.summary)}</i></p>",
            f"<p>{escape(option.explanation)}</p>",
            f"<p><b>When to use:</b> {escape(option.when_to_use)}</p>",
        ]
        if option.choices:
            items = "".join(
                f"<li><b>{escape(c.label)}:</b> {escape(c.description)}</li>"
                for c in option.choices
                if c.description
            )
            if items:
                parts.append(f"<p><b>Choices:</b></p><ul>{items}</ul>")
        if option.warnings:
            items = "".join(f"<li>{escape(w)}</li>" for w in option.warnings)
            parts.append(f"<p><b>Warnings:</b></p><ul>{items}</ul>")
        self.browser.setHtml("".join(parts))

    def show_preset(self, preset: Preset) -> None:
        self.browser.setHtml(
            f"<h3>Preset: {escape(preset.name)}</h3><p>{escape(preset.description)}</p>"
            "<p><i>Click to apply. You can combine presets and tweak every value "
            "afterwards.</i></p>"
        )
