#!/usr/bin/env python3
"""config 双守卫：校验最终 .config 相对官方 stock.config 的改动是否都在预期内。

第一层 · ABI 硬守卫
------------------
vendor_dlkm 原厂模块是按官方 boot.img 的配置编译并冻结 ABI 的。下面几项一旦
不一致，预编译模块就会 CRC / ABI 不匹配而无法加载，属于「改了必崩」：

  - 页大小三选一（ARM64_4K/16K/64K_PAGES）
  - 页表级别（PGTABLE_LEVELS）
  - 物理/虚拟地址位宽（ARM64_PA_BITS / ARM64_VA_BITS）

第二层 · 全量 config 白名单对照
-------------------------------
拿官方 stock.config 做基准，凡是不在「白名单」里的差异（值变化 / 新增开启 /
移除）一律判失败，用于捕获非预期的 config 漂移（例如某次 olddefconfig 因内核源
更新悄悄翻动了某个无关项）。

白名单只放行「有意改动」：

  - 功能组前缀/精确键：KSU / SUSFS / KPM / NoMount / NTsync / nftables /
    usb-serial / SYSVIPC / NTFS / devtmpfs / tmpfs / macvlan / mqueue /
    namespace / BBR 默认调度 / 版本号 / 关闭符号裁剪。
  - debug 关闭级联：KASAN / KFENCE / KUNIT / UBSAN 及它们被关闭后随之消失的
    测试/探测项。
  - added 且值为 n（olddefconfig 把隐式项显式写成 n，语义无变化）自动放行。
  - added 且值为数字/字符串默认参数（olddefconfig 显式化默认值）自动放行。

Usage:
    verify_abi_config.py <stock.config> <final.config>
"""
from __future__ import annotations

import re
import sys

# --------------------------------------------------------------------------
# 第一层：ABI 硬守卫
# --------------------------------------------------------------------------
ABI_KEYS = (
    "ARM64_4K_PAGES",
    "ARM64_16K_PAGES",
    "ARM64_64K_PAGES",
    "PGTABLE_LEVELS",
    "ARM64_PA_BITS",
    "ARM64_VA_BITS",
)

_PAGE_KEYS = ("ARM64_4K_PAGES", "ARM64_16K_PAGES", "ARM64_64K_PAGES")

# --------------------------------------------------------------------------
# 第二层：config 白名单（键名均为去掉 CONFIG_ 前缀后的部分）
# --------------------------------------------------------------------------

# 功能组前缀：该功能域内任何差异都视为预期。
WHITELIST_PREFIXES = (
    # root 管理器：SukiSU/KSU 驱动 + SUSFS（KSU_SUSFS_*）+ KPM
    "KSU", "KPM",
    # NoMount / NTsync
    "NOMOUNT", "NTSYNC",
    # Baseband-guard LSM（BBG / BBG_BLOCK_BOOT / BBG_BLOCK_RECOVERY）
    "BBG",
    # nftables + netfilter 扩展 + ipset + ip6tables
    "NFT", "NF_TABLES", "NF_LOG", "NF_DUP_NETDEV", "NF_FLOW_TABLE",
    "IP_SET", "IP6_NF", "NETFILTER",
    # usb-serial 驱动族（built-in）
    "USB_SERIAL",
    # Droidspaces 所需 System V IPC
    "SYSVIPC",
    # extras：NTFS / devtmpfs / tmpfs / macvlan / mqueue
    "NTFS3", "DEVTMPFS", "TMPFS_", "MACVLAN", "POSIX_MQUEUE",
    # 版本号（LOCALVERSION / LOCALVERSION_AUTO）
    "LOCALVERSION",
    # 网络默认拥塞控制 / 队列调度（BBR：DEFAULT_BBR 等）
    "DEFAULT_",
    # 关闭 debug：KASAN / KFENCE / KUNIT / UBSAN
    "KASAN", "KFENCE", "KUNIT", "UBSAN",
)

# 精确键：无法用前缀成组、或需要明确点名的项。
WHITELIST_EXACT = frozenset((
    # cgroup limits
    "CFS_BANDWIDTH", "CGROUP_PIDS",
    # BBR 的队列调度默认项
    "NET_SCH_DEFAULT",
    # namespace（extras）
    "PID_NS", "USER_NS", "IPC_NS",
    # macvlan 的 companion
    "MACVTAP",
    # ABI：关闭符号裁剪（TRIM_UNUSED_KSYMS 及其白名单项）
    "TRIM_UNUSED_KSYMS", "UNUSED_KSYMS_WHITELIST",
    # Baseband-guard：CONFIG_LSM 追加 baseband_guard
    "LSM",
    # vendor 平台默认开启项，被 olddefconfig 显式化（非我们主动改动）
    "OPLUS_SCHED_GROUP_OPT", "OPLUS_SYSTEM_KERNEL_QCOM",
))

