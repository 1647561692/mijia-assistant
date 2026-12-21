"""操作记录 CSV 导出。"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

STATUS_TEXT = {
    "pending": "发送中",
    "success": "成功",
    "failed": "失败",
    "unknown": "结果未知",
}

CSV_HEADERS = [
    "ID",
    "创建时间",
    "更新时间",
    "插件",
    "类型",
    "设备",
    "设备ID",
    "内容",
    "状态",
    "耗时(ms)",
    "错误信息",
    "父记录ID",
]


def export_records_csv(records: list[dict[str, Any]], path: str | Path) -> Path:
    """把记录导出为带 BOM 的 UTF-8 CSV，方便 Excel 直接打开。"""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    with target.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(CSV_HEADERS)
        for record in records:
            request = record.get("request") or {}
            content = request.get("text") or record.get("title") or ""
            writer.writerow(
                [
                    record.get("id", ""),
                    record.get("created_at", ""),
                    record.get("updated_at", ""),
                    record.get("plugin_id", ""),
                    record.get("category", ""),
                    record.get("device_name", ""),
                    record.get("device_did", ""),
                    content,
                    STATUS_TEXT.get(record.get("status"), record.get("status", "")),
                    record.get("latency_ms", ""),
                    record.get("error_message", ""),
                    record.get("parent_id", ""),
                ]
            )

    return target
