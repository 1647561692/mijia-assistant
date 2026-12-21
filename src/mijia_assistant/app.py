"""应用启动入口。"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .core.logging_setup import setup_logging
from .ui.icons import app_icon
from .ui.macos_icon import set_macos_dock_icon
from .ui.main_window import MainWindow


def main() -> int:
    setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("米家助手")
    app.setOrganizationName("LocalMijiaAssistant")
    icon = app_icon()
    app.setWindowIcon(icon)
    set_macos_dock_icon(icon.pixmap(256, 256))

    window = MainWindow()
    window.show()
    return app.exec()
