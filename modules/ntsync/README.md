# NTsync Permission Fix

内核会创建 `/dev/ntsync`，但 Android 的 `file_contexts` 没有对应规则，ueventd
通常把它标成 `u:object_r:gpu_device:s0`。结果就是：

- 容器里用 root（su 域）没问题
- 普通 app（Termux、Winlator、Wine）打开会被 SELinux 拒绝

这个模块做两件事：

1. `post-fs-data.sh` / `service.sh` 把 `/dev/ntsync` 改名为
   `u:object_r:ntsync_device:s0`，`chmod 0666`
2. `sepolicy.rule` 定义 `ntsync_device` 类型，并允许
   `untrusted_app` / `shell` / `system_server` 读写和 ioctl
   （ioctl 白名单 `0x4e80`–`0x4e8d`）

## 安装

KernelSU / SukiSU / Magisk 管理器 → 模块 → 从本地安装 → 选择
`NTsync-perm.zip` → 重启。

## 验证

```bash
adb shell ls -lZ /dev/ntsync
# 期望：u:object_r:ntsync_device:s0

adb shell dmesg | grep ntsync
# 期望：[ntsync] post-fs-data: ... ntsync_device ...

# 普通 app 域测试（Termux 里执行）：
ls -l /dev/ntsync
```

如果标签没变，检查内核是否真的启用了 NTsync（`/proc/misc` 里应有 `ntsync`）。
