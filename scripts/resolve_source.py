#!/usr/bin/env python3
"""Resolve which kernel source repository/commit matches a boot image.

A boot.img embeds the kernel version (including the short git hash that the
vendor used) and the full kernel config, but it cannot contain the source tree
itself.  This script bridges that gap:

  1. --source-ref (manual override)
  2. the g<sha> embedded in the kernel release string, if that commit is
     reachable in the configured public repository
  3. source.pinned_ref from the device profile (stable and reproducible)
  4. source.auto_match: scan the configured branches and find the newest
     commit whose Makefile VERSION.PATCHLEVEL.SUBLEVEL matches the boot image

Every returned ref is expanded to a full 40-character commit id.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API_ROOT = "https://api.github.com"
USER_AGENT = "kernel-autobuild/1.0"


def token() -> str:
    return os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""


def request(url: str, raw: bool = False):
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token():
        headers["Authorization"] = f"Bearer {token()}"
    req = urllib.request.Request(url, headers=headers)
    last: Exception | None = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            return data if raw else json.loads(data)
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code < 500:
                raise
        except Exception as exc:  # noqa: BLE001 - retry transient transport errors
            last = exc
        if attempt < 3:
            time.sleep(2 * (attempt + 1))
    assert last is not None
    raise last


def api(path: str, raw: bool = False):
    return request(f"{API_ROOT}/{path.lstrip('/')}", raw=raw)


def try_api(path: str, raw: bool = False):
    try:
        return api(path, raw=raw)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 404, 422) or exc.code >= 500:
            return None
        raise


def makefile_version(repo: str, ref: str) -> str | None:
    data = try_api(f"repos/{repo}/contents/Makefile?ref={urllib.parse.quote(ref)}", raw=True)
    if not data:
        return None
    text = data.decode("utf-8", "replace")
    values = {}
    for key in ("VERSION", "PATCHLEVEL", "SUBLEVEL"):
        match = re.search(rf"^{key}\s*=\s*(\d+)", text, re.MULTILINE)
        if not match:
            return None
        values[key] = match.group(1)
    return f"{values['VERSION']}.{values['PATCHLEVEL']}.{values['SUBLEVEL']}"


def expand_commit(repo: str, ref: str) -> str | None:
    data = try_api(f"repos/{repo}/commits/{urllib.parse.quote(ref)}")
    if not data:
        return None
    sha = data.get("sha") or ""
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None


def auto_match(repo: str, profile: dict, target_version: str) -> tuple[str, str, str] | None:
    source = profile.get("source", {})
    filters = source.get("branch_filter") or []
    branches = api(f"repos/{repo}/branches?per_page=100")
    candidates = []
    for branch in branches:
        name = branch.get("name", "")
        if filters and not any(re.search(pattern, name) for pattern in filters):
            continue
        candidates.append((name, branch.get("commit", {}).get("sha", "")))

    # Prefer the profile's branch, then 15.x branches, then alphabetical.
    preferred = source.get("branch", "")

    def rank(item: tuple[str, str]):
        name = item[0]
        return (
            0 if name == preferred else 1,
            0 if "15." in name else 1,
            name,
        )

    candidates.sort(key=rank)

    for name, tip in candidates:
        version = makefile_version(repo, name)
        if version == target_version:
            return name, tip, "branch-tip"
        # The branch tip often moves past the device's ROM; walk back a little.
        commits = try_api(f"repos/{repo}/commits?sha={urllib.parse.quote(name)}&per_page=30")
        if not commits:
            continue
        for commit in commits:
            sha = commit.get("sha", "")
            if makefile_version(repo, sha) == target_version:
                return name, sha, "branch-history"
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--meta", required=True, help="boot-meta.json from inspect_boot.py")
    parser.add_argument("--profile", required=True, help="device profile JSON")
    parser.add_argument("--source-ref", default=os.environ.get("SOURCE_REF", ""))
    parser.add_argument("--out", default=os.environ.get("GITHUB_OUTPUT", ""))
    args = parser.parse_args()

    meta = json.loads(Path(args.meta).read_text(encoding="utf-8-sig"))
    profile = json.loads(Path(args.profile).read_text(encoding="utf-8-sig"))
    source = profile.get("source", {})
    repo = source.get("repo", "")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise SystemExit(f"profile has an invalid source.repo: {repo!r}")

    target_version = meta.get("base_version", "")
    if not re.fullmatch(r"\d+\.\d+\.\d+", target_version):
        raise SystemExit(f"boot meta has an invalid base_version: {target_version!r}")

    strategy = ""
    branch = ""
    ref = ""

    if args.source_ref.strip():
        ref = expand_commit(repo, args.source_ref.strip()) or ""
        if not ref:
            raise SystemExit(f"manual source ref {args.source_ref!r} is not in {repo}")
        strategy = "manual"

    if not ref and source.get("use_boot_commit", True) and meta.get("git_hash"):
        ref = expand_commit(repo, meta["git_hash"]) or ""
        if ref:
            strategy = f"boot-g{meta['git_hash'][:12]}"

    if not ref and source.get("pinned_ref"):
        ref = expand_commit(repo, source["pinned_ref"]) or ""
        if not ref:
            raise SystemExit(
                f"pinned_ref {source['pinned_ref']!r} is not reachable in {repo}"
            )
        strategy = "profile-pinned"

    if not ref and source.get("auto_match", True):
        matched = auto_match(repo, profile, target_version)
        if matched:
            branch, ref, kind = matched
            strategy = f"auto-{kind}"

    if not ref:
        raise SystemExit(
            f"cannot map kernel {meta.get('release', target_version)} to {repo}. "
            "Set source.pinned_ref in the profile or pass source_ref."
        )

    source_version = makefile_version(repo, ref)
    if source_version != target_version:
        raise SystemExit(
            f"source ref {ref} has Makefile version {source_version}, "
            f"but the boot image needs {target_version}"
        )

    values = {
        "source_repo": repo,
        "source_ref": ref,
        "source_branch": branch,
        "source_version": source_version,
        "source_strategy": strategy,
    }
    lines = [f"{key}={value}" for key, value in values.items()]
    text = "\n".join(lines)
    print(text)
    if args.out:
        with open(args.out, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
