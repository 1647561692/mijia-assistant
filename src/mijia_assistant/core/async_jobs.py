"""通用后台任务线程。

插件只需传入无参 callable；成功/失败信号回到 Qt 主线程。
同一用户动作的防重入由插件页面自己的 busy 状态和入口判断负责。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QThread, Signal


class TaskThread(QThread):
    succeeded = Signal(object)
    failed = Signal(object)

    def __init__(self, func: Callable[[], Any]) -> None:
        super().__init__()
        self.func = func

    def run(self) -> None:
        try:
            self.succeeded.emit(self.func())
        except Exception as exc:  # noqa: BLE001 - 需要把异常带回 UI 展示
            self.failed.emit(exc)
