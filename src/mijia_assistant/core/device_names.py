"""DID 到中文位置/设备名称的本地缓存。

米家设备接口的设备名可能是英文型号名，房间名需要从家庭接口反查。
缓存只保存设备展示信息和用户本地别名，不保存 token、IP 等敏感连接字段。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Iterable


def format_device_display_name(name: str, location: str = "", did: str = "") -> str:
    """统一设备展示格式：设备名（房间/家庭）。"""

    primary = str(name or did or "未知设备").strip()
    location = str(location or "").strip()
    if location and location not in primary:
        return f"{primary}（{location}）"
    return primary


@dataclass
class DeviceNameInfo:
    did: str
    name: str = ""
    room_name: str = ""
    home_name: str = ""
    model: str = ""
    alias: str = ""
    updated_at: str = ""

    @property
    def display_name(self) -> str:
        location = self.room_name or self.home_name
        primary = self.alias or self.name or self.did
        return format_device_display_name(primary, location, self.did)


class DeviceNameStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._items: dict[str, DeviceNameInfo] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._items = {}
            return

        if not isinstance(raw, dict):
            return

        for did, value in raw.items():
            if not isinstance(value, dict):
                continue
            self._items[str(did)] = DeviceNameInfo(
                did=str(did),
                name=str(value.get("name", "")),
                room_name=str(value.get("room_name", "")),
                home_name=str(value.get("home_name", "")),
                model=str(value.get("model", "")),
                alias=str(value.get("alias", "")),
                updated_at=str(value.get("updated_at", "")),
            )

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {did: asdict(info) for did, info in self._items.items()}
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)

    def upsert(
        self,
        did: str,
        *,
        name: str = "",
        room_name: str = "",
        home_name: str = "",
        model: str = "",
    ) -> DeviceNameInfo:
        did = str(did)
        existing = self._items.get(did)
        now = datetime.now().isoformat(timespec="seconds")
        info = DeviceNameInfo(
            did=did,
            name=name or (existing.name if existing else ""),
            room_name=room_name or (existing.room_name if existing else ""),
            home_name=home_name or (existing.home_name if existing else ""),
            model=model or (existing.model if existing else ""),
            # 同步米家信息时不能覆盖用户设置的本地别名。
            alias=existing.alias if existing else "",
            updated_at=now,
        )
        self._items[did] = info
        return info

    def set_alias(self, did: str, alias: str) -> DeviceNameInfo:
        """设置或清空本地别名；空字符串表示恢复米家设备名。"""

        did = str(did)
        normalized_alias = str(alias or "").strip()
        existing = self._items.get(did)
        now = datetime.now().isoformat(timespec="seconds")

        if existing is None:
            info = DeviceNameInfo(did=did, alias=normalized_alias, updated_at=now)
        else:
            info = replace(existing, alias=normalized_alias, updated_at=now)

        self._items[did] = info
        self.save()
        return info

    def update_many(self, items: Iterable[DeviceNameInfo]) -> None:
        changed = False
        for info in items:
            if not info.did:
                continue
            info.updated_at = datetime.now().isoformat(timespec="seconds")
            self._items[info.did] = info
            changed = True
        if changed:
            self.save()

    def get(self, did: str) -> DeviceNameInfo | None:
        return self._items.get(str(did))

    def resolve(self, did: str | None, fallback: str | None = None) -> str:
        if not did:
            return fallback or "未知设备"
        info = self.get(did)
        if info is not None:
            return info.display_name
        return fallback or str(did)
