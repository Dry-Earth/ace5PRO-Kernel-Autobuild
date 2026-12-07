#!/usr/bin/env bash
# Apply a unified diff to a kernel tree, reverting on any failure.
# Usage: try_patch.sh <kernel-dir> <patch-file> <feature-name>
#
# On failure it prints the rejected hunks ("Hunk #N FAILED") so a patch that
# does not apply can be adapted to the target tree without a local repro.
# Set PATCH_LOG=full to also dump the entire patch output.
set -uo pipefail

kernel="${1:?kernel dir required}"
patch_file="${2:?patch file required}"
name="${3:-patch}"

cd "${kernel}" || exit 1

if ! dry_run_log="$(patch -p1 --forward --dry-run < "${patch_file}" 2>&1)"; then
  echo "::warning::${name} patch does not apply to this tree; feature disabled"
  echo "::group::${name} dry-run rejected hunks"
  printf '%s\n' "${dry_run_log}" | grep -E 'FAILED|can.t find file|malformed patch|Assertion failed' || true
  echo "::endgroup::"
  if [ "${PATCH_LOG:-}" = "full" ]; then
    echo "::group::${name} full dry-run output"
    printf '%s\n' "${dry_run_log}"
    echo "::endgroup::"
  fi
  git checkout -- . 2>/dev/null || true
  git clean -fd 2>/dev/null || true
  exit 1
fi

if ! apply_log="$(patch -p1 --forward < "${patch_file}" 2>&1)"; then
  echo "::warning::${name} patch failed while applying; feature disabled"
  echo "::group::${name} apply failure output"
  printf '%s\n' "${apply_log}" | tail -n 60
  echo "::endgroup::"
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
