"""小爱音箱 TTS 播报插件。"""

from __future__ import annotations

import time
from dataclasses import replace
from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from mijia_assistant.core.async_jobs import TaskThread
from mijia_assistant.core.plugin_api import MijiaPlugin
from mijia_assistant.core.records import (
    STATUS_FAILED,
    STATUS_SUCCESS,
    STATUS_UNKNOWN,
)
from mijia_assistant.core.themes import status_color
from mijia_assistant.xiaomi import (
    DeliveryUncertainError,
    NotLoggedInError,
    Speaker,
)

PLUGIN_ID = "xiaoai_speaker"


class SpeakerRow(QWidget):
    """音箱列表中的一整行；复选框只负责状态和键盘操作，鼠标点击由整行处理。"""

    toggled = Signal(str, bool)

    def __init__(self, did: str, text: str, checked: bool) -> None:
        super().__init__()
        self.did = did
        self.setObjectName("SpeakerRow")
        self.setProperty("checked", checked)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        self.checkbox = QCheckBox(text)
        self.checkbox.setChecked(checked)
        self.checkbox.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        # 鼠标事件统一交给父行处理，避免点复选框时父子各切换一次。
        self.checkbox.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.checkbox)
        layout.addStretch(1)

        self.checkbox.toggled.connect(self._on_checkbox_toggled)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.set_checked(not self.checkbox.isChecked())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def is_checked(self) -> bool:
        return self.checkbox.isChecked()

    def set_checked(self, checked: bool) -> None:
        self.checkbox.setChecked(checked)

    def set_text(self, text: str) -> None:
        self.checkbox.setText(text)

    def _on_checkbox_toggled(self, checked: bool) -> None:
        self.setProperty("checked", checked)
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()
        self.toggled.emit(self.did, checked)


