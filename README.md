# 米家助手（本地版）

非官方本地米家扩展平台。小爱播报是第一个插件，操作记录是第二个内置插件；后续功能按独立插件文件夹扩展。

## 运行

### Windows

双击项目根目录的 `start-windows.bat` 即可。首次启动会自动安装 uv、项目专用 Python 3.12 和依赖到 `.python/`、`.venv/`，需要联网。

如果启动失败或窗口一闪而过，双击 `start-windows-debug.bat`，保留控制台错误信息，并查看 `data/logs/app.log`；无控制台启动的早期错误会写入 `data/logs/pythonw-stderr.log`。

也可以在 PowerShell 中执行：

```powershell
.\scripts\setup-windows.bat
.\scripts\run-windows-debug.bat
```

### macOS / Linux

macOS 可在 Finder 中双击 `start-macos.command`；Linux 或使用终端时执行：

```bash
chmod +x start-macos.command start-linux.sh scripts/*.sh scripts/*.command
./start-linux.sh          # Linux
./start-macos.command     # macOS，也可直接用终端执行
```

首次运行会通过 uv 把 Python 3.12 安装到项目 `.python/`，再创建 `.venv/` 并安装依赖。初始化完成后，日常启动只使用项目内解释器，不依赖系统 Python。Linux 若缺少 Qt 系统库，仍需按发行版提示安装图形运行库。

## 目录结构

```text
.python/                  项目专用 Python 运行时
.venv/                    项目虚拟环境
data/
  auth.json               米家登录凭证（敏感，不提交）
  device_names.json       DID、房间名和设备展示名缓存（不含 token/IP）
  mijia_assistant.db      SQLite 操作记录
  settings.json           主题、界面和插件显示设置
  logs/app.log            滚动运行日志
plugins/                  内置插件，每个插件一个文件夹
external_plugins/         第三方或后续自行追加的插件
scripts/                  初始化和运行脚本
src/mijia_assistant/      主程序、插件 API、米家网关和主界面
tests/                    离线测试
```

## 插件结构

每个插件目录至少包含：

```text
plugins/my_plugin/
  plugin.toml
  plugin.py
```

`plugin.toml` 示例：

```toml
id = "my_plugin"
name = "我的插件"
version = "0.1.0"
api_version = 1
entry = "plugin:MyPlugin"
description = "插件说明"
icon = "🧩"
default_visible = true
```

`plugin.py` 中的入口类继承 `mijia_assistant.core.plugin_api.MijiaPlugin`，实现 `create_page()` 即可提供完整页面。插件上下文可访问：

- `gateway`：米家设备接口适配层；
- `records`：通用 SQLite 操作记录；
- `settings`：插件和应用设置；
- `navigator`：返回主页、打开插件、重新登录等导航；
- `logger`：按插件名分文件来源记录日志；
- `replay_record(record_id)`：把历史记录路由回原插件重放。

主页“界面设置”可控制每个插件卡片是否显示。插件加载失败不会拖垮主界面，会在设置页显示错误。

## 设备名缓存与皮肤

- 登录后会自动同步一次家庭、房间和音箱名称，展示格式为“设备名（房间）”。
- 主页可切换米家家庭，选择会保存在 `settings.json`，下次进入默认使用上次家庭；切换后重新同步该家庭的房间和音箱。
- 账号卡片默认显示账号 ID 文字头像，点击头像可选择本地图片；头像文件保存在 `data/avatars/`。当前扫码登录凭证不包含米家昵称/头像 URL，因此暂不能自动拉取小米账号头像。
- 小爱播报页使用复选列表多选音箱，一次内容会逐台创建发送记录并播报；也可给指定设备设置本机别名，例如“主卧大屏（主卧）”，别名保存在 `device_names.json`，重新同步米家设备时不会被覆盖。
- 进入小爱页会读取所选音箱的当前音量；音量滑块默认只作为本次发送参数，只有勾选“发送前同步音量”后才会在播报前实际调用设备音量设置。
- 主页提供“重新同步房间设备名”按钮；同步过程中按钮锁定，避免连续点击发起并发请求。
- 同步成功后会按 DID 回填历史记录中的设备名称；房间接口失败不影响音箱列表加载。
- 界面设置内置云白简约、深空蓝夜、暖米奶茶、青松绿语、樱花粉雾五套主题，选择后立即生效并持久化。
- 本机账号区直接展示米家账号 ID；当前认证数据不包含小米昵称，因此不显示虚构昵称。

## 操作记录与重试语义

- 每次播报先写入 `pending`，成功、失败或结果未知后更新终态。
- 操作记录支持关键词、状态筛选和 CSV 导出；CSV 使用 UTF-8 BOM，可直接用 Excel 打开。
- 网络超时、连接中断标记为 `unknown`，不会自动重试，因为无法确认音箱是否已经播报。
- 用户在“操作记录”中手动重发前需要二次确认；确认后会创建一条新记录，并可能让音箱再次发声。

## 测试

```bash
.venv/bin/python -m compileall -q src plugins tests
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
```

## 安全与许可

- 本项目源码采用 [GPL-3.0-or-later](LICENSE) 协议；依赖 `mijiaAPI` 为 GPL-3.0-or-later，`PySide6` 为 LGPL/GPL 可选许可。
- 不保存小米账号密码；扫码凭证只保存在本机 `data/auth.json`。
- 日志会过滤常见 token、cookie、signature 字段，但仍应避免公开自己的日志和数据库。
- 第一版插件与主程序同进程，仅适合加载可信插件，不提供安全沙箱。
- GPL 具有强复制许可义务；若未来进行闭源分发，需要另行评估依赖与本项目许可义务。
