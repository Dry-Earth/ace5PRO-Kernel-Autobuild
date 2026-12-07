#!/usr/bin/env python3
"""Adapt the susfs4ksu gki-android15-6.6 patch (v2.4.0) to a ColorOS tree.

The upstream SUSFS patch is rebased on android15-6.6.143.  ColorOS for the
OnePlus Ace 5 Pro (hummer) ships two 6.6 trees:

  - 6.6.30 (403/408/505): the OnePlusOSS msm-kernel tree lacks the GKI vendor
    hooks and the 16K-page helpers the upstream patch assumes, so five hunks
    need rewriting (namespace.c, base.c, memory.c, task_mmu.c x2).
  - 6.6.66 (861): the GKI common overlay already carries those hooks/helpers,
    so ONLY the fs/proc/base.c include hunk needs help (6.6.66 also lacks
    <linux/dma-buf.h>, same as 6.6.30).

Run it in CI before try_patch.sh:

    python3 scripts/adapt_susfs_patch.py <upstream.patch> <adapted.patch> \\
        --kernel-version 6.6.66
"""
from __future__ import annotations

import argparse
import os
import re
import sys

TAB = "\t"


def rewrite(src: str, version: str) -> str:
    def rep(old: str, new: str, name: str) -> None:
        nonlocal src
        n = src.count(old)
        if n != 1:
            raise SystemExit(f"adapt_susfs_patch: anchor '{name}' matched {n} times")
        src = src.replace(old, new)

    def adapt_base_c() -> None:
        # fs/proc/base.c: both 6.6.30 and 6.6.66 lack <linux/dma-buf.h>.
        rep("@@ -101,6 +101,10 @@", "@@ -101,5 +101,9 @@", "base.c @@")
        rep(
            " #include <linux/cpufreq_times.h>\n #include <linux/dma-buf.h>\n",
            " #include <linux/cpufreq_times.h>\n",
            "base.c dma-buf.h",
        )

    def adapt_namespace_c() -> None:
        # fs/namespace.c: drop the <trace/hooks/fs.h> context line 6.6.30 lacks.
        rep("@@ -32,12 +32,22 @@", "@@ -32,11 +32,21 @@", "namespace.c @@")
        rep(
            " #include <trace/hooks/blk.h>\n #include <trace/hooks/fs.h>\n",
            " #include <trace/hooks/blk.h>\n",
            "namespace.c trace/hooks/fs.h",
        )

    def adapt_memory_c() -> None:
        # mm/memory.c: drop the <linux/zswap.h> context line 6.6.30 lacks.
        rep("@@ -82,6 +82,9 @@", "@@ -82,5 +82,8 @@", "memory.c @@")
        rep(
            " #include <linux/sched/sysctl.h>\n #include <linux/zswap.h>\n",
            " #include <linux/sched/sysctl.h>\n",
            "memory.c zswap.h",
        )

    def adapt_task_mmu_case4() -> None:
        nonlocal src
        # fs/proc/task_mmu.c: rewrite the show_smaps_rollup() "Case 4" hunk.
        # 6.6.30 keeps the block brace-less and does not update last_vma_end,
        # so preserve that semantics while adding the SUSFS guard.
        new_hunk = (
            "@@ -1000,6 +1002,12 @@ static int show_smaps_rollup(struct seq_file *m, void *v)\n"
            " \n"
            f" {TAB * 3}/* Case 4 above */\n"
            f"-{TAB * 3}if (vma->vm_end > last_vma_end)\n"
            f"-{TAB * 4}smap_gather_stats(vma, &mss, last_vma_end);\n"
            f"+{TAB * 3}if (vma->vm_end > last_vma_end) {{\n"
            "+#ifdef CONFIG_KSU_SUSFS_SUS_MAP\n"
            f"+{TAB * 4}if (!vma->vm_file || !(SUSFS_IS_INODE_SUS_MAP(file_inode(vma->vm_file))))\n"
            f"+{TAB * 5}smap_gather_stats(vma, &mss, last_vma_end);\n"
            "+#else\n"
            f"+{TAB * 4}smap_gather_stats(vma, &mss, last_vma_end);\n"
            "+#endif // #ifdef CONFIG_KSU_SUSFS_SUS_MAP\n"
            f"+{TAB * 3}}}\n"
            f" {TAB * 2}}}\n"
            f" {TAB}}} for_each_vma(vmi, vma);\n"
        )
        pat = re.compile(
            r"@@ -\d+,\d+ \+\d+,\d+ @@ static int show_smaps_rollup\(struct seq_file \*m, void \*v\)\n"
            r".*?"
            r"(?=\n@@ |\ndiff --git |\Z)",
            re.S,
        )
        matches = [m for m in pat.finditer(src) if "Case 4 above" in m.group(0)]
        if len(matches) != 1:
            raise SystemExit(
                f"adapt_susfs_patch: task_mmu.c Case-4 hunk matched {len(matches)} times"
            )
        m = matches[0]
        src = src[: m.start()] + new_hunk + src[m.end() :]

    def adapt_task_mmu_fold() -> None:
        # fs/proc/task_mmu.c: show_map_vma() OPEN_REDIRECT block calls
        # __fold_filemap_fixup_entry(), a 16K "folding" helper that only exists
        # in newer GKI (6.6.143+).  6.6.30 handles 16K fixup VMAs by skipping
        # __VM_NO_COMPAT entries instead, so drop the fold call while keeping
        # VMA_PAD_START(vma) (defined in <linux/pgsize_migration.h>).
        rep(
            "@@ -404,9 +415,37 @@ show_map_vma(struct seq_file *m, struct vm_area_struct *vma)",
            "@@ -404,9 +415,36 @@ show_map_vma(struct seq_file *m, struct vm_area_struct *vma)",
            "task_mmu.c show_map_vma @@",
        )
        rep(
            f"+{TAB * 4}__fold_filemap_fixup_entry(&((struct proc_maps_private *)m->private)->iter, &end);\n",
            "",
            "task_mmu.c fold_filemap call",
        )

    if version == "6.6.30":
        adapt_base_c()
        adapt_namespace_c()
        adapt_memory_c()
        adapt_task_mmu_case4()
        adapt_task_mmu_fold()
    elif version == "6.6.66":
        adapt_base_c()
    else:
        sys.stderr.write(
            f"adapt_susfs_patch: unknown kernel version {version!r}; "
            f"leaving upstream patch unchanged (try_patch.sh will decide)\n"
        )

    return src


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("in_patch", help="upstream SUSFS patch")
    parser.add_argument(
        "out_patch", nargs="?", help="adapted patch output (default: stdout)"
    )
    parser.add_argument(
        "--kernel-version",
        default=os.environ.get("SOURCE_VERSION", "6.6.30"),
        help="target kernel version (6.6.30 or 6.6.66)",
    )
    args = parser.parse_args()

    with open(args.in_patch, encoding="utf-8", errors="replace") as handle:
        src = handle.read()
    out = rewrite(src, args.kernel_version)
    if args.out_patch:
        with open(args.out_patch, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(out)
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
