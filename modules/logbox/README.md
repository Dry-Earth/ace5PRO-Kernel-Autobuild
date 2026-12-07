# LogBox

一个用于查看、导出、清理内核与 Android 问题日志的 KernelSU / SukiSU 模块。

## 功能

- **状态**：内核、uptime、taint、logcat 缓冲区、tombstone / ANR / dropbox / pstore 大小
- **错误视图**：内核 BUG/Oops/WARNING/hung task/RCU stall、logcat crash、FATAL/ANR/Watchdog、tombstone/ANR/dropbox 列表
- **导出**：一次性打包内核日志 + logcat + tombstones + ANR + dropbox + KSU 日志
- **清理**：先备份，再清理 dmesg / logcat / tombstones / ANR / dropbox / KSU 日志

## 使用

### 管理器 WebUI

安装模块后，在 KernelSU / SukiSU 管理器里打开 LogBox 模块，点击「打开 WebUI」。

### Termux / ADB

```bash
su -c /data/adb/modules/logbox/bin/logctl status
su -c /data/adb/modules/logbox/bin/logctl errors --all
su -c /data/adb/modules/logbox/bin/logctl list
su -c /data/adb/modules/logbox/bin/logctl export --all
su -c /data/adb/modules/logbox/bin/logctl clean --all --yes
```

`clean` 必须显式带 `--yes`，并且会先备份到：

```text
/data/adb/logbox/backups/clean-<时间>/
```

### 导出位置

```text
/sdcard/Download/LogBox/<时间>/
/sdcard/Download/LogBox/logbox-<时间>.tar.gz
```

如果 `/sdcard` 不可写，会回退到：

```text
/data/adb/logbox/exports/
```

## 注意

- 所有命令需要 root。
- `clean` 会删除系统日志；执行前会备份，但仍建议先导出。
- 清理 `tombstones` / `ANR` / `dropbox` 不会删除目录本身。
- pstore 只导出，不自动清理。
- 不要删除 `/data/adb/logbox` 下的备份，除非你确认不需要。