# 子串匹配：debug/test 关闭后的级联移除项（KASAN/KFENCE/KUNIT/UBSAN 依赖消失）。
WHITELIST_SUBSTR = (
    "KUNIT",          # *_KUNIT_TEST / *_KUNIT / *_KUNIT_TESTS
    "_TEST",          # *_TEST
    "TEST_",          # TEST_*
    "RUST",           # RUST / RUST_IS_AVAILABLE
    "SCMVERSION",     # MODULE_SCMVERSION
    "STACKDEPOT",     # STACKDEPOT_ALWAYS_INIT
    "CC_CAN_LINK",    # CC_CAN_LINK / CC_CAN_LINK_STATIC
    "CC_HAS_UBSAN",   # CC_HAS_UBSAN_ARRAY_BOUNDS
    "REGMAP_BUILD", "REGMAP_RAM",
    "UAPI_HEADER",    # UAPI_HEADER_TEST
    "SND_SOC_TOPOLOGY_BUILD", "SND_SOC_UTILS",
    "HMBIRD_SCHED",   # vendor 调度器，随 debug 关闭级联移除
)

_NOT_SET = re.compile(r"^# CONFIG_([A-Za-z0-9_]+) is not set$")
_SET = re.compile(r"^CONFIG_([A-Za-z0-9_]+)=(.*)$")

# y / m 表示「开启/编译为模块」；其余（n、数字、带引号字符串）不在此列。
_IS_ON = re.compile(r"^[ym]$")


def parse(path: str) -> dict[str, str]:
    values: dict[str, str] = {}
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            m = _NOT_SET.match(line)
            if m:
                values[m.group(1)] = "n"
                continue
            m = _SET.match(line)
            if m:
                values[m.group(1)] = m.group(2)
    return values


def is_whitelisted(key: str) -> bool:
    if any(key.startswith(p) for p in WHITELIST_PREFIXES):
        return True
    if key in WHITELIST_EXACT:
        return True
    if any(s in key for s in WHITELIST_SUBSTR):
        return True
    return False


def check_config_drift(stock: dict[str, str], final: dict[str, str]) -> tuple[list[str], dict[str, int]]:
    """对比 stock 与 final，返回 (errors, stats)。

    放行规则：
      - added 且值为 n：olddefconfig 显式化，语义无变化 → 自动放行。
      - added 且值为数字/字符串默认参数：显式化默认值 → 自动放行。
      - added 且值为 y/m（真正新开启）：须命中白名单。
      - removed：须命中白名单。
      - changed：须命中白名单。
    """
    errors: list[str] = []
    stats = {"changed_ok": 0, "added_ok": 0, "removed_ok": 0}

    for key in sorted(set(stock) | set(final)):
        s = stock.get(key)
        f = final.get(key)

        if s is None:
            # added：final 有、stock 无
            if f == "n" or not _IS_ON.fullmatch(f):
                stats["added_ok"] += 1
                continue
            if is_whitelisted(key):
                stats["added_ok"] += 1
            else:
                errors.append(f"added(ON) CONFIG_{key}={f}")
        elif f is None:
            # removed：stock 有、final 无
            if is_whitelisted(key):
                stats["removed_ok"] += 1
            else:
                errors.append(f"removed CONFIG_{key} (stock={s})")
        elif s != f:
            # changed：值变化
            if is_whitelisted(key):
                stats["changed_ok"] += 1
            else:
                errors.append(f"changed CONFIG_{key}: stock={s} final={f}")

    return errors, stats


def main() -> int:
    if len(sys.argv) != 3:
        sys.stderr.write("usage: verify_abi_config.py <stock.config> <final.config>\n")
        return 2

    stock = parse(sys.argv[1])
    final = parse(sys.argv[2])

    failed = False

    # --- 第一层：ABI 硬守卫 ---
    for key in ABI_KEYS:
        s = stock.get(key, "n")
        f = final.get(key, "n")
        if s != f:
            print(f"::error::ABI guard: CONFIG_{key} mismatch (stock={s!r}, final={f!r})")
            failed = True

    page_on = [k for k in _PAGE_KEYS if final.get(k, "n") == "y"]
    if len(page_on) != 1:
        print(f"::error::ABI guard: expected exactly one page size enabled, got {page_on or 'none'}")
        failed = True

    # --- 第二层：全量 config 白名单对照 ---
    errors, stats = check_config_drift(stock, final)
    for e in errors:
        print(f"::error::config guard: {e}")
        failed = True

    if failed:
        return 1

    print(
        "config guards OK: ABI hard keys match stock; "
        f"config drift within whitelist "
        f"(changed={stats['changed_ok']}, added={stats['added_ok']}, removed={stats['removed_ok']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
