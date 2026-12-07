#!/usr/bin/env python3
"""Adapt the susfs4ksu gki-android15-6.6 patch (v2.4.0) to OnePlusOSS 6.6.30.

The upstream SUSFS patch is rebased on android15-6.6.143, while the ColorOS 15
kernel for OnePlus Ace 5 Pro (hummer) is 6.6.30.  Four hunks no longer apply
because 6.6.30 differs from 6.6.143 in these exact spots:

  - fs/namespace.c:    no <trace/hooks/fs.h> include
  - fs/proc/base.c:    no <linux/dma-buf.h> include
  - mm/memory.c:       no <linux/zswap.h> include
  - fs/proc/task_mmu.c: show_smaps_rollup() "Case 4" has no braces and does
    not update last_vma_end

This script rewrites those four hunks in place, including the @@ line counts,
so the result applies cleanly with GNU patch (which tolerates fuzz) against a
6.6.30 tree.  Run it in CI before try_patch.sh:

    python3 scripts/adapt_susfs_patch.py <upstream.patch> <adapted.patch>
"""
from __future__ import annotations

import re
import sys

TAB = "\t"


def rewrite(src: str) -> str:
    def rep(old: str, new: str, name: str) -> None:
        nonlocal src
        n = src.count(old)
        if n != 1:
            raise SystemExit(f"adapt_susfs_patch: anchor '{name}' matched {n} times")
        src = src.replace(old, new)

    # 1) fs/namespace.c: drop the <trace/hooks/fs.h> context line 6.6.30 lacks,
    #    and shrink the hunk's old/new line counts by one.
    rep("@@ -32,12 +32,22 @@", "@@ -32,11 +32,21 @@", "namespace.c @@")
    rep(
        " #include <trace/hooks/blk.h>\n #include <trace/hooks/fs.h>\n",
        " #include <trace/hooks/blk.h>\n",
        "namespace.c trace/hooks/fs.h",
    )

    # 2) fs/proc/base.c: drop the <linux/dma-buf.h> context line 6.6.30 lacks.
    rep("@@ -101,6 +101,10 @@", "@@ -101,5 +101,9 @@", "base.c @@")
    rep(
        " #include <linux/cpufreq_times.h>\n #include <linux/dma-buf.h>\n",
        " #include <linux/cpufreq_times.h>\n",
        "base.c dma-buf.h",
    )

    # 4) mm/memory.c: drop the <linux/zswap.h> context line 6.6.30 lacks.
    rep("@@ -82,6 +82,9 @@", "@@ -82,5 +82,8 @@", "memory.c @@")
    rep(
        " #include <linux/sched/sysctl.h>\n #include <linux/zswap.h>\n",
        " #include <linux/sched/sysctl.h>\n",
        "memory.c zswap.h",
    )

    # 3) fs/proc/task_mmu.c: rewrite the show_smaps_rollup() "Case 4" hunk.
    #    6.6.30 keeps the block brace-less and does not update last_vma_end,
    #    so preserve that semantics while adding the SUSFS guard.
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

    # 5) fs/proc/task_mmu.c: show_map_vma() OPEN_REDIRECT block calls
    #    __fold_filemap_fixup_entry(), a 16K "folding" helper that only exists
    #    in newer GKI (6.6.143+).  6.6.30 handles 16K fixup VMAs by skipping
    #    __VM_NO_COMPAT entries instead, so drop the fold call while keeping
    #    VMA_PAD_START(vma) (defined in <linux/pgsize_migration.h>).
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

    return src


def main() -> int:
    if len(sys.argv) < 2:
        sys.stderr.write("usage: adapt_susfs_patch.py <in.patch> [out.patch]\n")
        return 2
    with open(sys.argv[1], encoding="utf-8", errors="replace") as handle:
        src = handle.read()
    out = rewrite(src)
    if len(sys.argv) >= 3:
        with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as handle:
            handle.write(out)
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
