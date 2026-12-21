"""主窗口：登录栈与登录后的插件主壳切换。"""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QStackedWidget

from ..core.async_jobs import TaskThread
from ..core.logging_setup import get_logger
from ..core.paths import (
    AUTH_PATH,
    AVATAR_DIR,
    DATABASE_PATH,
    DEVICE_CACHE_PATH,
    SETTINGS_PATH,
)
from ..core.plugin_api import NavigatorBus
from ..core.plugin_host import PluginHost
from ..core.records import OperationService
from ..core.settings_store import SettingsStore
from ..core.themes import DEFAULT_THEME, apply_theme
from ..xiaomi import MijiaGateway
from .login_page import LoginPage
from .shell import AppShell
from .workers import AuthCheckThread, LoginThread

logger = get_logger(__name__)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("米家助手（本地版）")
        self.resize(1040, 760)

        self.gateway = MijiaGateway(AUTH_PATH, DEVICE_CACHE_PATH)
        self.settings = SettingsStore(SETTINGS_PATH)
        self.gateway.selected_home_id = str(
            self.settings.get("selected_home_id", "") or ""
        )
        apply_theme(
            QApplication.instance(),
            str(self.settings.get("theme", DEFAULT_THEME)),
        )
        self.records = OperationService(DATABASE_PATH)
        self.navigator = NavigatorBus()
        self.plugin_host = PluginHost(
            gateway=self.gateway,
            records=self.records,
            settings=self.settings,
            navigator=self.navigator,
        )
        self.plugin_host.discover_and_load()

        self.auth_thread: AuthCheckThread | None = None
        self.login_thread: LoginThread | None = None
        self.device_sync_thread: TaskThread | None = None
        self.home_list_thread: TaskThread | None = None
        self.shell: AppShell | None = None

        self.login_page = LoginPage()
        self.stack = QStackedWidget(self)
        self.stack.addWidget(self.login_page)
        self.setCentralWidget(self.stack)

        self.login_page.retry_requested.connect(self.start_login)
        self.start_auth_check()

    def start_auth_check(self) -> None:
        self.stack.setCurrentWidget(self.login_page)
        self.login_page.show_loading("正在检查本机登录状态…")

        thread = AuthCheckThread(self.gateway)
        self.auth_thread = thread
        thread.finished_check.connect(self.on_auth_checked)
        thread.finished.connect(self._clear_auth_thread)
        thread.start()

    def on_auth_checked(self, available: bool) -> None:
        if available:
            logger.info("使用本机凭证进入主界面")
            self.show_shell()
        else:
            self.start_login()

    def start_login(self) -> None:
        if self.login_thread is not None and self.login_thread.isRunning():
            return

        self.stack.setCurrentWidget(self.login_page)
        self.login_page.show_loading("正在获取二维码…")
        logger.info("开始米家扫码登录")

        thread = LoginThread(self.gateway)
        self.login_thread = thread
        thread.qr_ready.connect(self.login_page.show_qr)
        thread.succeeded.connect(self.on_login_succeeded)
        thread.failed.connect(self.on_login_failed)
        thread.finished.connect(self._clear_login_thread)
        thread.start()

    def on_login_succeeded(self) -> None:
        logger.info("米家登录成功")
        self.show_shell()

    def on_login_failed(self, message: str) -> None:
        logger.error("米家登录失败：%s", message)
        self.login_page.show_error(message)

    def show_shell(self) -> None:
        if self.shell is None:
            self.shell = AppShell(self.plugin_host)
            self.navigator.bind(self.shell, self.start_login)
            self.shell.relogin_requested.connect(self.start_login)
            self.shell.sync_devices_requested.connect(
                lambda: self.sync_device_names(manual=True)
            )
            self.shell.home_changed.connect(self.change_home)
            self.shell.avatar_change_requested.connect(self.choose_avatar)
            self.shell.home_page.set_homes(
                [],
                str(self.settings.get("selected_home_id", "") or ""),
                str(self.settings.get("selected_home_name", "") or ""),
            )
            self.stack.addWidget(self.shell)
            self.load_homes()
            self.sync_device_names()
        else:
            self.shell.refresh_account()
            self.shell.go_home()

        self.stack.setCurrentWidget(self.shell)

    def load_homes(self) -> None:
        if self.shell is None:
            return
        if self.home_list_thread is not None and self.home_list_thread.isRunning():
            return

        thread = TaskThread(self.gateway.list_homes)
        self.home_list_thread = thread

        def on_homes_loaded(homes) -> None:
            if self.shell is None:
                return
            selected_id = str(self.settings.get("selected_home_id", "") or "")
            selected_name = str(self.settings.get("selected_home_name", "") or "")
            self.shell.home_page.set_homes(homes, selected_id, selected_name)

        def on_homes_failed(exc: BaseException) -> None:
            logger.warning("家庭列表加载失败：%s", exc)

        def on_finished() -> None:
            self.home_list_thread = None

        thread.succeeded.connect(on_homes_loaded)
        thread.failed.connect(on_homes_failed)
        thread.finished.connect(on_finished)
        thread.start()

    def change_home(self, home_id: str) -> None:
        if self.shell is None:
            return
        combo = self.shell.home_page.home_combo
        home_name = combo.currentText() if home_id else ""
        self.gateway.selected_home_id = home_id
        self.settings.set("selected_home_id", home_id)
        self.settings.set("selected_home_name", home_name)
        logger.info("切换米家家庭：%s", home_name or "全部家庭")

        xiaoai_plugin = self.plugin_host.plugins.get("xiaoai_speaker")
        if (
            xiaoai_plugin is not None
            and xiaoai_plugin.available
            and xiaoai_plugin.instance is not None
            and getattr(xiaoai_plugin.instance, "page", None) is not None
        ):
            xiaoai_plugin.instance.refresh_speakers()

        self.sync_device_names(manual=True)

    def choose_avatar(self) -> None:
        if self.shell is None:
            return

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择头像图片",
            "",
            "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if not file_path:
            return

        source = Path(file_path)
        pixmap = QPixmap(file_path)
        if pixmap.isNull():
            self.shell.home_page.set_sync_message("头像图片无法读取，请换一张。", "danger")
            return

        summary = self.gateway.auth_summary() or {}
        user_id = str(summary.get("user_id", "local") or "local")
        suffix = source.suffix.lower()
        if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
            suffix = ".png"
        destination = AVATAR_DIR / f"{user_id}{suffix}"
        shutil.copyfile(source, destination)
        self.settings.set("avatar_path", str(destination))
        self.shell.refresh_account()
        self.shell.home_page.set_sync_message("头像已更新。", "success", 3000)

    def sync_device_names(self, manual: bool = False) -> None:
        """同步房间/设备名缓存；运行中拒绝并发请求，避免连续点击。"""

        if self.device_sync_thread is not None and self.device_sync_thread.isRunning():
            if manual and self.shell is not None:
                self.shell.home_page.set_sync_message("正在同步，请勿重复点击。", "warning")
            return

        if self.shell is not None:
            self.shell.home_page.set_sync_busy(True)

        thread = TaskThread(self.gateway.list_speakers)
        self.device_sync_thread = thread

        def on_speakers_synced(speakers) -> None:
            logger.info("设备名称缓存已同步：%s 台音箱", len(speakers))
            updated = 0
            for speaker in speakers:
                updated += self.records.update_device_name_by_did(
                    speaker.did,
                    speaker.full_name,
                )
            if self.shell is not None:
                if updated:
                    message = (
                        f"已同步 {len(speakers)} 台音箱，"
                        f"更新 {updated} 条历史记录中的设备名称。"
                    )
                else:
                    message = f"已同步 {len(speakers)} 台音箱，设备名称均为最新。"
                self.shell.home_page.set_sync_message(message, "success", 4000)

        def on_sync_failed(exc: BaseException) -> None:
            logger.warning("设备名称同步失败：%s", exc)
            if self.shell is not None:
                self.shell.home_page.set_sync_message(
                    f"设备名同步失败：{exc}",
                    "danger",
                    duration_ms=0,
                )

        def on_finished() -> None:
            if self.shell is not None:
                self.shell.home_page.set_sync_busy(False)
            self.device_sync_thread = None

        thread.succeeded.connect(on_speakers_synced)
        thread.failed.connect(on_sync_failed)
        thread.finished.connect(on_finished)
        thread.start()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        try:
            self.plugin_host.shutdown_all()
            self.records.close()
        finally:
            super().closeEvent(event)

    def _clear_auth_thread(self) -> None:
        self.auth_thread = None

    def _clear_login_thread(self) -> None:
        self.login_thread = None
