"""通用操作记录服务。

所有插件都可以把一次外部动作写入 operation_record。播报只是第一个使用方。
超时/连接中断使用 unknown，不自动重试，避免外部设备已经执行后重复触发。
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

STATUS_PENDING = "pending"
STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
STATUS_UNKNOWN = "unknown"


class OperationService(QObject):
    changed = Signal()

    def __init__(self, database_path: Path) -> None:
        super().__init__()
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            str(self.database_path),
            check_same_thread=False,
        )
        self._connection.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS operation_record (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT,
                    plugin_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    device_did TEXT,
                    device_name TEXT,
                    title TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error_message TEXT,
                    latency_ms INTEGER,
                    parent_id INTEGER,
                    replayable INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            self._connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_operation_created "
                "ON operation_record(created_at DESC)"
            )
            self._connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_operation_plugin "
                "ON operation_record(plugin_id, category)"
            )

    @staticmethod
    def now() -> str:
        return datetime.now().isoformat(timespec="seconds")

    def create_pending(
        self,
        *,
        plugin_id: str,
        category: str,
        title: str,
        request: dict[str, Any],
        device_did: str | None = None,
        device_name: str | None = None,
        parent_id: int | None = None,
        replayable: bool = True,
    ) -> int:
        created_at = self.now()
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """
                INSERT INTO operation_record (
                    created_at, updated_at, plugin_id, category,
                    device_did, device_name, title, request_json,
                    status, parent_id, replayable
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    created_at,
                    created_at,
                    plugin_id,
                    category,
                    device_did,
                    device_name,
                    title,
                    json.dumps(request, ensure_ascii=False),
                    STATUS_PENDING,
                    parent_id,
                    int(replayable),
                ),
            )
            record_id = int(cursor.lastrowid)
        self.changed.emit()
        return record_id

    def mark_result(
        self,
        record_id: int,
        status: str,
        *,
        error_message: str | None = None,
        latency_ms: int | None = None,
    ) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                """
                UPDATE operation_record
                SET updated_at = ?, status = ?, error_message = ?, latency_ms = ?
                WHERE id = ?
                """,
                (self.now(), status, error_message, latency_ms, record_id),
            )
        self.changed.emit()

    def update_device_name_by_did(self, did: str, device_name: str) -> int:
        """用最新房间/设备名回填历史记录的展示名称，不改变操作状态时间。"""

        with self._lock, self._connection:
            cursor = self._connection.execute(
                """
                UPDATE operation_record
                SET device_name = ?
                WHERE device_did = ? AND COALESCE(device_name, '') != ?
                """,
                (device_name, did, device_name),
            )
            changed = cursor.rowcount
        if changed:
            self.changed.emit()
        return changed

    def get_record(self, record_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM operation_record WHERE id = ?",
                (record_id,),
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_records(
        self,
        *,
        limit: int = 200,
        plugin_id: str | None = None,
        category: str | None = None,
        status: str | None = None,
        keyword: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM operation_record WHERE 1 = 1"
        params: list[Any] = []
        if plugin_id:
            sql += " AND plugin_id = ?"
            params.append(plugin_id)
        if category:
            sql += " AND category = ?"
            params.append(category)
        if status:
            sql += " AND status = ?"
            params.append(status)
        if keyword and keyword.strip():
            escaped = self._escape_like(keyword.strip())
            like = f"%{escaped}%"
            sql += (
                " AND ("
                "title LIKE ? ESCAPE '\\' OR "
                "device_name LIKE ? ESCAPE '\\' OR "
                "device_did LIKE ? ESCAPE '\\' OR "
                "request_json LIKE ? ESCAPE '\\' OR "
                "error_message LIKE ? ESCAPE '\\'"
                ")"
            )
            params.extend([like, like, like, like, like])
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)

        with self._lock:
            rows = self._connection.execute(sql, params).fetchall()
        return [self._row_to_dict(row) for row in rows]

    @staticmethod
    def _escape_like(value: str) -> str:
        return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        try:
            data["request"] = json.loads(data.pop("request_json"))
        except (json.JSONDecodeError, KeyError):
            data["request"] = {}
        data["replayable"] = bool(data.get("replayable", 0))
        return data

    def close(self) -> None:
        with self._lock:
            self._connection.close()
