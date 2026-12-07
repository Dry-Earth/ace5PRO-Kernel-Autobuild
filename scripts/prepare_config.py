#!/usr/bin/env python3
"""Build the final .config from the official LineageOS config + our fragment.

The official config is extracted from the matching boot.img by CI, so it always
carries the right kernel version, BTF options and vendor Kconfig state.  We only
remove the LOCALVERSION lines and overlay the config fragments.
"""

from __future__ import annotations

import argparse
import re
import sys

SYMBOL_RE = re.compile(r"^(?:# )?(CONFIG_[A-Za-z0-9_]+)(?:=|\s+is not set$)")


def symbol(line: str) -> str | None:
    match = SYMBOL_RE.match(line.strip())
    return match.group(1) if match else None


def read_fragment(path: str) -> list[str]:
    lines: list[str] = []
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#") and not line.endswith(" is not set"):
                continue
            if symbol(line) is None:
                continue
            lines.append(line)
    return lines


def append_lsm(output: list[str], modules: list[str]) -> None:
    """Append module names to the CONFIG_LSM string, in place."""
    for i, line in enumerate(output):
        m = re.match(r'^CONFIG_LSM="([^"]*)"$', line)
        if m:
            existing = [x for x in m.group(1).split(",") if x]
            for mod in modules:
                if mod not in existing:
                    existing.append(mod)
            output[i] = 'CONFIG_LSM="' + ",".join(existing) + '"'
            return
    sys.stderr.write("prepare_config: CONFIG_LSM not found; --lsm-append ignored\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stock", required=True, help="config extracted from the official boot.img")
    parser.add_argument("--fragment", action="append", required=True,
                        help="config fragment (repeatable; later symbols win)")
    parser.add_argument("--localversion", required=True, help="value for CONFIG_LOCALVERSION")
    parser.add_argument("--out", default=".config")
    parser.add_argument("--lsm-append", action="append", default=[],
                        help="append module name(s) to CONFIG_LSM (repeatable)")
    args = parser.parse_args()

    with open(args.stock, encoding="utf-8", errors="replace") as handle:
        stock = handle.read().splitlines()

    fragments: list[str] = []
    for path in args.fragment:
        fragments.extend(read_fragment(path))

    # Later fragments override earlier ones by symbol.
    merged: dict[str, str] = {}
    for line in fragments:
        sym = symbol(line)
        if sym is not None:
            merged[sym] = line
    fragment = list(merged.values())
    fragment_symbols = set(merged)

    output: list[str] = []
    for line in stock:
        sym = symbol(line)
        if sym in ("CONFIG_LOCALVERSION", "CONFIG_LOCALVERSION_AUTO"):
            continue
        if sym and sym in fragment_symbols:
            continue
        output.append(line)

    output.append(f'CONFIG_LOCALVERSION="{args.localversion}"')
    output.append("# CONFIG_LOCALVERSION_AUTO is not set")
    output.extend(fragment)

    if args.lsm_append:
        append_lsm(output, args.lsm_append)

    with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(output).rstrip("\n") + "\n")

    print(
        f"wrote {args.out}: {len(output)} lines "
        f"({len(stock)} stock, {len(fragment)} fragment, localversion={args.localversion})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
