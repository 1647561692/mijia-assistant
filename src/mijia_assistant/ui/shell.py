"""登录后的主壳：账号区、插件宫格、外观设置和插件详情导航。"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.plugin_host import LoadedPlugin, PluginHost
from ..core.record_export import STATUS_TEXT
from ..core.themes import DEFAULT_THEME, THEMES, apply_theme, status_color
from .icons import plugin_icon, render_avatar_pixmap


class PluginCard(QFrame):
    clicked = Signal(str)

    def __init__(
        self,
        plugin_id: str,
        icon: QPixmap | str,
        name: str,
        description: str,
        origin: str = "bundled",
    ) -> None:
        super().__init__()
        self.plugin_id = plugin_id
        self.setObjectName("PluginCard")
        self.setMinimumSize(200, 154)
        self.setMaximumWidth(280)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 16)
        layout.setSpacing(8)

        top_row = QHBoxLayout()
        icon_badge = QLabel()
        icon_badge.setFixedSize(46, 46)
        icon_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if isinstance(icon, QPixmap):
            icon_badge.setPixmap(
                icon.scaled(
                    42,
                    42,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        else:
            icon_badge.setObjectName("PluginIcon")
            icon_badge.setText(str(icon))
            icon_badge.setStyleSheet("font-size: 24px;")
        top_row.addWidget(icon_badge)
        top_row.addStretch(1)
        if origin != "bundled":
            badge = QLabel("第三方")
            badge.setObjectName("Badge")
            top_row.addWidget(badge)
        layout.addLayout(top_row)

        name_label = QLabel(name)
        name_label.setObjectName("CardTitle")
        desc_label = QLabel(description)
        desc_label.setObjectName("MutedLabel")
        desc_label.setWordWrap(True)

        layout.addWidget(name_label)
        layout.addWidget(desc_label)
        layout.addStretch(1)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.plugin_id)
        super().mousePressEvent(event)


class HomePage(QWidget):
    open_plugin_requested = Signal(str)
    open_settings_requested = Signal()
    relogin_requested = Signal()
    sync_devices_requested = Signal()
    home_changed = Signal(str)
    avatar_change_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._plugins: list[LoadedPlugin] = []
        self._cards: list[PluginCard] = []
        self._avatar_path = ""
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(18)

        title_row = QHBoxLayout()
        title = QLabel("米家助手")
        title.setObjectName("AppTitle")
        title_row.addWidget(title)
        title_row.addStretch(1)
        self.settings_button = QPushButton("界面设置")
        self.settings_button.setMinimumHeight(34)
        title_row.addWidget(self.settings_button)
        root.addLayout(title_row)

        self.account_card = QFrame()
        self.account_card.setObjectName("AccountCard")
        account_layout = QHBoxLayout(self.account_card)
        account_layout.setContentsMargins(18, 16, 18, 16)
        account_layout.setSpacing(14)

        self.avatar_button = QPushButton()
        self.avatar_button.setObjectName("AvatarButton")
        self.avatar_button.setFixedSize(58, 58)
        self.avatar_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.avatar_button.setToolTip("点击选择本地头像")
        self.avatar_button.clicked.connect(self.avatar_change_requested.emit)
        account_layout.addWidget(self.avatar_button, 0, Qt.AlignmentFlag.AlignTop)

        account_text = QVBoxLayout()
        account_text.setSpacing(5)
        self.account_title = QLabel("米家账号")
        self.account_title.setObjectName("CardTitle")
        self.account_detail = QLabel("正在读取登录信息…")
        self.account_detail.setObjectName("MutedLabel")
        self.account_detail.setWordWrap(True)

        home_row = QHBoxLayout()
        home_row.setSpacing(8)
        home_label = QLabel("家庭")
        home_label.setObjectName("MutedLabel")
        self.home_combo = QComboBox()
        self.home_combo.setMinimumHeight(32)
        self.home_combo.currentIndexChanged.connect(self._emit_home_changed)
        home_row.addWidget(home_label)
        home_row.addWidget(self.home_combo, 1)
        account_text.addLayout(home_row)

        self.sync_status_label = QLabel("")
        self.sync_status_label.setObjectName("MutedLabel")
        self.sync_status_label.setWordWrap(True)
        self.sync_status_label.hide()
        self.sync_message_timer = QTimer(self)
        self.sync_message_timer.setSingleShot(True)
        self.sync_message_timer.timeout.connect(self.clear_sync_message)
        account_text.addWidget(self.account_title)
        account_text.addWidget(self.account_detail)
        account_text.addWidget(self.sync_status_label)
        account_layout.addLayout(account_text, 1)

        button_column = QVBoxLayout()
        button_column.setSpacing(8)
        self.sync_button = QPushButton("同步房间设备名")
        self.sync_button.setMinimumHeight(34)
        self.relogin_button = QPushButton("切换 / 重新登录")
        self.relogin_button.setMinimumHeight(34)
        button_column.addWidget(self.sync_button)
        button_column.addWidget(self.relogin_button)
        account_layout.addLayout(button_column)
        root.addWidget(self.account_card)

        plugin_header = QHBoxLayout()
        plugin_title = QLabel("我的插件")
        plugin_title.setObjectName("SectionTitle")
        plugin_header.addWidget(plugin_title)
        plugin_header.addStretch(1)
        root.addLayout(plugin_header)

        self.plugins_container = QWidget()
        self.plugins_grid = QGridLayout(self.plugins_container)
        self.plugins_grid.setContentsMargins(0, 0, 0, 0)
        self.plugins_grid.setHorizontalSpacing(14)
        self.plugins_grid.setVerticalSpacing(14)
        self.plugins_grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        root.addWidget(self.plugins_container)

        self.empty_label = QLabel("主页还没有显示的插件，可点击右上角“界面设置”开启。")
        self.empty_label.setObjectName("MutedLabel")
        self.empty_label.setWordWrap(True)
        self.empty_label.hide()
        root.addWidget(self.empty_label)

        self.recent_card = QFrame()
        self.recent_card.setObjectName("RecentCard")
        recent_layout = QVBoxLayout(self.recent_card)
        recent_layout.setContentsMargins(18, 16, 18, 14)
        recent_layout.setSpacing(10)

        recent_header = QHBoxLayout()
        recent_title = QLabel("最近操作")
        recent_title.setObjectName("CardTitle")
        recent_header.addWidget(recent_title)
        recent_header.addStretch(1)
        self.view_history_button = QPushButton("查看全部记录")
        self.view_history_button.setMinimumHeight(32)
        recent_header.addWidget(self.view_history_button)
        recent_layout.addLayout(recent_header)

        self.recent_list_layout = QVBoxLayout()
        self.recent_list_layout.setSpacing(8)
        recent_layout.addLayout(self.recent_list_layout)
        root.addWidget(self.recent_card)

        root.addStretch(1)

        self.settings_button.clicked.connect(self.open_settings_requested.emit)
        self.view_history_button.clicked.connect(
            lambda: self.open_plugin_requested.emit("operation_history")
        )
        self.relogin_button.clicked.connect(self.relogin_requested.emit)
        self.sync_button.clicked.connect(self.sync_devices_requested.emit)
        self.set_avatar("", "")

    def set_avatar(self, image_path: str = "", fallback_text: str = "米") -> None:
        self._avatar_path = image_path or ""
        pixmap = render_avatar_pixmap(116, self._avatar_path, fallback_text)
        self.avatar_button.setIcon(QPixmap(pixmap))
        self.avatar_button.setIconSize(self.avatar_button.size() * 0.92)

    def set_homes(
        self,
        homes: list[Any],
        selected_home_id: str = "",
        selected_home_name: str = "",
    ) -> None:
        self.home_combo.blockSignals(True)
        self.home_combo.clear()
        self.home_combo.addItem("全部家庭", "")
        for home in homes:
            self.home_combo.addItem(home.name, home.id)

        selected = str(selected_home_id or "")
        if selected and self.home_combo.findData(selected) < 0:
            self.home_combo.addItem(selected_home_name or f"家庭 {selected}", selected)

        index = self.home_combo.findData(selected)
        self.home_combo.setCurrentIndex(max(0, index))
        self.home_combo.blockSignals(False)

    def selected_home_id(self) -> str:
        return str(self.home_combo.currentData() or "")

    def _emit_home_changed(self, _index: int) -> None:
        self.home_changed.emit(self.selected_home_id())

    def set_account(self, summary: dict[str, str] | None) -> None:
        if not summary:
            self.account_title.setText(
                f"<span style='color:{status_color('danger')};'>●</span> 未检测到登录信息"
            )
            self.account_detail.setText("请重新扫码登录。")
            self.set_avatar("", "米")
            return

        state = summary.get("expire_state", "unknown")
        level = {
            "valid": "success",
            "expiring": "warning",
            "expired": "danger",
            "unknown": "info",
        }.get(state, "info")
        state_text = {
            "valid": "登录状态正常",
            "expiring": "凭证即将到期",
            "expired": "凭证可能已过期",
            "unknown": "登录状态未知",
        }.get(state, "登录状态未知")
        self.set_avatar(self._avatar_path, summary.get("user_id", "米")[-1:])
        color = status_color(level)
        days = summary.get("expire_days", "")
        days_text = ""
        if state == "expiring" and days:
            days_text = f"（剩余 {days} 天）"
        elif state == "expired":
            days_text = "（建议重新扫码）"

        self.account_title.setText(
            f"<span style='color:{color};'>●</span> "
            f"{state_text}：{summary.get('user_id', '米家账号')}{days_text}"
        )
        save_time = summary.get("save_time", "未知")
        expire_time = summary.get("expire_time", "未知")
        self.account_detail.setText(
            f"登录时间：{save_time}    凭证到期时间：{expire_time}"
        )
        security_hint = "登录令牌仅保存在本机；到期后可重新扫码，部分情况下会自动刷新。"
        self.account_title.setToolTip(security_hint)
        self.account_detail.setToolTip(security_hint)

    def set_sync_busy(self, busy: bool) -> None:
        if busy:
            self.clear_sync_message()
        self.sync_button.setEnabled(not busy)
        self.home_combo.setEnabled(not busy)
        self.sync_button.setText("同步中…" if busy else "重新同步房间设备名")

    def set_sync_message(
        self,
        message: str,
        level: str = "info",
        duration_ms: int = 4000,
    ) -> None:
        if not message:
            self.clear_sync_message()
            return

        self.sync_status_label.setStyleSheet(f"color: {status_color(level)};")
        self.sync_status_label.setText(message)
        self.sync_status_label.show()
        self.sync_message_timer.stop()
        if duration_ms > 0:
            self.sync_message_timer.start(duration_ms)

    def clear_sync_message(self) -> None:
        self.sync_message_timer.stop()
        self.sync_status_label.clear()
        self.sync_status_label.hide()

    def set_plugins(self, plugins: list[LoadedPlugin]) -> None:
        self._plugins = plugins
        self._clear_grid()

        if not plugins:
            self.empty_label.show()
            return
        self.empty_label.hide()

        self._cards = []
        for loaded in plugins:
            manifest = loaded.manifest
            icon = plugin_icon(manifest.icon, manifest.id, 96).pixmap(84, 84)
            card = PluginCard(
                manifest.id,
                icon,
                manifest.name,
                manifest.description,
                manifest.origin,
            )
            card.clicked.connect(self.open_plugin_requested.emit)
            self._cards.append(card)
        self._relayout_cards()

    def set_recent_records(self, records: list[dict[str, Any]]) -> None:
        while self.recent_list_layout.count():
            item = self.recent_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        self.recent_card.setVisible(bool(records))
        for record in records:
            request = record.get("request") or {}
            content = str(request.get("text") or record.get("title") or "-")
            device = record.get("device_name") or record.get("device_did") or "-"
            status = STATUS_TEXT.get(record.get("status"), record.get("status", ""))
            created_at = str(record.get("created_at", "")).replace("T", " ")

            row = QFrame()
            row.setObjectName("RecentRow")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(10, 8, 10, 8)

            status_level = {
                "成功": "success",
                "失败": "danger",
                "结果未知": "warning",
                "发送中": "info",
            }.get(status, "info")
            status_label = QLabel(status)
            status_label.setFixedWidth(64)
            status_label.setStyleSheet(
                f"color: {status_color(status_level)}; font-weight: 700;"
            )

            content_label = QLabel(content)
            content_label.setWordWrap(False)
            metrics = content_label.fontMetrics()
            content_label.setText(metrics.elidedText(content, Qt.TextElideMode.ElideRight, 520))

            meta_label = QLabel(f"{device} · {created_at}")
            meta_label.setObjectName("MutedLabel")
            meta_label.setAlignment(Qt.AlignmentFlag.AlignRight)

            row_layout.addWidget(status_label)
            row_layout.addWidget(content_label, 1)
            row_layout.addWidget(meta_label)
            self.recent_list_layout.addWidget(row)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        if getattr(self, "_cards", None):
            self._relayout_cards()

    def _relayout_cards(self) -> None:
        self._clear_grid(delete_widgets=False)
        if not getattr(self, "_cards", None):
            return

        available_width = max(320, self.width() - 56)
        columns = max(1, min(4, available_width // 224))
        for index, card in enumerate(self._cards):
            row, column = divmod(index, columns)
            self.plugins_grid.addWidget(card, row, column)

        last_row = (len(self._cards) + columns - 1) // columns
        self.plugins_grid.setRowStretch(last_row, 1)

    def _clear_grid(self, delete_widgets: bool = True) -> None:
        while self.plugins_grid.count():
            item = self.plugins_grid.takeAt(0)
            widget = item.widget()
            if widget is not None and delete_widgets:
                widget.deleteLater()


class SettingsPage(QWidget):
    back_requested = Signal()
    theme_changed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.checkboxes: dict[str, QCheckBox] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        top = QHBoxLayout()
        self.back_button = QPushButton("← 返回")
        self.back_button.setMinimumHeight(34)
        title = QLabel("界面设置")
        title.setObjectName("PageTitle")
        top.addWidget(self.back_button)
        top.addWidget(title)
        top.addStretch(1)
        layout.addLayout(top)

        theme_card = QFrame()
        theme_card.setObjectName("ThemeCard")
        theme_layout = QHBoxLayout(theme_card)
        theme_layout.setContentsMargins(16, 14, 16, 14)
        theme_text = QVBoxLayout()
        theme_title = QLabel("外观皮肤")
        theme_title.setObjectName("CardTitle")
        theme_hint = QLabel("切换后立即生效，并保存在本机设置中。")
        theme_hint.setObjectName("MutedLabel")
        theme_text.addWidget(theme_title)
        theme_text.addWidget(theme_hint)
        theme_layout.addLayout(theme_text, 1)

        self.theme_combo = QComboBox()
        self.theme_combo.setMinimumHeight(36)
        self.theme_combo.setMinimumWidth(180)
        for theme in THEMES:
            self.theme_combo.addItem(f"{theme.name}｜{theme.description}", theme.id)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_selected)
        theme_layout.addWidget(self.theme_combo)
        layout.addWidget(theme_card)

        hint = QLabel("勾选的插件会显示在主页；取消后仍保留插件和历史数据，只是不在主页展示。")
        hint.setObjectName("MutedLabel")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(10)
        layout.addWidget(self.list_container)
        layout.addStretch(1)

        self.back_button.clicked.connect(self.back_requested.emit)

    def set_theme(self, theme_id: str) -> None:
        index = self.theme_combo.findData(theme_id or DEFAULT_THEME)
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentIndex(max(0, index))
        self.theme_combo.blockSignals(False)

    def _on_theme_selected(self, _index: int) -> None:
        theme_id = self.theme_combo.currentData()
        if theme_id:
            self.theme_changed.emit(theme_id)

    def set_plugins(self, host: PluginHost) -> None:
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.checkboxes.clear()

        for loaded in host.plugins.values():
            manifest = loaded.manifest
            row = QFrame()
            row.setObjectName("SettingsRow")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(14, 12, 14, 12)

            checkbox = QCheckBox()
            checkbox.blockSignals(True)
            checkbox.setChecked(
                host.settings.get_plugin_visibility(
                    manifest.id,
                    manifest.default_visible,
                )
                if loaded.available
                else False
            )
            checkbox.blockSignals(False)
            checkbox.setEnabled(loaded.available)
            checkbox.toggled.connect(
                lambda checked, plugin_id=manifest.id:
                    host.settings.set_plugin_visibility(plugin_id, checked)
            )

            text = QVBoxLayout()
            name = QLabel(manifest.name)
            name.setObjectName("CardTitle")
            detail = QLabel(
                f"{manifest.description}\n"
                f"ID：{manifest.id} · 版本：{manifest.version} · "
                f"来源：{'内置' if manifest.origin == 'bundled' else '第三方'}"
            )
            detail.setObjectName("MutedLabel")
            detail.setWordWrap(True)
            text.addWidget(name)
            text.addWidget(detail)

            row_layout.addWidget(checkbox)
            row_layout.addLayout(text, 1)

            if not loaded.available:
                error = QLabel(loaded.error or "插件不可用")
                error.setStyleSheet(f"color: {status_color('danger')};")
                error.setWordWrap(True)
                row_layout.addWidget(error, 1)

            self.list_layout.addWidget(row)
            self.checkboxes[manifest.id] = checkbox


class PluginFrame(QWidget):
    back_requested = Signal()

    def __init__(self, title: str, content: QWidget) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        top = QHBoxLayout()
        self.back_button = QPushButton("← 返回主页")
        self.back_button.setMinimumHeight(34)
        title_label = QLabel(title)
        title_label.setObjectName("PageTitle")
        top.addWidget(self.back_button)
        top.addWidget(title_label)
        top.addStretch(1)
        layout.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        self.back_button.clicked.connect(self.back_requested.emit)


class AppShell(QWidget):
    relogin_requested = Signal()
    sync_devices_requested = Signal()
    home_changed = Signal(str)
    avatar_change_requested = Signal()

    def __init__(self, host: PluginHost) -> None:
        super().__init__()
        self.host = host
        self.frames: dict[str, PluginFrame] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack)

        self.home_page = HomePage()
        self.settings_page = SettingsPage()
        self.stack.addWidget(self.home_page)
        self.stack.addWidget(self.settings_page)

        current_theme = str(host.settings.get("theme", DEFAULT_THEME))
        self.settings_page.set_theme(current_theme)

        self.home_page.open_plugin_requested.connect(self.open_plugin)
        self.home_page.open_settings_requested.connect(self.open_settings)
        self.home_page.relogin_requested.connect(self.relogin_requested.emit)
        self.home_page.sync_devices_requested.connect(self.sync_devices_requested.emit)
        self.home_page.home_changed.connect(self.home_changed.emit)
        self.home_page.avatar_change_requested.connect(self.avatar_change_requested.emit)
        self.settings_page.back_requested.connect(self.go_home)
        self.settings_page.theme_changed.connect(self.apply_theme)

        self.refresh_account()
        self.refresh_home()

    def apply_theme(self, theme_id: str) -> None:
        self.host.settings.set("theme", theme_id)
        apply_theme(QApplication.instance(), theme_id)

    def refresh_account(self) -> None:
        summary = self.host.gateway.auth_summary()
        user_id = (summary or {}).get("user_id", "米")
        self.home_page.set_avatar(
            str(self.host.settings.get("avatar_path", "") or ""),
            user_id[-1:] if user_id else "米",
        )
        self.home_page.set_account(summary)

    def refresh_home(self) -> None:
        self.home_page.set_account(self.host.gateway.auth_summary())
        self.home_page.set_plugins(self.host.home_plugins())
        self.home_page.set_recent_records(self.host.records.list_records(limit=4))

    def go_home(self) -> None:
        self.refresh_home()
        self.stack.setCurrentWidget(self.home_page)

    def open_settings(self) -> None:
        self.settings_page.set_plugins(self.host)
        self.stack.setCurrentWidget(self.settings_page)

    def open_plugin(self, plugin_id: str) -> None:
        if plugin_id not in self.frames:
            loaded = self.host.plugins.get(plugin_id)
            if loaded is None or not loaded.available:
                return
            content = self.host.create_page(plugin_id)
            frame = PluginFrame(loaded.manifest.name, content)
            frame.back_requested.connect(self.go_home)
            self.frames[plugin_id] = frame
            self.stack.addWidget(frame)

        self.stack.setCurrentWidget(self.frames[plugin_id])
