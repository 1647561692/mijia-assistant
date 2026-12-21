"""通用操作历史、筛选导出和手动重发插件。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mijia_assistant.core.plugin_api import MijiaPlugin
from mijia_assistant.core.record_export import STATUS_TEXT, export_records_csv
from mijia_assistant.core.themes import active_theme, status_color


STATUS_FILTERS = (
    ("全部", ""),
    ("成功", "success"),
    ("失败", "failed"),
    ("结果未知", "unknown"),
    ("发送中", "pending"),
)


class HistoryCellDelegate(QStyledItemDelegate):
    """按选中状态直接绘制表格文字，规避部分 Qt 主题忽略选中文字 QSS。"""

    def paint(self, painter, option, index) -> None:  # noqa: ANN001
        view_option = QStyleOptionViewItem(option)
        self.initStyleOption(view_option, index)
        text = view_option.text
        # QStyledItemDelegate.paint() 内部会再次 initStyleOption，
        # 因此不能依赖提前清空 text；这里只绘制样式背景，文本统一手绘一次。
        view_option.text = ""
        style = view_option.widget.style() if view_option.widget else QApplication.style()
        style.drawControl(
            QStyle.ControlElement.CE_ItemViewItem,
            view_option,
            painter,
            view_option.widget,
        )

        if not text:
            return

        theme = active_theme()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.save()
        painter.setPen(QColor(theme.selection_text if selected else theme.text))
        painter.setFont(view_option.font)
        alignment = int(view_option.displayAlignment) or int(
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        )
        text_rect = view_option.rect.adjusted(8, 0, -8, 0)
        elided_text = painter.fontMetrics().elidedText(
            text,
            Qt.TextElideMode.ElideRight,
            max(0, text_rect.width()),
        )
        painter.drawText(text_rect, alignment, elided_text)
        painter.restore()


class HistoryPage(QWidget):
    def __init__(self, on_replay: Any, on_export: Any) -> None:
        super().__init__()
        self.on_replay = on_replay
        self.on_export = on_export
        self._records: list[dict[str, Any]] = []
        self._status_filter = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(12)

        filter_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索播报内容、设备或错误信息")
        self.search_edit.setClearButtonEnabled(True)

        self.refresh_button = QPushButton("刷新")
        self.export_button = QPushButton("导出 CSV")
        self.replay_button = QPushButton("重发选中记录")

        filter_row.addWidget(self.search_edit, 1)
        filter_row.addWidget(self.refresh_button)
        filter_row.addWidget(self.export_button)
        filter_row.addWidget(self.replay_button)
        layout.addLayout(filter_row)

        status_row = QHBoxLayout()
        status_title = QLabel("状态")
        status_title.setObjectName("MutedLabel")
        status_row.addWidget(status_title)
        self.status_group = QButtonGroup(self)
        self.status_group.setExclusive(True)
        self.status_buttons: dict[str, QPushButton] = {}
        for label, value in STATUS_FILTERS:
            button = QPushButton(label)
            button.setObjectName("StatusFilterButton")
            button.setCheckable(True)
            button.setChecked(value == self._status_filter)
            button.clicked.connect(
                lambda _checked=False, status=value: self._set_status_filter(status)
            )
            self.status_group.addButton(button)
            self.status_buttons[value] = button
            status_row.addWidget(button)
        status_row.addStretch(1)
        layout.addLayout(status_row)

        hint = QLabel("超时记录不会自动重试；手动重发会产生一次新的音箱播报。双击记录也可重发。")
        hint.setObjectName("MutedLabel")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["时间", "设备", "内容", "状态", "耗时", "说明"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setItemDelegate(HistoryCellDelegate(self.table))
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(f"color: {status_color('info')};")
        layout.addWidget(self.status_label)

        self.refresh_button.clicked.connect(self.refresh)
        self.export_button.clicked.connect(self._export_csv)
        self.replay_button.clicked.connect(self._replay_selected)
        self.table.doubleClicked.connect(self._replay_selected)
        self.search_edit.textChanged.connect(self._schedule_refresh)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self.refresh)

    def filters(self) -> dict[str, str]:
        return {
            "keyword": self.search_edit.text().strip(),
            "status": self._status_filter,
        }

    def _set_status_filter(self, status: str) -> None:
        if status == self._status_filter:
            return
        self._status_filter = status
        self.refresh()

    def set_records(self, records: list[dict[str, Any]]) -> None:
        self._records = records
        self.table.setRowCount(len(records))

        for row, record in enumerate(records):
            request = record.get("request") or {}
            content = request.get("text") or record.get("title") or ""
            created_at = str(record.get("created_at", "")).replace("T", " ")
            values = [
                created_at,
                record.get("device_name") or record.get("device_did") or "-",
                str(content),
                STATUS_TEXT.get(record.get("status"), record.get("status", "")),
                f"{record['latency_ms']} ms" if record.get("latency_ms") is not None else "-",
                record.get("error_message") or "",
            ]
            for column, value in enumerate(values):
                text_value = str(value)
                item = QTableWidgetItem(text_value)
                if column in (0, 1, 3, 4):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if column in (2, 5) and text_value:
                    item.setToolTip(text_value)
                item.setData(Qt.ItemDataRole.UserRole, record.get("id"))
                self.table.setItem(row, column, item)

        self.replay_button.setEnabled(bool(records))
        if not records:
            self.status_label.setText("没有符合条件的操作记录。")
        else:
            self.status_label.setText(f"共 {len(records)} 条记录。")

    def selected_record(self) -> dict[str, Any] | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._records):
            return None
        return self._records[row]

    def refresh(self) -> None:
        if hasattr(self, "load_records"):
            self.set_records(self.load_records())  # type: ignore[attr-defined]

    def _schedule_refresh(self, _text: str) -> None:
        self._search_timer.start()

    def _export_csv(self) -> None:
        default_name = f"mijia-records-{datetime.now().strftime('%Y%m%d-%H%M%S')}.csv"
        path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "导出操作记录",
            default_name,
            "CSV 文件 (*.csv)",
        )
        if not path:
            return

        try:
            count = self.on_export(path, self.filters())
        except Exception as exc:  # noqa: BLE001 - 导出错误需要展示在页面
            self.status_label.setStyleSheet(f"color: {status_color('danger')};")
            self.status_label.setText(f"导出失败：{exc}")
            return

        self.status_label.setStyleSheet(f"color: {status_color('success')};")
        self.status_label.setText(f"已导出 {count} 条记录：{path}")

    def _replay_selected(self, *_args: Any) -> None:
        record = self.selected_record()
        if record is None:
            self.status_label.setStyleSheet(f"color: {status_color('warning')};")
            self.status_label.setText("请先选择一条记录。")
            return

        request = record.get("request") or {}
        content = str(request.get("text") or record.get("title") or "")
        device = record.get("device_name") or record.get("device_did") or "目标设备"
        answer = QMessageBox.question(
            self,
            "确认手动重发",
            f"将让「{device}」再次播报：\n\n{content}\n\n确定继续吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.status_label.setStyleSheet(f"color: {status_color('info')};")
            self.status_label.setText("已取消重发。")
            return

        try:
            handled = self.on_replay(record["id"])
        except Exception as exc:  # noqa: BLE001 - 插件不可用时展示在历史页
            self.status_label.setStyleSheet(f"color: {status_color('danger')};")
            self.status_label.setText(f"重发失败：{exc}")
            return

        if handled:
            self.status_label.setStyleSheet(f"color: {status_color('success')};")
            self.status_label.setText("已打开对应插件并提交重发；这会让音箱再次播报。")
        else:
            self.status_label.setStyleSheet(f"color: {status_color('warning')};")
            self.status_label.setText("该记录不支持重发，或对应插件未接管。")


class OperationHistoryPlugin(MijiaPlugin):
    def __init__(self, context: Any) -> None:
        super().__init__(context)
        self.page: HistoryPage | None = None

    def create_page(self) -> QWidget:
        self.page = HistoryPage(self.ctx.replay_record, self.export_records)
        self.page.load_records = self._load_records  # type: ignore[attr-defined]
        self.page.refresh()
        self.ctx.records.changed.connect(self._on_records_changed)
        return self.page

    def _load_records(self) -> list[dict[str, Any]]:
        assert self.page is not None
        filters = self.page.filters()
        records = self.ctx.records.list_records(
            limit=1000,
            keyword=filters["keyword"] or None,
            status=filters["status"] or None,
        )
        return self._decorate_device_names(records)

    def export_records(self, path: str, filters: dict[str, str]) -> int:
        records = self.ctx.records.list_records(
            limit=100000,
            keyword=filters.get("keyword") or None,
            status=filters.get("status") or None,
        )
        self._decorate_device_names(records)
        export_records_csv(records, path)
        return len(records)

    def _decorate_device_names(
        self, records: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        for record in records:
            did = record.get("device_did")
            if not did:
                continue
            record["device_name"] = self.ctx.gateway.resolve_device_name(
                did,
                record.get("device_name") or did,
            )
        return records

    def _on_records_changed(self) -> None:
        if self.page is not None:
            self.page.refresh()
