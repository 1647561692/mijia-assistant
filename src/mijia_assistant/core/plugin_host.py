"""插件发现、加载和页面缓存。

目录约定：

plugins/                 随源码提供的内置插件
  my_plugin/
    plugin.toml
    plugin.py

external_plugins/        第三方或自行追加的插件，每个插件一个独立文件夹
  another_plugin/
    plugin.toml
    plugin.py
"""

from __future__ import annotations

import importlib.util
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .logging_setup import get_logger
from .paths import BUNDLED_PLUGINS_DIR, EXTERNAL_PLUGINS_DIR
from .plugin_api import (
    MijiaPlugin,
    NavigatorBus,
    PluginContext,
    PluginManifest,
)
from .records import OperationService
from .settings_store import SettingsStore
from ..xiaomi import MijiaGateway

logger = get_logger(__name__)


@dataclass
class LoadedPlugin:
    manifest: PluginManifest
    instance: MijiaPlugin | None = None
    error: str | None = None
    page: Any = field(default=None, repr=False)

    @property
    def available(self) -> bool:
        return self.instance is not None and self.error is None


class PluginHost:
    def __init__(
        self,
        gateway: MijiaGateway,
        records: OperationService,
        settings: SettingsStore,
        navigator: NavigatorBus,
    ) -> None:
        self.gateway = gateway
        self.records = records
        self.settings = settings
        self.navigator = navigator
        self.plugins: dict[str, LoadedPlugin] = {}

    def discover_and_load(self) -> dict[str, LoadedPlugin]:
        self.plugins.clear()
        roots = [
            ("bundled", BUNDLED_PLUGINS_DIR),
            ("external", EXTERNAL_PLUGINS_DIR),
        ]

        for origin, root in roots:
            if not root.exists():
                continue
            for plugin_dir in sorted(path for path in root.iterdir() if path.is_dir()):
                manifest_file = plugin_dir / "plugin.toml"
                if not manifest_file.exists():
                    continue
                self._load_one(origin, plugin_dir, manifest_file)

        logger.info("插件加载完成：%s", ", ".join(self.plugins.keys()) or "无")
        return self.plugins

    def _load_one(self, origin: str, plugin_dir: Path, manifest_file: Path) -> None:
        try:
            raw = tomllib.loads(manifest_file.read_text(encoding="utf-8"))
            manifest = PluginManifest.from_dict(raw, manifest_file, origin)
        except Exception as exc:
            logger.exception("插件清单无效：%s", manifest_file)
            fake_id = plugin_dir.name
            self.plugins[f"__invalid_{origin}_{plugin_dir.name}"] = LoadedPlugin(
                manifest=PluginManifest(
                    id=fake_id,
                    name=plugin_dir.name,
                    version="0.0.0",
                    entry="plugin:Plugin",
                    origin=origin,
                    path=manifest_file,
                ),
                error=f"清单加载失败：{exc}",
            )
            return

        if manifest.id in self.plugins:
            error = f"插件 ID 重复：{manifest.id}"
            logger.error(error)
            self.plugins[manifest.id] = LoadedPlugin(manifest=manifest, error=error)
            return

        try:
            instance = self._instantiate(manifest)
            self.plugins[manifest.id] = LoadedPlugin(manifest=manifest, instance=instance)
            logger.info("已加载插件 %s (%s)", manifest.id, manifest.version)
        except Exception as exc:
            logger.exception("插件初始化失败：%s", manifest.id)
            self.plugins[manifest.id] = LoadedPlugin(
                manifest=manifest,
                error=f"插件初始化失败：{exc}",
            )

    def _instantiate(self, manifest: PluginManifest) -> MijiaPlugin:
        assert manifest.path is not None
        plugin_dir = manifest.path.parent
        module_name, class_name = manifest.entry.split(":", 1)
        module_path = plugin_dir / f"{module_name}.py"
        if not module_path.exists():
            raise FileNotFoundError(f"入口文件不存在：{module_path}")

        unique_module_name = f"mijia_plugin_{manifest.id.replace('-', '_')}"
        spec = importlib.util.spec_from_file_location(unique_module_name, module_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"无法创建模块加载器：{module_path}")

        module = importlib.util.module_from_spec(spec)
        sys.modules[unique_module_name] = module

        # 允许插件目录内的辅助模块被导入。
        plugin_dir_text = str(plugin_dir)
        if plugin_dir_text not in sys.path:
            sys.path.insert(0, plugin_dir_text)

        spec.loader.exec_module(module)
        plugin_class = getattr(module, class_name)

        context = PluginContext(
            plugin_id=manifest.id,
            gateway=self.gateway,
            records=self.records,
            settings=self.settings,
            navigator=self.navigator,
            logger=get_logger(f"plugin.{manifest.id}"),
            replay_record=self.replay_record,
        )
        instance = plugin_class(context)
        if not isinstance(instance, MijiaPlugin):
            raise TypeError("插件入口类必须继承 MijiaPlugin")
        return instance

    def available_plugins(self) -> list[LoadedPlugin]:
        return [item for item in self.plugins.values() if item.available]

    def home_plugins(self) -> list[LoadedPlugin]:
        result = []
        for item in self.available_plugins():
            assert item.instance is not None
            visible = self.settings.get_plugin_visibility(
                item.manifest.id,
                item.manifest.default_visible,
            )
            if visible:
                result.append(item)
        return result

    def create_page(self, plugin_id: str) -> Any:
        loaded = self.plugins[plugin_id]
        if not loaded.available or loaded.instance is None:
            raise RuntimeError(loaded.error or "插件不可用")
        if loaded.page is None:
            loaded.page = loaded.instance.create_page()
        return loaded.page

    def replay_record(self, record_id: int) -> bool:
        record = self.records.get_record(record_id)
        if record is None:
            return False

        plugin_id = record["plugin_id"]
        loaded = self.plugins.get(plugin_id)
        if loaded is None or loaded.instance is None:
            raise RuntimeError(f"插件 {plugin_id} 不可用，无法重发")

        self.navigator.open_plugin(plugin_id)
        return bool(loaded.instance.replay(record))

    def shutdown_all(self) -> None:
        for loaded in self.plugins.values():
            if loaded.instance is None:
                continue
            try:
                loaded.instance.shutdown()
            except Exception:
                logger.exception("插件关闭失败：%s", loaded.manifest.id)
