"""Entry point: detect gamescope and the monitor, then show the main window."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

from PySide6.QtCore import QSettings
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication

from gamescope_gui.core import user_presets
from gamescope_gui.core.detect import SteamInstall, detect_installs, probe_gamescope
from gamescope_gui.core.presets import load_presets
from gamescope_gui.core.schema import load_options
from gamescope_gui.core.state import Monitor
from gamescope_gui.ui.main_window import MainWindow


def _primary_monitor() -> Monitor | None:
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return None
    size = screen.size() * screen.devicePixelRatio()  # physical pixels, not scaled
    return Monitor(size.width(), size.height(), round(screen.refreshRate()))


def create_window(settings: QSettings | None, env: Mapping[str, str]) -> MainWindow:
    """Everything main() does before showing the window; needs a QApplication."""
    options = load_options()
    presets = load_presets(options)
    # Without a detected Steam, still probe the native gamescope so its flags are known.
    installs = detect_installs() or [SteamInstall.NATIVE]
    infos = [probe_gamescope(install) for install in installs]
    return MainWindow(
        options,
        presets,
        infos,
        _primary_monitor(),
        env,
        settings,
        user_presets.user_presets_dir(),
    )


APP_ID = "gamescope-gui"
# Must match Icon= in data/gamescope-gui.desktop.
ICON_NAME = "preferences-desktop-display"


def configure_app(app: QGuiApplication) -> None:
    """Names and icon. On Wayland the compositor finds the icon through the desktop file
    named after the app id; the window icon covers X11 and running without that file."""
    app.setOrganizationName(APP_ID)
    app.setApplicationName(APP_ID)
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(QIcon.fromTheme(ICON_NAME))


def main() -> int:
    app = QApplication(sys.argv)
    configure_app(app)
    window = create_window(QSettings(), os.environ)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
