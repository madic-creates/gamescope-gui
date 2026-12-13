"""Entry point: detect gamescope and the monitor, then show the main window."""

from __future__ import annotations

import os
import sys

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from gamescope_gui.core.detect import SteamInstall, detect_installs, probe_gamescope
from gamescope_gui.core.schema import load_options
from gamescope_gui.core.state import Monitor
from gamescope_gui.ui.main_window import MainWindow


def _primary_monitor() -> Monitor | None:
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return None
    size = screen.size() * screen.devicePixelRatio()  # physical pixels, not scaled
    return Monitor(size.width(), size.height(), round(screen.refreshRate()))


def _load_presets() -> list:
    # TODO(Task 10): presets live in core/presets.py on another branch; drop this fallback.
    try:
        from gamescope_gui.core.presets import load_presets
    except ImportError:
        return []
    return load_presets()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("gamescope-gui")
    options = load_options()
    # Without a detected Steam, still probe the native gamescope so its flags are known.
    installs = detect_installs() or [SteamInstall.NATIVE]
    infos = [probe_gamescope(install) for install in installs]
    window = MainWindow(options, _load_presets(), infos, _primary_monitor(), os.environ)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
