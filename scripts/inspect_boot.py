#!/usr/bin/env python3
"""Inspect an Android boot image without unpacking it.

The script reads the boot header, pulls out the raw kernel, extracts the
embedded kernel config (IKCONFIG) and reports the version string the running
kernel will use.  The result is written as JSON so later steps can decide which
kernel source tree to check out.

Supported: boot header v0-v4 (v3/v4 are the only ones that matter for GKI
devices).  The kernel must be stored uncompressed, which is the normal layout
for ARM64 GKI boot.img.  If a vendor compressed the kernel we fall back to
reporting only the header; the workflow can then use magiskboot.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path

BOOT_MAGIC = b"ANDROID!"
GZIP_MAGIC = b"\x1f\x8b\x08"


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def parse_header(data: bytes) -> dict:
    if len(data) < 48 or data[:8] != BOOT_MAGIC:
        raise SystemExit("not an Android boot image (missing ANDROID! magic)")

    header_version = u32(data, 40)
    if header_version >= 3:
        kernel_size = u32(data, 8)
        ramdisk_size = u32(data, 12)
        os_version = u32(data, 16)
        header_size = u32(data, 20)
        page_size = 4096
        cmdline_raw = data[44:44 + 1536]
    else:
        kernel_size = u32(data, 8)
        ramdisk_size = u32(data, 16)
        os_version = u32(data, 44)
        header_size = 0
        page_size = u32(data, 36)
        cmdline_raw = data[64:64 + 512] + data[608:608 + 1024]

    if page_size <= 0 or page_size & (page_size - 1):
        raise SystemExit(f"invalid boot page size: {page_size}")

    cmdline = cmdline_raw.split(b"\x00", 1)[0].decode("utf-8", "replace")
    if page_size + kernel_size > len(data):
        raise SystemExit(
            f"boot image is truncated: kernel {kernel_size} bytes at {page_size}, "
            f"file is {len(data)} bytes"
        )

    kernel = data[page_size:page_size + kernel_size]
    return {
        "header_version": header_version,
        "header_size": header_size,
        "page_size": page_size,
        "kernel_size": kernel_size,
        "ramdisk_size": ramdisk_size,
        "os_version": f"0x{os_version:08x}",
        "cmdline": cmdline,
        "kernel": kernel,
    }


def extract_ikconfig(kernel: bytes) -> tuple[str | None, str]:
    marker = kernel.find(b"IKCFG_ST")
    if marker < 0:
        return None, "IKCFG_ST marker not found (kernel may be compressed)"

    start = None
    for offset in range(marker + 8, min(marker + 72, len(kernel) - 2)):
        if kernel[offset:offset + 3] == GZIP_MAGIC:
            start = offset
            break
    if start is None:
        return None, "IKCFG_ST found but no gzip stream followed it"

    decompressor = zlib.decompressobj(31)
    try:
        raw = decompressor.decompress(kernel[start:]) + decompressor.flush()
    except zlib.error as exc:
        return None, f"cannot decompress IKCONFIG: {exc}"

    if not decompressor.eof:
        return None, "IKCONFIG gzip stream is truncated"
    text = raw.decode("utf-8", "replace")
    if "CONFIG_" not in text:
        return None, "decompressed IKCONFIG does not look like a kernel config"
    return text, ""


def config_value(text: str, name: str) -> str:
    match = re.search(rf'^{re.escape(name)}="(.*)"$', text, re.MULTILINE)
    if match:
        return match.group(1)
    match = re.search(rf"^{re.escape(name)}=(.*)$", text, re.MULTILINE)
    return match.group(1) if match else ""


def parse_release(release: str) -> dict:
    base = release.split("-", 1)[0]
    localversion = release[len(base):] if release.startswith(base) else ""
    git_match = re.search(r"(?:^|-)g([0-9a-f]{7,40})(?=-|$)", localversion)
    return {
        "release": release,
        "base_version": base,
        "localversion": localversion,
        "git_hash": git_match.group(1) if git_match else "",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--boot", required=True, help="path to boot.img")
    parser.add_argument("--out-dir", default=".")
    args = parser.parse_args()

    boot_path = Path(args.boot)
    data = boot_path.read_bytes()
    header = parse_header(data)
    kernel: bytes = header.pop("kernel")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "kernel").write_bytes(kernel)

    config_text, config_error = extract_ikconfig(kernel)
    config_file = ""
    if config_text is not None:
        config_file = str(out_dir / "stock.config")
        Path(config_file).write_text(config_text, encoding="utf-8", newline="\n")

    release_match = re.search(rb"Linux version (\S+)", kernel)
    release = release_match.group(1).decode("utf-8", "replace") if release_match else ""
    version = parse_release(release) if release else {
        "release": "",
        "base_version": "",
        "localversion": "",
        "git_hash": "",
    }

    clang = ""
    if config_text:
        cc_text = config_value(config_text, "CONFIG_CC_VERSION_TEXT")
        clang_match = re.search(r"based on (r\d+)", cc_text)
        if clang_match:
            clang = clang_match.group(1)

    meta = {
        "boot_file": str(boot_path),
        "boot_sha256": hashlib.sha256(data).hexdigest(),
        "boot_size": len(data),
        **header,
        **version,
        "clang": clang,
        "config_file": config_file,
        "config_error": config_error,
        "config_lines": config_text.count("\n") + 1 if config_text else 0,
    }
    # The kernel bytes themselves are not useful in the JSON summary.
    meta.pop("kernel", None)

    meta_path = out_dir / "boot-meta.json"
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))

    if not release:
        print("::error::could not find 'Linux version' in the kernel image", file=sys.stderr)
        return 1
    if config_text is None:
        print(f"::warning::{config_error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
