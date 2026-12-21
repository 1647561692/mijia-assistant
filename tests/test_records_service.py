from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from mijia_assistant.core.record_export import export_records_csv
from mijia_assistant.core.records import (
    STATUS_FAILED,
    STATUS_SUCCESS,
    STATUS_UNKNOWN,
    OperationService,
)


class RecordQueryExportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = Path(self.temp_dir.name) / "records.db"
        self.service = OperationService(self.db)

        self.service.create_pending(
            plugin_id="xiaoai_speaker",
            category="text_to_speech",
            title="吃饭了",
            request={"text": "吃饭了", "speaker_name": "电竞房音箱"},
            device_name="电竞房音箱",
        )
        success_id = self.service.list_records()[0]["id"]
        self.service.mark_result(success_id, STATUS_SUCCESS, latency_ms=120)

        self.service.create_pending(
            plugin_id="xiaoai_speaker",
            category="text_to_speech",
            title="网络超时",
            request={"text": "网络超时", "speaker_name": "主卧音箱"},
            device_name="主卧音箱",
        )
        unknown_id = self.service.list_records()[0]["id"]
        self.service.mark_result(unknown_id, STATUS_UNKNOWN, error_message="timeout")

        self.service.create_pending(
            plugin_id="other",
            category="demo",
            title="失败动作",
            request={"text": "别的插件"},
        )
        failed_id = self.service.list_records()[0]["id"]
        self.service.mark_result(failed_id, STATUS_FAILED, error_message="boom")

    def tearDown(self) -> None:
        self.service.close()
        self.temp_dir.cleanup()

    def test_filter_by_status_and_keyword(self) -> None:
        success = self.service.list_records(status=STATUS_SUCCESS)
        self.assertEqual(len(success), 1)
        self.assertEqual(success[0]["request"]["text"], "吃饭了")

        unknown = self.service.list_records(status=STATUS_UNKNOWN, keyword="主卧")
        self.assertEqual(len(unknown), 1)

        keyword_all = self.service.list_records(keyword="音箱")
        self.assertEqual(len(keyword_all), 2)

    def test_keyword_like_wildcards_are_escaped(self) -> None:
        records = self.service.list_records(keyword="%")
        self.assertEqual(records, [])

    def test_device_name_can_backfill_by_did(self) -> None:
        record_id = self.service.create_pending(
            plugin_id="xiaoai_speaker",
            category="text_to_speech",
            title="旧记录",
            request={"text": "旧记录"},
            device_did="fake-speaker-did",
            device_name="fake-speaker-did",
        )

        changed = self.service.update_device_name_by_did(
            "fake-speaker-did",
            "Xiaomi 智能音箱 Pro（电竞房）",
        )

        self.assertEqual(changed, 1)
        record = self.service.get_record(record_id)
        self.assertEqual(record["device_name"], "Xiaomi 智能音箱 Pro（电竞房）")
        self.assertEqual(record["device_did"], "fake-speaker-did")

    def test_export_csv_contains_filtered_rows(self) -> None:
        records = self.service.list_records(status=STATUS_UNKNOWN)
        target = Path(self.temp_dir.name) / "export.csv"
        export_records_csv(records, target)

        with target.open("r", encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))

        self.assertEqual(rows[0][0], "ID")
        self.assertEqual(len(rows), 2)
        self.assertIn("网络超时", rows[1][7])
        self.assertEqual(rows[1][8], "结果未知")


if __name__ == "__main__":
    unittest.main()
