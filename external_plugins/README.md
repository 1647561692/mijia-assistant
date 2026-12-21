# 第三方 / 自行扩展插件目录

把外部插件放在本目录，每个插件一个独立文件夹：

```text
external_plugins/
  my_custom_plugin/
    plugin.toml
    plugin.py
```

主程序会同时扫描：

- `../plugins/`：内置插件；
- `external_plugins/`：第三方或后续自行追加的插件。

第一版插件与主程序同进程运行，没有安全沙箱，只安装你信任的插件。
