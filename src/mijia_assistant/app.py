"""应用启动入口。"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication


def ensure_standard_streams() -> None:
    """Provide file-like streams for pythonw.exe launched without a console.

    Some dependencies assume ``sys.stdout``/``sys.stderr`` always exist and call
    methods such as ``isatty()`` during import. On Windows GUI launches these
    streams can be ``None``, so redirect them to local log files before importing
    those dependencies.
    """

    if sys.stdout is not None and sys.stderr is not None:
        return

    log_dir = Path(__file__).resolve().parents[2] / "data" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    if sys.stdout is None:
        sys.stdout = (log_dir / "pythonw-stdout.log").open(
            "a", encoding="utf-8"
        )
    if sys.stderr is None:
        sys.stderr = (log_dir / "pythonw-stderr.log").open(
            "a", encoding="utf-8"
        )


ensure_standard_streams()

from .core.logging_setup import setup_logging  # noqa: E402
from .ui.icons import app_icon  # noqa: E402
from .ui.macos_icon import set_macos_dock_icon  # noqa: E402
from .ui.main_window import MainWindow  # noqa: E402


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
