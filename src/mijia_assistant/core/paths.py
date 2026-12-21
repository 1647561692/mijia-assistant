"""源码运行阶段的本地路径。

打包阶段会改为使用系统用户数据目录；当前统一放在项目 data/ 下，便于开发和备份。
"""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]

DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = DATA_DIR / "logs"
BUNDLED_PLUGINS_DIR = PROJECT_ROOT / "plugins"
EXTERNAL_PLUGINS_DIR = PROJECT_ROOT / "external_plugins"

AUTH_PATH = DATA_DIR / "auth.json"
DATABASE_PATH = DATA_DIR / "mijia_assistant.db"
SETTINGS_PATH = DATA_DIR / "settings.json"
DEVICE_CACHE_PATH = DATA_DIR / "device_names.json"
AVATAR_DIR = DATA_DIR / "avatars"
LOG_PATH = LOG_DIR / "app.log"

for directory in (
    DATA_DIR,
    LOG_DIR,
    AVATAR_DIR,
    BUNDLED_PLUGINS_DIR,
    EXTERNAL_PLUGINS_DIR,
):
    directory.mkdir(parents=True, exist_ok=True)
