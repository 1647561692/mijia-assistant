"""轻量 JSON 设置存储。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._data: dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._data = {}
            return
        try:
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(self._data, dict):
                self._data = {}
        except (json.JSONDecodeError, OSError):
            # 设置文件损坏不应阻止启动；保留原文件并使用默认值。
            self._data = {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value
        self.save()

    def get_plugin_visibility(self, plugin_id: str, default: bool = True) -> bool:
        visibility = self.get("plugin_visibility", {})
        if not isinstance(visibility, dict):
            return default
        value = visibility.get(plugin_id, default)
        return bool(value)

    def set_plugin_visibility(self, plugin_id: str, visible: bool) -> None:
        visibility = self.get("plugin_visibility", {})
        if not isinstance(visibility, dict):
            visibility = {}
        visibility[plugin_id] = visible
        self.set("plugin_visibility", visibility)
