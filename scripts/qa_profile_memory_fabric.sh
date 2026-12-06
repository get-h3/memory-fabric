#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

export BUNKER_QA_SERVER=bunker-mvp
# The harness sanity check recognizes .git directories, but linked worktrees
# have a .git file. Its explicit subdirectory override accepts the same root.
export BUNKER_QA_SUBDIR=.
export BUNKER_QA_EVIDENCE="$ROOT/.coding-hermes/evidence/release-qa-2026-12-02.jsonl"
# The harness embeds these strings in a single-quoted bash -c argument; do not
# use single quotes in the commands. uv installs its own managed CPython.
export BUNKER_QA_INSTALL_CMD='curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$HOME/.local/bin" sh && "$HOME/.local/bin/uv" python install 3.12 && "$HOME/.local/bin/uv" venv --python 3.12 --seed "$HOME/tools/memory-fabric-venv" && "$HOME/tools/memory-fabric-venv/bin/python" -m pip install -e ".[dev]"'
# The harness deletes the repo's .venv before its CI and chaos cells.
export BUNKER_QA_NATIVE_CMD='"$HOME/tools/memory-fabric-venv/bin/python" -m pytest -q'

mkdir -p "$(dirname "$BUNKER_QA_EVIDENCE")"
candidate_sha=$(git rev-parse HEAD)
set +e
bash ~/.hermes/scripts/bunker-qa.sh run "$ROOT"
rc=$?
set -e
# run() truncates the evidence at startup, so record the candidate afterwards.
printf '{"cell":"profile-manifest","status":"INFO","candidate_sha":"%s","python":"CPython 3.12","battery_exit":%d}\n' "$candidate_sha" "$rc" >> "$BUNKER_QA_EVIDENCE"
exit "$rc"
