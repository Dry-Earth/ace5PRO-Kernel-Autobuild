#!/usr/bin/env python3
"""ABI 硬守卫：校验最终 .config 与官方 stock.config 的 ABI 硬约束项一致。

vendor_dlkm 原厂模块是按官方 boot.img 的配置编译并冻结 ABI 的。下面这几项
一旦不一致，预编译模块就会 CRC / ABI 不匹配而无法加载：

  - 页大小三选一（ARM64_4K/16K/64K_PAGES）
  - 页表级别（PGTABLE_LEVELS）
  - 物理/虚拟地址位宽（ARM64_PA_BITS / ARM64_VA_BITS）

这里只做「硬约束项」的严格比对，不校验功能项（KSU / SUSFS / BBR 等），
因此与「全开」变体不冲突。任何硬约束项差异都让构建失败。

Usage:
    verify_abi_config.py <stock.config> <final.config>
"""
from __future__ import annotations

import re
import sys

ABI_KEYS = (
    "ARM64_4K_PAGES",
    "ARM64_16K_PAGES",
    "ARM64_64K_PAGES",
    "PGTABLE_LEVELS",
    "ARM64_PA_BITS",
    "ARM64_VA_BITS",
)

_PAGE_KEYS = ("ARM64_4K_PAGES", "ARM64_16K_PAGES", "ARM64_64K_PAGES")

_NOT_SET = re.compile(r"^# CONFIG_([A-Za-z0-9_]+) is not set$")
_SET = re.compile(r"^CONFIG_([A-Za-z0-9_]+)=(.*)$")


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


def main() -> int:
    if len(sys.argv) != 3:
        sys.stderr.write("usage: verify_abi_config.py <stock.config> <final.config>\n")
        return 2

    stock = parse(sys.argv[1])
    final = parse(sys.argv[2])

    failed = False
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

    if failed:
        return 1

    print("ABI guard OK: page size / pgtable levels / address bits match stock")
    return 0


if __name__ == "__main__":
    sys.exit(main())
