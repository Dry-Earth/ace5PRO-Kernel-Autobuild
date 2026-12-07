#!/usr/bin/env python3
"""Integrate the Baseband-guard LSM into a kernel tree (modern GKI path).

Baseband-guard (vc-teahouse/Baseband-guard) is a lightweight LSM that blocks
writes to critical block-device nodes (baseband / bootloader) from kernel space.
This script wires the modern LSM path only:

  - copies the source under security/baseband-guard/
  - appends ``obj-$(CONFIG_BBG) += baseband-guard/`` to security/Makefile
  - sources ``security/baseband-guard/Kconfig`` before the last endmenu

For kernels with the DEFINE_LSM infrastructure (5.1+, incl. 6.6) no SELinux
source patch is needed — the upstream Makefile gates that path on the absence
of ``#define DEFINE_LSM(lsm)``.  The one hard requirement is that CONFIG_LSM
contains ``baseband_guard``; see ``prepare_config.py --lsm-append``.

Usage:
    python3 scripts/integrate_baseband_guard.py <kernel-tree> <bbg-src-dir>
"""
from __future__ import annotations

import pathlib
import shutil
import sys

# Build-essential files copied into security/baseband-guard/.  Everything else
# in the upstream repo (setup.sh, docs, LICENSE, .github, sepatch.txt for the
# legacy SELinux patch) is not needed for the modern DEFINE_LSM path.
COPY_FILES = (
    "Kconfig",
    "Makefile",
    "baseband_guard.c",
    "baseband_guard.h",
    "blkdev_helper.c",
    "blkdev_helper.h",
    "kernel_compat.h",
)
COPY_DIRS = (
    "tracing",
)


def fail(message: str) -> None:
    print(f"::error::{message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    if len(sys.argv) != 3:
        fail("usage: integrate_baseband_guard.py <kernel-tree> <bbg-src-dir>")

    kernel = pathlib.Path(sys.argv[1])
    src = pathlib.Path(sys.argv[2])

    if not (src / "baseband_guard.c").is_file() or not (src / "Kconfig").is_file():
        fail(f"not a Baseband-guard source dir: {src}")

    dest = kernel / "security" / "baseband-guard"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    for name in COPY_FILES:
        f = src / name
        if not f.is_file():
            fail(f"missing Baseband-guard file: {name}")
        shutil.copy2(f, dest / name)

    for name in COPY_DIRS:
        d = src / name
        if not d.is_dir():
            fail(f"missing Baseband-guard dir: {name}")
        shutil.copytree(d, dest / name)

    for name in ("Makefile", "Kconfig", "baseband_guard.c", "baseband_guard.h",
                 "blkdev_helper.c", "blkdev_helper.h", "kernel_compat.h"):
        if not (dest / name).is_file():
            fail(f"missing security/baseband-guard/{name}")

    # Wire into security/Makefile.
    makefile_path = kernel / "security" / "Makefile"
    makefile = makefile_path.read_text(encoding="utf-8")
    if "baseband-guard/" not in makefile:
        makefile = makefile.rstrip("\n") + "\nobj-$(CONFIG_BBG) += baseband-guard/\n"
        makefile_path.write_text(makefile, encoding="utf-8", newline="\n")

    # Source into security/Kconfig before the last endmenu.
    kconfig_path = kernel / "security" / "Kconfig"
    kconfig = kconfig_path.read_text(encoding="utf-8")
    if 'source "security/baseband-guard/Kconfig"' not in kconfig:
        lines = kconfig.splitlines()
        endmenus = [i for i, line in enumerate(lines) if line.startswith("endmenu")]
        if not endmenus:
            fail("security/Kconfig has no endmenu")
        lines.insert(endmenus[-1], 'source "security/baseband-guard/Kconfig"')
        kconfig_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    if "baseband-guard/" not in makefile_path.read_text(encoding="utf-8"):
        fail("failed to add baseband-guard to security/Makefile")
    if 'source "security/baseband-guard/Kconfig"' not in kconfig_path.read_text(encoding="utf-8"):
        fail("failed to add baseband-guard to security/Kconfig")

    print(f"Baseband-guard LSM installed: {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
