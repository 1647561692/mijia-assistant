from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from mijia_assistant.core.plugin_api import NavigatorBus
from mijia_assistant.core.plugin_host import PluginHost
from mijia_assistant.core.records import (
    STATUS_FAILED,
    STATUS_SUCCESS,
    STATUS_UNKNOWN,
    OperationService,
)
from mijia_assistant.core.settings_store import SettingsStore
from mijia_assistant.core.themes import THEMES
from mijia_assistant.ui.shell import AppShell
from mijia_assistant.xiaomi import (
    DeliveryUncertainError,
    Home,
    NotLoggedInError,
    Speaker,
)
from plugins.operation_history.plugin import HistoryCellDelegate, HistoryPage
from plugins.xiaoai_speaker.plugin import XiaoaiPage


class FakeGateway:
    def __init__(self, speak_error: Exception | None = None) -> None:
        self.speak_error = speak_error
        self.spoken: list[tuple[str, str]] = []
        self.volume_calls: list[tuple[str, int]] = []
        self.volumes: dict[str, int] = {"did-1": 20, "did-2": 45}
        self.aliases: dict[str, str] = {}

    def auth_summary(self) -> dict[str, str]:
        return {"user_id": "123456789", "save_time": "now", "expire_time": "later"}

    def list_homes(self) -> list:
        return []

    def list_speakers(self, home_id: str | None = None) -> list:
        self.selected_home_id = home_id or ""
        return []

    def resolve_device_name(self, did: str | None, fallback: str | None = None) -> str:
        return fallback or did or "未知设备"

    def set_device_alias(self, did: str, alias: str) -> str:
        self.aliases[did] = alias
        return f"{alias}（主卧）" if alias else did

    def get_volumes(self, dids: list[str]) -> dict[str, int | None]:
        return {did: self.volumes.get(did) for did in dids}

    def set_volume(self, did: str, volume: int) -> None:
        self.volume_calls.append((did, volume))
        self.volumes[did] = volume

    def set_volumes(self, values: dict[str, int]) -> None:
        for did, volume in values.items():
            self.set_volume(did, volume)

    def speak(self, did: str, text: str) -> None:
        self.spoken.append((did, text))
        if self.speak_error is not None:
            raise self.speak_error


class PluginSystemTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.records = OperationService(root / "test.db")
        self.settings = SettingsStore(root / "settings.json")
        self.navigator = NavigatorBus()
        self.gateway = FakeGateway()
        self.host = PluginHost(
            gateway=self.gateway,
            records=self.records,
            settings=self.settings,
            navigator=self.navigator,
        )
        self.host.discover_and_load()

    def tearDown(self) -> None:
        self.records.close()
        self.temp_dir.cleanup()

    def test_bundled_plugins_are_discovered(self) -> None:
        self.assertIn("xiaoai_speaker", self.host.plugins)
        self.assertIn("operation_history", self.host.plugins)
        self.assertTrue(self.host.plugins["xiaoai_speaker"].available)
        self.assertTrue(self.host.plugins["operation_history"].available)

    def test_shell_creates_plugin_pages(self) -> None:
        shell = AppShell(self.host)
        self.addCleanup(shell.deleteLater)

        shell.open_plugin("xiaoai_speaker")
        shell.open_plugin("operation_history")
        self.assertEqual(len(shell.frames), 2)

    def test_manual_device_sync_button_emits_and_locks_while_busy(self) -> None:
        shell = AppShell(self.host)
        self.addCleanup(shell.deleteLater)
        clicks: list[None] = []
        shell.sync_devices_requested.connect(lambda: clicks.append(None))

        shell.home_page.sync_button.click()
        shell.home_page.set_sync_busy(True)
        shell.home_page.sync_button.click()

        self.assertEqual(len(clicks), 1)
        self.assertFalse(shell.home_page.sync_button.isEnabled())
        self.assertEqual(shell.home_page.sync_button.text(), "同步中…")

        shell.home_page.set_sync_busy(False)
        self.assertTrue(shell.home_page.sync_button.isEnabled())

    def test_home_selector_restores_selection_and_emits_change(self) -> None:
        shell = AppShell(self.host)
        self.addCleanup(shell.deleteLater)
        homes = [
            Home(id="home-1", name="第一个家", owner_id="u1"),
            Home(id="home-2", name="第二个家", owner_id="u2"),
        ]
        changed: list[str] = []
        shell.home_changed.connect(changed.append)

        shell.home_page.set_homes(homes, "home-2", "第二个家")

        self.assertEqual(shell.home_page.selected_home_id(), "home-2")
        shell.home_page.home_combo.setCurrentIndex(1)
        self.assertEqual(changed, ["home-1"])

    def test_avatar_button_renders_selected_image(self) -> None:
        shell = AppShell(self.host)
        self.addCleanup(shell.deleteLater)
        avatar_path = Path(self.temp_dir.name) / "avatar.png"
        from PySide6.QtGui import QColor, QPainter, QPixmap

        pixmap = QPixmap(64, 64)
        pixmap.fill(QColor("#3366FF"))
        painter = QPainter(pixmap)
        painter.fillRect(0, 0, 64, 64, QColor("#FF6633"))
        painter.end()
        pixmap.save(str(avatar_path))

        shell.home_page.set_avatar(str(avatar_path), "9")

        self.assertFalse(shell.home_page.avatar_button.icon().isNull())

    def test_security_note_is_moved_to_tooltip(self) -> None:
        shell = AppShell(self.host)
        self.addCleanup(shell.deleteLater)

        self.assertNotIn("令牌", shell.home_page.account_detail.text())
        self.assertIn("令牌", shell.home_page.account_detail.toolTip())

    def test_sync_success_message_is_transient_and_can_clear(self) -> None:
        shell = AppShell(self.host)
        self.addCleanup(shell.deleteLater)
        label = shell.home_page.sync_status_label

        shell.home_page.set_sync_message("已同步 2 台音箱", "success")
        self.assertFalse(label.isHidden())
        self.assertTrue(shell.home_page.sync_message_timer.isActive())
        self.assertEqual(shell.home_page.sync_message_timer.interval(), 4000)

        shell.home_page.clear_sync_message()
        self.assertTrue(label.isHidden())
        self.assertFalse(shell.home_page.sync_message_timer.isActive())

    def test_sync_failure_message_remains_until_next_sync(self) -> None:
        shell = AppShell(self.host)
        self.addCleanup(shell.deleteLater)

        shell.home_page.set_sync_message("同步失败", "danger", duration_ms=0)

        self.assertFalse(shell.home_page.sync_status_label.isHidden())
        self.assertFalse(shell.home_page.sync_message_timer.isActive())

        shell.home_page.set_sync_busy(True)
        self.assertTrue(shell.home_page.sync_status_label.isHidden())

    def test_theme_selection_is_applied_and_saved(self) -> None:
        shell = AppShell(self.host)
        self.addCleanup(shell.deleteLater)

        shell.settings_page.theme_combo.setCurrentIndex(1)

        self.assertEqual(self.settings.get("theme"), THEMES[1].id)

    def test_home_visibility_setting(self) -> None:
        self.assertEqual(len(self.host.home_plugins()), 2)
        self.settings.set_plugin_visibility("operation_history", False)
        home_ids = {item.manifest.id for item in self.host.home_plugins()}
        self.assertEqual(home_ids, {"xiaoai_speaker"})

    def test_successful_send_is_recorded(self) -> None:
        plugin = self.host.plugins["xiaoai_speaker"].instance
        assert plugin is not None

        accepted = plugin.send_text("did-1", "测试播报")
        self.assertTrue(accepted)
        self._wait_for_send(plugin)

        records = self.records.list_records()
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["status"], STATUS_SUCCESS)
        self.assertEqual(record["device_did"], "did-1")
        self.assertEqual(record["request"]["text"], "测试播报")
        self.assertEqual(self.gateway.spoken, [("did-1", "测试播报")])
        self.assertEqual(self.gateway.volume_calls, [])
        self.assertFalse(records[0]["request"]["apply_volume"])

    def test_send_to_multiple_speakers_creates_separate_records(self) -> None:
        plugin = self.host.plugins["xiaoai_speaker"].instance
        assert plugin is not None

        accepted = plugin.send_text(["did-1", "did-2"], "全屋播报")
        self.assertTrue(accepted)
        self._wait_for_send(plugin)

        records = self.records.list_records()
        self.assertEqual(len(records), 2)
        self.assertEqual({record["device_did"] for record in records}, {"did-1", "did-2"})
        self.assertEqual(
            self.gateway.spoken,
            [("did-1", "全屋播报"), ("did-2", "全屋播报")],
        )

    def test_volume_is_not_applied_until_option_enabled(self) -> None:
        plugin = self.host.plugins["xiaoai_speaker"].instance
        assert plugin is not None

        plugin.send_text(
            "did-1",
            "大声播报",
            options={"volume": 80, "apply_volume": False},
        )
        self._wait_for_send(plugin)
        self.assertEqual(self.gateway.volume_calls, [])

        plugin.send_text(
            "did-1",
            "先调音量再播报",
            options={"volume": 66, "apply_volume": True},
        )
        self._wait_for_send(plugin)

        self.assertEqual(self.gateway.volume_calls, [("did-1", 66)])
        records = self.records.list_records()
        self.assertTrue(records[0]["request"]["apply_volume"])
        self.assertEqual(records[0]["request"]["requested_volume"], 66)

    def test_login_failure_stops_remaining_batch_devices(self) -> None:
        self.gateway.speak_error = NotLoggedInError("expired")
        plugin = self.host.plugins["xiaoai_speaker"].instance
        assert plugin is not None

        plugin.send_text(["did-1", "did-2"], "需要登录")
        self._wait_for_send(plugin)

        records = self.records.list_records()
        self.assertEqual(len(records), 2)
        self.assertTrue(all(record["status"] == STATUS_FAILED for record in records))
        self.assertEqual(self.gateway.spoken, [("did-1", "需要登录")])

    def test_multi_select_page_shows_shared_volume_state(self) -> None:
        page = XiaoaiPage()
        self.addCleanup(page.deleteLater)
        page.set_speakers(
            [
                Speaker(did="did-1", name="音箱一", model="m1", online=True),
                Speaker(did="did-2", name="音箱二", model="m2", online=True),
            ]
        )
        page.set_volumes({"did-1": 20, "did-2": 20})

        self.assertEqual(page.selected_dids(), ["did-1"])
        self.assertEqual(page.volume_slider.value(), 20)

        page.speaker_list.set_checked("did-2", True)
        self.assertEqual(page.selected_dids(), ["did-1", "did-2"])
        self.assertIn("2 台相同", page.volume_value_label.text())

    def test_click_speaker_row_toggles_without_double_toggling_checkbox(self) -> None:
        page = XiaoaiPage()
        self.addCleanup(page.deleteLater)
        page.resize(900, 500)
        page.set_speakers(
            [
                Speaker(did="did-1", name="音箱一", model="m1", online=True),
                Speaker(did="did-2", name="音箱二", model="m2", online=True),
            ]
        )
        page.show()
        QTest.qWait(10)

        speaker_list = page.speaker_list
        self.assertEqual(speaker_list.display_name("did-1"), "音箱一")
        self.assertEqual(speaker_list.display_name("did-2"), "音箱二")
        second_row = speaker_list.row_for_did("did-2")
        assert second_row is not None
        QTest.mouseClick(
            second_row,
            Qt.MouseButton.LeftButton,
            pos=QPoint(80, second_row.height() // 2),
        )
        self.assertEqual(page.selected_dids(), ["did-1", "did-2"])
        self.assertEqual(speaker_list.verticalScrollBar().value(), 0)

        first_row = speaker_list.row_for_did("did-1")
        assert first_row is not None
        QTest.mouseClick(
            first_row,
            Qt.MouseButton.LeftButton,
            pos=QPoint(18, first_row.height() // 2),
        )
        self.assertEqual(page.selected_dids(), ["did-2"])
        self.assertEqual(speaker_list.verticalScrollBar().value(), 0)

    def test_uncertain_timeout_is_not_auto_retried(self) -> None:
        self.gateway.speak_error = DeliveryUncertainError("timeout")
        plugin = self.host.plugins["xiaoai_speaker"].instance
        assert plugin is not None

        plugin.send_text("did-1", "可能已播报")
        self._wait_for_send(plugin)

        records = self.records.list_records()
        self.assertEqual(records[0]["status"], STATUS_UNKNOWN)
        self.assertEqual(len(self.gateway.spoken), 1)

    def test_history_selected_row_uses_light_text(self) -> None:
        page = HistoryPage(lambda _record: True, lambda _path, _filters: 0)
        self.addCleanup(page.deleteLater)
        page.set_records(
            [
                {
                    "id": 1,
                    "created_at": "2026-12-21 14:00:00",
                    "device_name": "电竞大屏（电竞房）",
                    "request": {"text": "这是一条很长的测试播报内容，用于确认悬浮全文。"},
                    "status": STATUS_SUCCESS,
                    "latency_ms": 100,
                    "error_message": "",
                }
            ]
        )

        self.assertIsInstance(page.table.itemDelegate(), HistoryCellDelegate)
        self.assertEqual(
            page.table.item(0, 2).toolTip(),
            "这是一条很长的测试播报内容，用于确认悬浮全文。",
        )

    def test_history_status_chips_update_filters_once(self) -> None:
        page = HistoryPage(lambda _record: True, lambda _path, _filters: 0)
        self.addCleanup(page.deleteLater)
        refresh_count = 0

        def count_refresh() -> None:
            nonlocal refresh_count
            refresh_count += 1

        page.refresh = count_refresh

        self.assertEqual(page.filters()["status"], "")
        page.status_buttons["failed"].click()
        self.assertEqual(page.filters()["status"], "failed")
        self.assertEqual(refresh_count, 1)

        page.status_buttons["failed"].click()
        self.assertEqual(refresh_count, 1)

        page.status_buttons["unknown"].click()
        self.assertEqual(page.filters()["status"], "unknown")
        self.assertEqual(refresh_count, 2)

    def test_alias_dialog_updates_combo_and_history_name(self) -> None:
        plugin = self.host.plugins["xiaoai_speaker"].instance
        assert plugin is not None

        record_id = self.records.create_pending(
            plugin_id="xiaoai_speaker",
            category="text_to_speech",
            title="旧播报",
            request={"text": "旧播报", "speaker_did": "did-alias"},
            device_did="did-alias",
            device_name="did-alias",
        )
        self.records.mark_result(record_id, STATUS_SUCCESS)

        page = XiaoaiPage()
        self.addCleanup(page.deleteLater)
        page.set_speakers(
            [
                Speaker(
                    did="did-alias",
                    name="Xiaomi Smart Speaker",
                    model="model",
                    online=True,
                    room_name="主卧",
                )
            ]
        )
        plugin.page = page

        with patch.object(
            QInputDialog,
            "getText",
            return_value=("主卧大屏", True),
        ):
            plugin.edit_current_alias()

        self.assertEqual(self.gateway.aliases["did-alias"], "主卧大屏")
        self.assertEqual(
            page.speaker_list.display_name("did-alias"),
            "主卧大屏（主卧）",
        )
        self.assertEqual(
            self.records.get_record(record_id)["device_name"],
            "主卧大屏（主卧）",
        )

    def test_home_shows_latest_records(self) -> None:
        self.records.create_pending(
            plugin_id="xiaoai_speaker",
            category="text_to_speech",
            title="最近播报",
            request={"text": "最近播报", "speaker_did": "did-1"},
            device_did="did-1",
            device_name="电竞房音箱",
        )
        shell = AppShell(self.host)
        self.addCleanup(shell.deleteLater)
        shell.refresh_home()

        self.assertEqual(shell.home_page.recent_list_layout.count(), 1)

    def test_history_replay_requires_confirmation(self) -> None:
        record_id = self.records.create_pending(
            plugin_id="xiaoai_speaker",
            category="text_to_speech",
            title="需要确认",
            request={
                "text": "需要确认",
                "speaker_did": "did-1",
                "speaker_name": "电竞房音箱",
            },
            device_did="did-1",
            device_name="电竞房音箱",
        )
        self.records.mark_result(record_id, STATUS_SUCCESS)

        history_plugin = self.host.plugins["operation_history"].instance
        assert history_plugin is not None
        page = history_plugin.create_page()
        page.refresh()
        page.table.selectRow(0)

        with patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.No,
        ):
            page._replay_selected()
        self.assertEqual(self.gateway.spoken, [])

        with patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            page._replay_selected()

        speaker_plugin = self.host.plugins["xiaoai_speaker"].instance
        assert speaker_plugin is not None
        self._wait_for_send(speaker_plugin)
        self.assertEqual(self.gateway.spoken, [("did-1", "需要确认")])

    def _wait_for_send(self, plugin) -> None:
        thread = plugin._send_thread  # noqa: SLF001
        if thread is not None:
            self.assertTrue(thread.wait(5000))
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
