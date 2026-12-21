"""插件 API：清单、上下文、导航和插件基类。

第一版只加载本机可信插件，不提供进程级安全沙箱。
插件可以访问米家网关、操作记录、设置和导航能力。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from collections.abc import Callable

if TYPE_CHECKING:
    from .records import OperationService
    from .settings_store import SettingsStore
    from ..xiaomi import MijiaGateway

PLUGIN_API_VERSION = 1


class Navigator(Protocol):
    """主壳向插件开放的导航能力。"""

    def go_home(self) -> None: ...

    def open_plugin(self, plugin_id: str) -> None: ...

    def request_relogin(self) -> None: ...


class NavigatorBus:
    """解除 PluginHost 与 AppShell 之间的初始化循环依赖。"""

    def __init__(self) -> None:
        self._shell: Any = None
        self._relogin_callback: Any = None

    def bind(self, shell: Any, relogin_callback: Any) -> None:
        self._shell = shell
        self._relogin_callback = relogin_callback

    def go_home(self) -> None:
        if self._shell is not None:
            self._shell.go_home()

    def open_plugin(self, plugin_id: str) -> None:
        if self._shell is not None:
            self._shell.open_plugin(plugin_id)

    def request_relogin(self) -> None:
        if self._relogin_callback is not None:
            self._relogin_callback()


@dataclass(frozen=True)
class PluginManifest:
    id: str
    name: str
    version: str
    entry: str
    api_version: int = PLUGIN_API_VERSION
    description: str = ""
    icon: str = "🧩"
    default_visible: bool = True
    origin: str = "bundled"
    path: Path | None = field(default=None, compare=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any], path: Path, origin: str) -> "PluginManifest":
        plugin_id = str(data.get("id", "")).strip()
        name = str(data.get("name", "")).strip()
        version = str(data.get("version", "")).strip()
        entry = str(data.get("entry", "")).strip()
        api_version = int(data.get("api_version", PLUGIN_API_VERSION))

        missing = [
            field_name
            for field_name, value in (
                ("id", plugin_id),
                ("name", name),
                ("version", version),
                ("entry", entry),
            )
            if not value
        ]
        if missing:
            raise ValueError(f"plugin.toml 缺少字段：{', '.join(missing)}")
        if api_version != PLUGIN_API_VERSION:
            raise ValueError(
                f"插件 API 版本 {api_version} 与主程序 {PLUGIN_API_VERSION} 不兼容"
            )
        if ":" not in entry:
            raise ValueError("entry 格式应为 '模块文件:插件类名'，例如 plugin:MyPlugin")

        return cls(
            id=plugin_id,
            name=name,
            version=version,
            entry=entry,
            api_version=api_version,
            description=str(data.get("description", "")),
            icon=str(data.get("icon", "🧩")) or "🧩",
            default_visible=bool(data.get("default_visible", True)),
            origin=origin,
            path=path,
        )


@dataclass
class PluginContext:
    plugin_id: str
    gateway: "MijiaGateway"
    records: "OperationService"
    settings: "SettingsStore"
    navigator: Navigator
    logger: logging.Logger
    replay_record: Callable[[int], bool]


class MijiaPlugin:
    """所有插件的基类。"""

    def __init__(self, context: PluginContext) -> None:
        self.ctx = context

    def create_page(self) -> Any:
        raise NotImplementedError("插件必须实现 create_page()")

    def replay(self, record: dict[str, Any]) -> bool:
        """处理历史记录中的手动重发；返回是否已接管该记录。"""

        return False

    def shutdown(self) -> None:
        """主程序退出或插件禁用时释放资源。"""
