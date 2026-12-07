#!/usr/bin/env python3
"""Keep struct net ABI-compatible when CONFIG_NF_TABLES is enabled.

With CONFIG_NF_TABLES, the stock kernel adds

    struct netns_nftables nft;

to struct net.  That shifts every field after it (gen, bpf, xfrm, ...), so
every exported symbol that takes struct net gets a new CRC and the official
vendor modules refuse to load.

All real nf_tables per-net state already lives in struct nftables_pernet and is
allocated through net_generic().  The only thing left in struct net is the
8-bit generation cursor.  Move that cursor into struct nftables_pernet and drop
the struct net member, so struct net stays byte-for-byte identical to the
official build.

Usage: python3 scripts/apply_nftables_netns_patch.py <kernel-tree>
"""

from __future__ import annotations

import pathlib
import sys

NETNS_BLOCK = """#if defined(CONFIG_NF_TABLES) || defined(CONFIG_NF_TABLES_MODULE)
\tstruct netns_nftables\tnft;
#endif
"""

# The per-net block ends with nft_pernet(). Older 6.6 trees (e.g. 6.6.30)
# have no nft_net_tstamp() helper, so anchor on the nft_pernet() definition
# instead of on whatever happens to follow it.
PERTNET_END = """static inline struct nftables_pernet *nft_pernet(const struct net *net)
{
\treturn net_generic(net, nf_tables_net_id);
}

"""

GEN_ANCHOR = "static inline unsigned int nft_gencursor_next(const struct net *net)\n"


def fail(message: str) -> None:
    print(f"::error::{message}", file=sys.stderr)
    raise SystemExit(1)


def replace_once(text: str, old: str, new: str, where: str) -> str:
    count = text.count(old)
    if count != 1:
        fail(f"{where}: expected exactly one match, found {count}")
    return text.replace(old, new)


def main() -> int:
    if len(sys.argv) != 2:
        fail("usage: apply_nftables_netns_patch.py <kernel-tree>")

    root = pathlib.Path(sys.argv[1])
    netns_path = root / "include/net/net_namespace.h"
    nft_path = root / "include/net/netfilter/nf_tables.h"
    api_path = root / "net/netfilter/nf_tables_api.c"
    core_path = root / "net/netfilter/nf_tables_core.c"

    for path in (netns_path, nft_path, api_path, core_path):
        if not path.is_file():
            fail(f"missing {path}")

    # 1. struct net must not gain struct netns_nftables.
    netns = netns_path.read_text(encoding="utf-8")
    if netns.count(NETNS_BLOCK) != 1:
        fail("include/net/net_namespace.h: nft member block not found")
    netns = netns.replace(NETNS_BLOCK, "")
    if "struct netns_nftables\tnft;" in netns:
        fail("include/net/net_namespace.h: nft member still present")
    netns_path.write_text(netns, encoding="utf-8", newline="\n")

    # 2. Move struct nftables_pernet + nft_pernet() above the gencursor helpers
    #    and store the generation cursor in the net_generic allocation.
    nft = nft_path.read_text(encoding="utf-8")

    start = nft.find("struct nftables_pernet {\n")
    if start < 0:
        fail("nf_tables.h: struct nftables_pernet not found")
    end = nft.find(PERTNET_END, start)
    if end < 0:
        fail("nf_tables.h: end of nftables_pernet block not found")
    end += len(PERTNET_END)
    block = nft[start:end]

    if "\tu8\t\t\tgencursor;" not in block:
        validate = "\tu8\t\t\tvalidate_state;\n"
        if block.count(validate) != 1:
            fail("nf_tables.h: validate_state field not found")
        block = block.replace(validate, validate + "\tu8\t\t\tgencursor;\n")

    nft = nft[:start] + nft[end:]
    nft = replace_once(nft, GEN_ANCHOR, block + GEN_ANCHOR, "nf_tables.h")

    if nft.count("struct nftables_pernet {") != 1:
        fail("nf_tables.h: struct nftables_pernet duplicated or lost")
    if nft.index("struct nftables_pernet {") > nft.index(GEN_ANCHOR):
        fail("nf_tables.h: struct nftables_pernet still below the gencursor helpers")

    nft = nft.replace("net->nft.gencursor", "nft_pernet(net)->gencursor")
    if nft.count("nft_pernet(net)->gencursor") != 2:
        fail("nf_tables.h: expected two gencursor accessors")
    if "net->nft" in nft:
        fail("nf_tables.h: net->nft reference left")
    nft_path.write_text(nft, encoding="utf-8", newline="\n")

    # 3. Commit path and packet path.
    api = api_path.read_text(encoding="utf-8")
    api = replace_once(
        api,
        "net->nft.gencursor = nft_gencursor_next(net);",
        "nft_pernet(net)->gencursor = nft_gencursor_next(net);",
        "nf_tables_api.c",
    )
    api_path.write_text(api, encoding="utf-8", newline="\n")

    core = core_path.read_text(encoding="utf-8")
    core = replace_once(
        core,
        "READ_ONCE(net->nft.gencursor)",
        "READ_ONCE(nft_pernet(net)->gencursor)",
        "nf_tables_core.c",
    )
    core_path.write_text(core, encoding="utf-8", newline="\n")

    print("nftables netns patch applied: struct net layout unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
