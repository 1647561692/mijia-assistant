"""登录相关 QThread。插件自身的网络任务使用 core.async_jobs.TaskThread。"""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from ..xiaomi import MijiaGateway


class AuthCheckThread(QThread):
    finished_check = Signal(bool)

    def __init__(self, gateway: MijiaGateway) -> None:
        super().__init__()
        self.gateway = gateway

    def run(self) -> None:
        self.finished_check.emit(self.gateway.check_available())


class LoginThread(QThread):
    qr_ready = Signal(bytes)
    succeeded = Signal()
    failed = Signal(str)

    def __init__(self, gateway: MijiaGateway) -> None:
        super().__init__()
        self.gateway = gateway

    def run(self) -> None:
        try:
            session = self.gateway.begin_qr_login()
            if session is not None:
                self.qr_ready.emit(session.qr_png)
                self.gateway.complete_qr_login(session)
            self.succeeded.emit()
        except Exception as exc:  # noqa: BLE001 - 登录错误需要展示给用户
            self.failed.emit(str(exc))
