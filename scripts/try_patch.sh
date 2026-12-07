#!/usr/bin/env bash
# Apply a unified diff to a kernel tree, reverting on any failure.
# Usage: try_patch.sh <kernel-dir> <patch-file> <feature-name>
set -uo pipefail

kernel="${1:?kernel dir required}"
patch_file="${2:?patch file required}"
name="${3:-patch}"

cd "${kernel}" || exit 1

if ! patch -p1 --forward --dry-run < "${patch_file}" >/dev/null 2>&1; then
  echo "::warning::${name} patch does not apply to this tree; feature disabled"
  git checkout -- . 2>/dev/null || true
  git clean -fd 2>/dev/null || true
  exit 1
fi

if ! patch -p1 --forward < "${patch_file}"; then
  echo "::warning::${name} patch failed while applying; feature disabled"
  git checkout -- . 2>/dev/null || true
  git clean -fd 2>/dev/null || true
  exit 1
fi

if find . -name '*.rej' -print -quit | grep -q .; then
  echo "::warning::${name} patch left .rej files; feature disabled"
  git checkout -- . 2>/dev/null || true
  git clean -fd 2>/dev/null || true
  exit 1
fi

echo "${name} patch applied"
