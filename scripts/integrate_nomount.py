#!/usr/bin/env python3
"""Install the NoMount kernel source into a kernel tree.

The userspace NoMount metamodule still handles module scanning, the nm CLI,
UID exclusions and the WebUI.  This script only wires the kernel part into
fs/nomount so it can be built as CONFIG_NOMOUNT=y instead of loading the
release's precompiled LKM.

Usage:
  python3 scripts/integrate_nomount.py <kernel-tree> <nomount-kernel-src>
"""

from __future__ import annotations

import pathlib
import shutil
import sys


def fail(message: str) -> None:
    print(f"::error::{message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    if len(sys.argv) != 3:
        fail("usage: integrate_nomount.py <kernel-tree> <nomount-kernel-src>")

    kernel = pathlib.Path(sys.argv[1])
    src = pathlib.Path(sys.argv[2])
    if not (src / "nomount.c").is_file() or not (src / "Kconfig").is_file():
        fail(f"not a NoMount kernel/src directory: {src}")

    dest = kernel / "fs" / "nomount"
    dest.mkdir(parents=True, exist_ok=True)
    for path in src.iterdir():
        if path.is_file():
            shutil.copy2(path, dest / path.name)

    for name in ("nomount.c", "nomount.h", "Kconfig", "Makefile"):
        if not (dest / name).is_file():
            fail(f"missing fs/nomount/{name}")

    kconfig_path = kernel / "fs" / "Kconfig"
    kconfig = kconfig_path.read_text(encoding="utf-8")
    if 'source "fs/nomount/Kconfig"' not in kconfig:
        lines = kconfig.splitlines()
        endmenus = [i for i, line in enumerate(lines) if line.startswith("endmenu")]
        if not endmenus:
            fail("fs/Kconfig has no endmenu")
        lines.insert(endmenus[-1], 'source "fs/nomount/Kconfig"')
        kconfig_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    makefile_path = kernel / "fs" / "Makefile"
    makefile = makefile_path.read_text(encoding="utf-8")
    if "CONFIG_NOMOUNT" not in makefile:
        makefile = makefile.rstrip("\n") + "\nobj-$(CONFIG_NOMOUNT) += nomount/\n"
        makefile_path.write_text(makefile, encoding="utf-8", newline="\n")

    if 'source "fs/nomount/Kconfig"' not in kconfig_path.read_text(encoding="utf-8"):
        fail("failed to add fs/nomount/Kconfig source")
    if "CONFIG_NOMOUNT" not in makefile_path.read_text(encoding="utf-8"):
        fail("failed to add fs/nomount to fs/Makefile")

    print(f"NoMount kernel source installed: {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