class SpeakerCheckList(QScrollArea):
    """不使用 QListView 的当前项自动滚动，避免点击后列表位置跳动。"""

    selection_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("SpeakerScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMaximumHeight(168)

        self._content = QWidget()
        self._content.setObjectName("SpeakerListContent")
        self._layout = QVBoxLayout(self._content)
        self._layout.setContentsMargins(5, 5, 5, 5)
        self._layout.setSpacing(2)
        self._layout.addStretch(1)
        self.setWidget(self._content)

        self._rows: dict[str, SpeakerRow] = {}

    def set_speakers(self, speakers: list[Speaker], selected_did: str | None) -> None:
        self.clear_rows()

        if not speakers:
            empty_label = QLabel("未发现小爱音箱")
            empty_label.setObjectName("MutedLabel")
            self._layout.insertWidget(0, empty_label)
        else:
            for speaker in speakers:
                row = SpeakerRow(
                    speaker.did,
                    speaker.full_name,
                    speaker.did == selected_did,
                )
                row.toggled.connect(lambda *_: self.selection_changed.emit())
                self._layout.insertWidget(self._layout.count() - 1, row)
                self._rows[speaker.did] = row

        QTimer.singleShot(0, self._adjust_height)

    def clear_rows(self) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._rows.clear()
        self._layout.addStretch(1)
        self._adjust_height()

    def selected_dids(self) -> list[str]:
        return [did for did, row in self._rows.items() if row.is_checked()]

    def set_checked(self, did: str, checked: bool) -> None:
        row = self._rows.get(did)
        if row is not None:
            row.set_checked(checked)

    def set_exclusive(self, selected_did: str) -> None:
        for did, row in self._rows.items():
            row.blockSignals(True)
            row.set_checked(did == selected_did)
            row.blockSignals(False)
        self.selection_changed.emit()

    def update_name(self, did: str, text: str) -> None:
        row = self._rows.get(did)
        if row is not None:
            row.set_text(text)

    def display_name(self, did: str) -> str:
        row = self._rows.get(did)
        return row.checkbox.text() if row is not None else ""

    def row_for_did(self, did: str) -> SpeakerRow | None:
        return self._rows.get(did)

    def _adjust_height(self) -> None:
        content_height = self._layout.sizeHint().height()
        border = 2
        self.setFixedHeight(min(max(content_height + border, 42), 168))


class XiaoaiPage(QWidget):
    refresh_requested = Signal()
    alias_edit_requested = Signal()
    send_requested = Signal(list, str, object)

    def __init__(self) -> None:
        super().__init__()
        self._speakers: list[Speaker] = []
        self._display_names: dict[str, str] = {}
        self._volumes: dict[str, int | None] = {}
        self._volume_dirty = False
        self._busy = False
        self._pending_did: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(12)

        device_row = QHBoxLayout()
        device_title = QLabel("目标音箱（可多选）")
        device_title.setObjectName("SectionTitle")
        self.selected_summary_label = QLabel("未选择")
        self.selected_summary_label.setObjectName("MutedLabel")
        self.alias_button = QPushButton("别名")
        self.refresh_button = QPushButton("刷新设备")
        device_row.addWidget(device_title)
        device_row.addWidget(self.selected_summary_label, 1)
        device_row.addWidget(self.alias_button)
        device_row.addWidget(self.refresh_button)
        layout.addLayout(device_row)

        self.speaker_list = SpeakerCheckList()
        self.speaker_list.setToolTip("点击音箱整行即可勾选或取消")
        layout.addWidget(self.speaker_list)

        volume_row = QHBoxLayout()
        self.volume_title = QLabel("音量")
        self.volume_value_label = QLabel("未选择音箱")
        self.volume_value_label.setMinimumWidth(150)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(50)
        self.volume_slider.setEnabled(False)
        self.sync_volume_check = QCheckBox("发送前同步音量")
        self.sync_volume_check.setToolTip(
            "默认关闭：音量滑块只作为本次发送参数，不会调用音箱音量设置。\n"
            "开启后，每次播报前会先把所选音箱设置为滑块音量。"
        )
        volume_row.addWidget(self.volume_title)
        volume_row.addWidget(self.volume_value_label)
        volume_row.addWidget(self.volume_slider, 1)
        volume_row.addWidget(self.sync_volume_check)
        layout.addLayout(volume_row)

        self.volume_hint_label = QLabel(
            "默认不修改音箱音量；勾选“发送前同步音量”后才会实际调节。"
        )
        self.volume_hint_label.setObjectName("MutedLabel")
        self.volume_hint_label.setWordWrap(True)
        layout.addWidget(self.volume_hint_label)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText("输入要让音箱朗读的文字，例如：饭做好了，快来吃饭。")
        self.text_edit.setMinimumHeight(170)
        layout.addWidget(self.text_edit)

        action_row = QHBoxLayout()
        self.hint_label = QLabel("点击音箱整行即可多选；Ctrl/⌘ + Enter 发送")
        self.hint_label.setObjectName("MutedLabel")
        self.send_button = QPushButton("发送播报")
        self.send_button.setObjectName("PrimaryButton")
        self.send_button.setMinimumHeight(38)
        self.send_button.setDefault(True)
        action_row.addWidget(self.hint_label)
        action_row.addStretch(1)
        action_row.addWidget(self.send_button)
        layout.addLayout(action_row)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addStretch(1)

        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        self.alias_button.clicked.connect(self.alias_edit_requested.emit)
        self.send_button.clicked.connect(self._emit_send)
        self.text_edit.textChanged.connect(self._update_send_state)
        self.volume_slider.valueChanged.connect(self._on_volume_changed)
        self.sync_volume_check.toggled.connect(self._update_volume_hint)
        self.speaker_list.selection_changed.connect(self._on_selection_changed)

        shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        shortcut.activated.connect(self._emit_send)
        shortcut_mac = QShortcut(QKeySequence("Meta+Return"), self)
        shortcut_mac.activated.connect(self._emit_send)

        self._update_send_state()
        self._update_volume_hint()

    def set_pending_did(self, did: str | None) -> None:
        self._pending_did = did
        if did:
            self.speaker_list.set_exclusive(did)

    def set_text(self, text: str) -> None:
        self.text_edit.setPlainText(text)
        self.text_edit.setFocus()

    def set_speakers(self, speakers: list[Speaker]) -> None:
        self._speakers = speakers
        self._display_names = {speaker.did: speaker.full_name for speaker in speakers}
        self._volume_dirty = False

        selected_did = self._pending_did
        if selected_did is None and speakers:
            selected_did = speakers[0].did

        self.speaker_list.set_speakers(speakers, selected_did)
        self._update_selection_summary()
        self._sync_volume_ui()
        self._update_send_state()

    def selected_dids(self) -> list[str]:
        return self.speaker_list.selected_dids()

    def current_did(self) -> str | None:
        dids = self.selected_dids()
        return dids[0] if dids else None

    def current_speaker(self) -> Speaker | None:
        did = self.current_did()
        if not did:
            return None
        return next((speaker for speaker in self._speakers if speaker.did == did), None)

    def update_speaker_alias(self, did: str, alias: str, display_name: str) -> None:
        for index, speaker in enumerate(self._speakers):
            if speaker.did != did:
                continue
            self._speakers[index] = replace(speaker, alias=alias)
            self._display_names[did] = display_name
            self.speaker_list.update_name(did, display_name)
            self._update_selection_summary()
            break

    def set_volumes(self, volumes: dict[str, int | None]) -> None:
        self._volumes.update(volumes)
        self._sync_volume_ui()

    def set_volume_unavailable(self) -> None:
        if self.selected_dids():
            self.volume_value_label.setText("音量读取失败")

    def set_busy(self, busy: bool, status: str = "") -> None:
        self._busy = busy
        self.refresh_button.setEnabled(not busy)
        self.alias_button.setEnabled(not busy and len(self.selected_dids()) == 1)
        self.speaker_list.setEnabled(not busy)
        self.volume_slider.setEnabled(not busy and bool(self.selected_dids()))
        self.sync_volume_check.setEnabled(not busy)
        self.send_button.setEnabled(not busy)
        if status:
            self.set_status(status, "info")
        self._update_send_state()

    def set_status(self, message: str, level: str = "info") -> None:
        self.status_label.setStyleSheet(f"color: {status_color(level)};")
        self.status_label.setText(message)

    def _emit_send(self) -> None:
        if self._busy:
            return
        dids = self.selected_dids()
        text = self.text_edit.toPlainText().strip()
        if not dids or not text:
            self.set_status("请至少选择一台音箱并输入播报内容。", "warning")
            return

        self.send_requested.emit(
            dids,
            text,
            {
                "volume": self.volume_slider.value(),
                "apply_volume": self.sync_volume_check.isChecked(),
            },
        )

    def _on_selection_changed(self) -> None:
        self._volume_dirty = False
        self._update_selection_summary()
        self._sync_volume_ui()
        self._update_send_state()

    def _on_volume_changed(self, value: int) -> None:
        self._volume_dirty = True
        self.volume_value_label.setText(f"目标音量 {value}%")
        self._update_volume_hint()

    def _update_selection_summary(self) -> None:
        count = len(self.selected_dids())
        if count == 0:
            self.selected_summary_label.setText("未选择")
        elif count == 1:
            did = self.current_did()
            self.selected_summary_label.setText(
                self._display_names.get(did or "", "已选 1 台")
            )
        else:
            self.selected_summary_label.setText(f"已选 {count} 台音箱")

    def _sync_volume_ui(self) -> None:
        dids = self.selected_dids()
        self.volume_slider.setEnabled(bool(dids) and not self._busy)
        if not dids:
            self.volume_value_label.setText("未选择音箱")
            self._update_volume_hint()
            return

        values = [self._volumes.get(did) for did in dids]
        readable = [value for value in values if value is not None]

        if self._volume_dirty:
            self.volume_value_label.setText(f"目标音量 {self.volume_slider.value()}%")
        elif len(dids) == 1 and readable:
            volume = readable[0]
            self.volume_slider.blockSignals(True)
            self.volume_slider.setValue(volume)
            self.volume_slider.blockSignals(False)
            self.volume_value_label.setText(f"当前音量 {volume}%")
        elif readable and len(set(readable)) == 1:
            volume = readable[0]
            self.volume_slider.blockSignals(True)
            self.volume_slider.setValue(volume)
            self.volume_slider.blockSignals(False)
            self.volume_value_label.setText(f"当前音量 {volume}%（{len(dids)} 台相同）")
        else:
            if readable:
                self.volume_slider.blockSignals(True)
                self.volume_slider.setValue(readable[0])
                self.volume_slider.blockSignals(False)
            if len(readable) != len(dids):
                self.volume_value_label.setText("部分音箱音量未知")
            else:
                self.volume_value_label.setText("多台音量不一致，拖动统一设置")

        self._update_volume_hint()

    def _update_volume_hint(self) -> None:
        volume = self.volume_slider.value()
        if self.sync_volume_check.isChecked():
            self.volume_hint_label.setText(
                f"已开启：发送前会先把所选音箱设置为 {volume}%，然后再播报。"
            )
        else:
            self.volume_hint_label.setText(
                "默认不修改音箱音量；勾选“发送前同步音量”后才会实际调节。"
            )

    def _update_send_state(self) -> None:
        has_device = bool(self.selected_dids())
        has_text = bool(self.text_edit.toPlainText().strip())
        self.send_button.setEnabled(not self._busy and has_device and has_text)
        self.alias_button.setEnabled(not self._busy and len(self.selected_dids()) == 1)
        self.volume_slider.setEnabled(not self._busy and has_device)


class XiaoaiSpeakerPlugin(MijiaPlugin):
    def __init__(self, context: Any) -> None:
        super().__init__(context)
        self.page: XiaoaiPage | None = None
        self._device_thread: TaskThread | None = None
        self._volume_thread: TaskThread | None = None
        self._send_thread: TaskThread | None = None

    def create_page(self) -> QWidget:
        self.page = XiaoaiPage()
        self.page.refresh_requested.connect(self.refresh_speakers)
        self.page.alias_edit_requested.connect(self.edit_current_alias)
        self.page.send_requested.connect(self._on_send_requested)
        self.refresh_speakers()
        return self.page

    def replay(self, record: dict[str, Any]) -> bool:
        request = record.get("request") or {}
        did = request.get("speaker_did")
        text = request.get("text")
        if not isinstance(did, str) or not isinstance(text, str) or not text:
            return False

        if self.page is not None:
            self.page.set_pending_did(did)
            self.page.set_text(text)
        self.send_text(did, text, parent_id=record.get("id"))
        return True

    def edit_current_alias(self) -> None:
        if self.page is None or self._busy():
            return

        speaker = self.page.current_speaker()
        if speaker is None:
            self.page.set_status("请先选择一台需要设置别名的音箱。", "warning")
            return

        alias, accepted = QInputDialog.getText(
            self.page,
            "设置设备别名",
            "输入本机显示别名；留空可恢复米家名称：",
            text=speaker.alias,
        )
        if not accepted:
            return

        try:
            display_name = self.ctx.gateway.set_device_alias(speaker.did, alias)
        except Exception as exc:  # noqa: BLE001 - 本地保存失败需要展示在页面
            self.page.set_status(f"别名保存失败：{exc}", "error")
            return

        normalized_alias = alias.strip()
        self.ctx.records.update_device_name_by_did(speaker.did, display_name)
        self.page.update_speaker_alias(speaker.did, normalized_alias, display_name)
        self.page.set_status(f"已保存显示名称：{display_name}", "success")

    def _busy(self) -> bool:
        return (
            (self._device_thread is not None and self._device_thread.isRunning())
            or (self._volume_thread is not None and self._volume_thread.isRunning())
            or (self._send_thread is not None and self._send_thread.isRunning())
        )

    def refresh_speakers(self) -> None:
        if self._device_thread is not None and self._device_thread.isRunning():
            return
        if self.page is not None:
            self.page.set_busy(True, "正在获取音箱列表…")

        thread = TaskThread(self.ctx.gateway.list_speakers)
        self._device_thread = thread
        thread.succeeded.connect(self._on_speakers_loaded)
        thread.failed.connect(self._on_speakers_failed)
        thread.finished.connect(self._clear_device_thread)
        thread.start()

    def refresh_volumes(self, speakers: list[Speaker]) -> None:
        if self._volume_thread is not None and self._volume_thread.isRunning():
            return
        dids = [speaker.did for speaker in speakers]
        if not dids:
            return

        thread = TaskThread(lambda: self.ctx.gateway.get_volumes(dids))
        self._volume_thread = thread
        thread.succeeded.connect(self._on_volumes_loaded)
        thread.failed.connect(self._on_volumes_failed)
        thread.finished.connect(self._clear_volume_thread)
        thread.start()

    def _on_send_requested(self, dids: list[str], text: str, options: dict) -> None:
        self.send_text(dids, text, options=options)

    def send_text(
        self,
        dids: str | list[str],
        text: str,
        parent_id: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> bool:
        if self._send_thread is not None and self._send_thread.isRunning():
            if self.page is not None:
                self.page.set_status("当前播报尚未结束，请稍候。", "warning")
            return False

        if isinstance(dids, str):
            did_list = [dids]
        else:
            did_list = list(dids or [])
        did_list = list(dict.fromkeys(did for did in did_list if did))
        content = text.strip()
        if not did_list or not content:
            return False

        options = options or {}
        apply_volume = bool(options.get("apply_volume", False))
        requested_volume = options.get("volume")
        jobs: list[tuple[str, int, float]] = []

        for did in did_list:
            speaker_name = self._speaker_name(did)
            record_id = self.ctx.records.create_pending(
                plugin_id=PLUGIN_ID,
                category="text_to_speech",
                title=content[:80],
                request={
                    "speaker_did": did,
                    "speaker_name": speaker_name,
                    "text": content,
                    "requested_volume": requested_volume,
                    "apply_volume": apply_volume,
                },
                device_did=did,
                device_name=speaker_name,
                parent_id=parent_id,
            )
            jobs.append((did, record_id, time.perf_counter()))

        if self.page is not None:
            action = "同步音量并发送播报" if apply_volume else "发送播报请求"
            self.page.set_busy(True, f"正在{action}…")

        def classify(exc: Exception) -> tuple[str, str]:
            if isinstance(exc, DeliveryUncertainError):
                return (
                    STATUS_UNKNOWN,
                    f"网络超时或连接中断，无法确认是否已经播报：{exc}",
                )
            if isinstance(exc, NotLoggedInError):
                return STATUS_FAILED, f"登录已失效，请重新扫码：{exc}"
            return STATUS_FAILED, str(exc)

        def task() -> list[tuple[int, str, str, int, str]]:
            outcomes = []
            for index, (did, record_id, started) in enumerate(jobs):
                try:
                    if apply_volume and requested_volume is not None:
                        self.ctx.gateway.set_volume(did, int(requested_volume))
                    self.ctx.gateway.speak(did, content)
                    status = STATUS_SUCCESS
                    message = ""
                except Exception as exc:  # noqa: BLE001 - 每台设备独立记录结果
                    status, message = classify(exc)
                    latency_ms = int((time.perf_counter() - started) * 1000)
                    outcomes.append((record_id, status, message, latency_ms, did))
                    if isinstance(exc, NotLoggedInError):
                        for remaining_did, remaining_id, _started in jobs[index + 1 :]:
                            outcomes.append(
                                (
                                    remaining_id,
                                    STATUS_FAILED,
                                    "登录已失效，未继续发送到该音箱。",
                                    0,
                                    remaining_did,
                                )
                            )
                        break
                    continue

                latency_ms = int((time.perf_counter() - started) * 1000)
                outcomes.append((record_id, status, message, latency_ms, did))
            return outcomes

        thread = TaskThread(task)
        self._send_thread = thread
        thread.succeeded.connect(self._on_batch_finished)
        thread.failed.connect(lambda exc: self._on_batch_failed(jobs, exc))
        thread.finished.connect(self._clear_send_thread)
        thread.start()
        return True

    def _speaker_name(self, did: str) -> str:
        if self.page is not None:
            for speaker in self.page._speakers:  # noqa: SLF001 - 同插件页面状态
                if speaker.did == did:
                    return speaker.full_name
        return self.ctx.gateway.resolve_device_name(did, did)

    def _on_speakers_loaded(self, speakers: list[Speaker]) -> None:
        if self.page is None:
            return
        self.page.set_busy(False)
        self.page.set_speakers(speakers)
        if speakers:
            self.page.set_status(f"已找到 {len(speakers)} 台小爱音箱。", "success")
            self.refresh_volumes(speakers)
        else:
            self.page.set_status(
                "未发现型号包含 xiaomi.wifispeaker 的设备；可先在米家 App 确认音箱在线。",
                "warning",
            )

    def _on_speakers_failed(self, exc: BaseException) -> None:
        if self.page is None:
            return
        self.page.set_busy(False)
        self.page.set_status(str(exc), "error")
        if isinstance(exc, NotLoggedInError):
            self.ctx.navigator.request_relogin()

    def _on_volumes_loaded(self, volumes: dict[str, int | None]) -> None:
        if self.page is not None:
            self.page.set_volumes(volumes)

    def _on_volumes_failed(self, exc: BaseException) -> None:
        if self.page is not None:
            self.page.set_volume_unavailable()
        if isinstance(exc, NotLoggedInError):
            self.ctx.navigator.request_relogin()

    def _on_batch_finished(
        self, outcomes: list[tuple[int, str, str, int, str]]
    ) -> None:
        if self.page is not None:
            self.page.set_busy(False)

        success = sum(1 for _, status, _, _, _ in outcomes if status == STATUS_SUCCESS)
        uncertain = sum(1 for _, status, _, _, _ in outcomes if status == STATUS_UNKNOWN)
        failed = len(outcomes) - success - uncertain

        for record_id, status, message, latency_ms, _did in outcomes:
            self.ctx.records.mark_result(
                record_id,
                status,
                error_message=message or None,
                latency_ms=latency_ms,
            )

        if self.page is None:
            return

        if len(outcomes) == 1:
            _record_id, status, message, _latency, _did = outcomes[0]
            if status == STATUS_SUCCESS:
                self.page.set_status("发送成功，音箱应已开始播报。", "success")
            elif status == STATUS_UNKNOWN:
                self.page.set_status(message, "warning")
            else:
                self.page.set_status(message, "error")
        elif failed == 0 and uncertain == 0:
            self.page.set_status(f"已向 {success} 台音箱发送播报。", "success")
        else:
            self.page.set_status(
                f"发送完成：成功 {success} 台，结果未知 {uncertain} 台，失败 {failed} 台。",
                "warning" if failed == 0 else "error",
            )

        if any(status == STATUS_FAILED and "登录已失效" in message for _, status, message, _, _ in outcomes):
            self.ctx.navigator.request_relogin()

    def _on_batch_failed(
        self, jobs: list[tuple[str, int, float]], exc: BaseException
    ) -> None:
        if self.page is not None:
            self.page.set_busy(False)
            self.page.set_status(f"批量发送异常：{exc}", "error")
        for _did, record_id, started in jobs:
            self.ctx.records.mark_result(
                record_id,
                STATUS_FAILED,
                error_message=str(exc),
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
        if isinstance(exc, NotLoggedInError):
            self.ctx.navigator.request_relogin()

    def _clear_device_thread(self) -> None:
        self._device_thread = None

    def _clear_volume_thread(self) -> None:
        self._volume_thread = None

    def _clear_send_thread(self) -> None:
        self._send_thread = None
