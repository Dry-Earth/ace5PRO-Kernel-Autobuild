#!/usr/bin/env python3
"""Apply the Goldzxcbug cgroup-limits kABI patch to a kernel tree.

Upstream patch:
    Goldzxcbug/Droidspaces_Kernel_patch
    cgroup_limits/fix_cgroup_limits_kabi_6.6.89.patch

It targets oneplus/sm8750 6.6.89 with CONFIG_CFS_BANDWIDTH=n and
CONFIG_CGROUP_PIDS=n frozen into the KMI.  On LineageOS 6.6.144 all hunks
apply with line offsets except the single hunk in include/linux/cgroup-defs.h:
our tree inserts CSS_COUNTERS_SIZE / CGROUP_ROOT_BACKPORT_PADDING_SIZE
between ``#define SUBSYS`` and ``enum cgroup_subsys_id``, so the upstream
context no longer matches.

The patch intent for that file is small and deterministic, so it is applied
here by anchor instead of by line number.  Every other file is applied from
the upstream patch verbatim, which keeps the third-party content authoritative.

Usage:
    apply_cgroup_kabi_patch.py <kernel-root> <patch-file>
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile

TARGET = "include/linux/cgroup-defs.h"

PIDS_BLOCK = """#undef CGROUP_SUBSYS_KABI
#undef SUBSYS

/*
 * Keep the original IDs and array bounds when enabling PIDS on a kernel
 * whose Android KMI was frozen with CONFIG_CGROUP_PIDS=n.  Only cgroup core
 * walks the extra runtime slot; ABI-visible arrays retain their old bounds.
 */
#ifdef CONFIG_CGROUP_PIDS
enum { pids_cgrp_id = CGROUP_SUBSYS_COUNT };
#define CGROUP_SUBSYS_COUNT_ACTIVE (CGROUP_SUBSYS_COUNT + 1)
#else
#define CGROUP_SUBSYS_COUNT_ACTIVE CGROUP_SUBSYS_COUNT
#endif
"""


def split_patch(text: str) -> list[str]:
    """Return one text chunk per ``diff --git`` section."""
    chunks: list[str] = []
    current: list[str] = []
    for line in text.splitlines(keepends=True):
        if line.startswith("diff --git "):
            if current:
                chunks.append("".join(current))
            current = [line]
        elif current:
            current.append(line)
    if current:
        chunks.append("".join(current))
    return chunks


def patch_target(chunk: str) -> str:
    first = chunk.splitlines()[0]
    # diff --git a/<path> b/<path>
    return first.rsplit(" b/", 1)[-1].strip()


def apply_cgroup_defs(path: str) -> None:
    with open(path, encoding="utf-8", errors="surrogateescape") as handle:
        text = handle.read()

    if "pids_cgrp_id" in text:
        print(f"[cgroup-kabi] {TARGET}: already patched, skipping")
        return

    anchor = "#define SUBSYS(_x) _x ## _cgrp_id,"
    if anchor not in text:
        raise SystemExit(f"{TARGET}: anchor not found: {anchor!r}")
    text = text.replace(anchor, anchor + "\n#define CGROUP_SUBSYS_KABI", 1)

    undef = "#undef SUBSYS\n"
    if undef not in text:
        raise SystemExit(f"{TARGET}: anchor not found: {undef!r}")
    text = text.replace(undef, PIDS_BLOCK, 1)

    with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as handle:
        handle.write(text)
    print(f"[cgroup-kabi] {TARGET}: applied by anchor")


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit(f"usage: {sys.argv[0]} <kernel-root> <patch-file>")

    root, patch_file = sys.argv[1], sys.argv[2]
    with open(patch_file, encoding="utf-8", errors="surrogateescape") as handle:
        text = handle.read()

    chunks = split_patch(text)
    if not chunks:
        raise SystemExit(f"{patch_file}: no diff sections found")

    rest: list[str] = []
    skipped = 0
    for chunk in chunks:
        if patch_target(chunk) == TARGET:
            skipped += 1
            continue
        rest.append(chunk)

    if skipped != 1:
        raise SystemExit(
            f"{patch_file}: expected exactly one {TARGET} section, found {skipped}"
        )

    if rest:
        with tempfile.NamedTemporaryFile(
            "w", suffix=".patch", delete=False, encoding="utf-8",
            errors="surrogateescape", newline="\n",
        ) as handle:
            handle.write("".join(rest))
            tmp = handle.name
        try:
            result = subprocess.run(
                ["patch", "-p1", "--forward", "--no-backup-if-mismatch",
                 "--input", tmp],
                cwd=root,
            )
            if result.returncode != 0:
                print("[cgroup-kabi] patch failed for the non-KABI hunks", file=sys.stderr)
                return result.returncode
        finally:
            os.unlink(tmp)

    apply_cgroup_defs(os.path.join(root, TARGET))

    with open(os.path.join(root, TARGET), encoding="utf-8", errors="replace") as handle:
        final = handle.read()
    for marker in ("#define CGROUP_SUBSYS_KABI", "CGROUP_SUBSYS_COUNT_ACTIVE",
                   "pids_cgrp_id"):
        if marker not in final:
            raise SystemExit(f"{TARGET}: missing marker after patch: {marker}")

    print("[cgroup-kabi] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
