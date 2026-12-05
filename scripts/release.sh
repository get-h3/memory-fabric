#!/usr/bin/env bash
# Repository-native release contract (RELEASE-002).
#
# One entry point for cutting a memory-fabric release:
#   * refuses a dirty tree (tracked or untracked changes)
#   * refuses a tag that already exists
#   * builds the sdist + wheel OUTSIDE the tree
#   * runs the bare-container gate (scripts/container_gate.sh) and reports it
#
# Dry-run is the default posture for anything irreversible: the script always
# builds and gates, but only creates/pushes the tag when RELEASE_DRY_RUN=0.
#
# Environment:
#   RELEASE_DRY_RUN=1|0     default 1 (no tag, no push)
#   RELEASE_TAG=<tag>       default v<pyproject version>
#   RELEASE_OUT_DIR=<dir>   default a fresh mktemp dir
#   RELEASE_SKIP_CONTAINER_GATE=1  skip the container gate (disclosed; never faked)
set -euo pipefail

REPO_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd -- "$REPO_ROOT"

DRY_RUN=${RELEASE_DRY_RUN:-1}
VERSION=$(sed -n 's/^version = "\([^"]*\)".*/\1/p' pyproject.toml | head -1)
if [ -z "$VERSION" ]; then
  printf 'release: cannot read version from pyproject.toml\n' >&2
  exit 2
fi
TAG=${RELEASE_TAG:-v${VERSION}}
OUT_DIR=${RELEASE_OUT_DIR:-$(mktemp -d -t mf-release-XXXXXX)}

fail() { printf 'release: %s\n' "$*" >&2; exit 2; }

# --- 1. tree must be clean (tracked OR untracked) ---------------------------
dirty=$(git status --porcelain --untracked-files=normal)
if [ -n "$dirty" ]; then
  printf '%s\n' "$dirty" >&2
  fail "working tree is dirty: commit, stash or remove the paths above before releasing"
fi

# --- 2. tag must not exist yet ---------------------------------------------
if git rev-parse -q --verify "refs/tags/${TAG}" >/dev/null; then
  fail "tag ${TAG} already exists"
fi

printf 'release: version=%s tag=%s dry_run=%s out=%s\n' \
  "$VERSION" "$TAG" "$DRY_RUN" "$OUT_DIR"
mkdir -p -- "$OUT_DIR"

# --- 3. build artifacts outside the tree -----------------------------------
if command -v uv >/dev/null 2>&1; then
  uv build --out-dir "$OUT_DIR"
else
  python3 -m build --outdir "$OUT_DIR"
fi
printf 'release: artifacts:\n'
find "$OUT_DIR" -maxdepth 1 -type f \( -name '*.tar.gz' -o -name '*.whl' \) -printf '  %f\n' | sort

# --- 4. container gate -----------------------------------------------------
if [ "${RELEASE_SKIP_CONTAINER_GATE:-0}" = "1" ]; then
  printf 'CONTAINER_GATE_EXIT_STATUS=skipped\n'
else
  # Keep the gate log OUT of the tree so a second dry run is not "dirty".
  MFP_018_LOG_FILE="${OUT_DIR}/container_gate.log" bash scripts/container_gate.sh
  printf 'CONTAINER_GATE_EXIT_STATUS=0\n'
fi

if [ "$DRY_RUN" != "0" ]; then
  printf 'DRY-RUN OK\n'
  exit 0
fi

git tag -a "$TAG" -m "memory-fabric ${VERSION}"
printf 'release: created tag %s (push it explicitly: git push origin %s)\n' "$TAG" "$TAG"
