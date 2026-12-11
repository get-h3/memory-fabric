#!/usr/bin/env bash
# Repository-native release contract (RELEASE-002).
#
# One entry point for cutting a memory-fabric release:
#   * refuses a dirty tree except untracked transient evidence and wave manifests
#   * refuses a tag that already exists
#   * builds the sdist + wheel OUTSIDE the tree
#   * enforces the artifact inventory: plugin.yaml MUST be inside both
#     artifacts (RELEASE-008) and LICENSE MUST be inside both artifacts
#     (RELEASE-003)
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

# --- 1. tree must be clean except untracked transient evidence and waves -----
# NUL-delimited paths handle spaces, newlines, and Git's path quoting safely.
dirty=$(git status --porcelain -z --untracked-files=all | while IFS= read -r -d '' entry; do
  case "$entry" in
    '?? .coding-hermes/evidence/'* | '?? .coding-hermes/waves/'*.json) continue ;;
  esac
  printf '%s\n' "$entry"
  # In porcelain -z, renames/copies have a second NUL-delimited source path.
  if [[ ${entry:0:2} == *R* || ${entry:0:2} == *C* ]]; then
    IFS= read -r -d '' source
    printf '  from %s\n' "$source"
  fi
done)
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

# --- 3b. artifact inventory (RELEASE-008, RELEASE-003) -----------------------
# The Hermes plugin manifest MUST ship inside both artifacts, at the paths
# docs/releases.md documents. The MIT LICENSE MUST ship inside both artifacts
# too (RELEASE-003): the sdist carries it at the root and the wheel under
# dist-info/licenses per PEP 639.
WHEEL=$(find "$OUT_DIR" -maxdepth 1 -type f -name '*.whl' | head -1)
SDIST=$(find "$OUT_DIR" -maxdepth 1 -type f -name '*.tar.gz' | head -1)
if [ -z "$WHEEL" ] || [ -z "$SDIST" ]; then
  printf 'release: expected exactly one wheel and one sdist in %s\n' "$OUT_DIR" >&2
  exit 1
fi
python3 - "$WHEEL" "$SDIST" <<'PY'
import sys
import tarfile
import zipfile
from pathlib import Path

wheel, sdist = (Path(arg) for arg in sys.argv[1:3])
wheel_prefix = wheel.name.split("-py3-")[0]          # memory_fabric-<version>
sdist_prefix = sdist.name.removesuffix(".tar.gz")    # memory_fabric-<version>
wheel_manifest = f"{wheel_prefix}.data/data/plugin.yaml"
sdist_manifest = f"{sdist_prefix}/plugin.yaml"
wheel_license = f"{wheel_prefix}.dist-info/licenses/LICENSE"
sdist_license = f"{sdist_prefix}/LICENSE"

problems = []
with zipfile.ZipFile(wheel) as archive:
    if wheel_manifest not in archive.namelist():
        problems.append(f"wheel {wheel.name} omits {wheel_manifest}")
    if wheel_license not in archive.namelist():
        problems.append(f"wheel {wheel.name} omits {wheel_license}")
with tarfile.open(sdist) as archive:
    if sdist_manifest not in archive.getnames():
        problems.append(f"sdist {sdist.name} omits {sdist_manifest}")
    if sdist_license not in archive.getnames():
        problems.append(f"sdist {sdist.name} omits {sdist_license}")

if problems:
    for problem in problems:
        print(f"release: artifact inventory FAILED: {problem}", file=sys.stderr)
    sys.exit(1)
print(f"release: inventory OK: {wheel.name} manifest={wheel_manifest} license={wheel_license}")
print(f"release: inventory OK: {sdist.name} manifest={sdist_manifest} license={sdist_license}")
PY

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
