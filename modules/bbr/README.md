# BBR Enable + Tuning

内核已经编入 BBR（`CONFIG_TCP_CONG_BBR=y`），但默认拥塞控制仍是 `cubic`。
这个模块在开机时把运行时参数切到 BBR，不需要重新编译或刷内核。

## 默认行为

| 参数 | 值 |
|---|---|
| `net.core.default_qdisc` | `fq` |
| `net.ipv4.tcp_congestion_control` | `bbr` |
| `net.ipv4.tcp_fastopen` | `3`（客户端 + 服务端） |
| `net.ipv4.tcp_mtu_probing` | `1` |
| `net.ipv4.tcp_slow_start_after_idle` | `0` |

## 自定义

创建 `/data/adb/bbr.conf`，例如：

```sh
BBR_QDISC=fq
BBR_CC=bbr
BBR_FASTOPEN=3
BBR_MTU_PROBING=1
BBR_SLOW_START_AFTER_IDLE=0
```

没写的项使用默认值。改完重启生效。

## 安装

KernelSU / SukiSU / Magisk 管理器 → 模块 → 从本地安装 → 选择
`BBR-enable.zip` → 重启。

## 验证

```bash
adb shell cat /proc/sys/net/ipv4/tcp_congestion_control   # bbr
adb shell cat /proc/sys/net/core/default_qdisc            # fq
adb shell cat /proc/sys/net/ipv4/tcp_fastopen             # 3
adb shell dmesg | grep '\[bbr\]'
```

如果内核没有 BBR，模块会在日志里写 `bbr not available` 并跳过，不会改坏设置。

## 说明

BBR 算法本身是内核代码，不能靠模块"新增"；这个模块只做运行时启用和调参。
想开机默认就是 BBR、连模块都不装，用构建开关 `enable_bbr_default=true`。
