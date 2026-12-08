#!/usr/bin/env bash
# MFP-053: fail loudly when the served plugin deploy copy drifts from this checkout.
#
# Read-only verify (scripts/sync_plugin_deploy.py, no --apply) against
# ~/.hermes/plugins/memory-fabric by default. Exit 0 = parity (or an active
# escape-hatch marker), nonzero = drift or usage error.
#
# Escape hatch: a tracked `.deploy-parity-exception.json` at the repo root
# silences the check ONLY while its "until" date (ISO) is in the future. An
# expired or unparseable marker still runs the check (fail toward strict);
# deleting the marker re-enables the strict check — it cannot be silenced by
# deletion.
set -euo pipefail

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo_root=$(cd -- "${script_dir}/.." && pwd)
marker="${repo_root}/.deploy-parity-exception.json"
deploy_dir=""
served_surface=0

usage() {
    cat <<'EOF'
Usage: check_deploy_parity.sh [--deploy-dir DIR] [--served-surface]

Read-only deploy-parity verify: compares the Hermes plugin deploy copy
against this checkout via scripts/sync_plugin_deploy.py (verify mode).

  --deploy-dir DIR   verify DIR instead of ~/.hermes/plugins/memory-fabric
  --served-surface   also run scripts/check_served_surface.py (MFP-066) after
                     parity; auto-enabled on the default live run (no
                     --deploy-dir), skipped for throwaway --deploy-dir trees
  -h, --help         show this help

Exit 0 = parity (or an active .deploy-parity-exception.json marker);
nonzero = drift, verify failure, served-surface shortfall/indeterminate, or
usage error.
EOF
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --deploy-dir)
            [ "$#" -ge 2 ] || { echo "check_deploy_parity: --deploy-dir needs a value" >&2; exit 2; }
            deploy_dir=$2
            shift 2
            ;;
        -h | --help)
            usage
            exit 0
            ;;
        --served-surface)
            served_surface=1
            shift
            ;;
        *)
            echo "check_deploy_parity: unknown argument: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [ -f "${marker}" ]; then
    # stdout is exactly one word-prefixed line: "active ...", "expired ...",
    # or "corrupt ..."; exit 0 always — the caller branches on the word.
    marker_state=$(python3 - "${marker}" <<'PY' || true
import json
import sys
from datetime import datetime, timezone

try:
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
    until_raw = str(data["until"])
    until = datetime.fromisoformat(until_raw)
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)  # naive "until" dates are UTC
    if until > datetime.now(timezone.utc):
        print(f"active until={until_raw}")
    else:
        print(f"expired until={until_raw}")
except Exception as exc:
    print(f"corrupt: {exc}")
PY
)
    case "${marker_state}" in
        active*)
            echo "DEPLOY-PARITY SKIPPED: escape-hatch marker ${marker} is active (${marker_state#active }); delete the marker to re-enable the strict check"
            exit 0
            ;;
        *)
            echo "DEPLOY-PARITY NOTICE: marker ${marker} present but not active (${marker_state}) — running the strict check anyway" >&2
            ;;
    esac
fi

cmd=(python3 "${repo_root}/scripts/sync_plugin_deploy.py" --source "${repo_root}")
if [ -n "${deploy_dir}" ]; then
    cmd+=(--deploy-dir "${deploy_dir}")
fi

if ! report=$("${cmd[@]}"); then
    echo "DEPLOY-PARITY FAIL: verify exited nonzero (${cmd[*]})" >&2
    printf '%s\n' "${report}" >&2
    exit 1
fi

status=$(python3 -c 'import json, sys; print(json.load(sys.stdin)["status"])' <<<"${report}")
if [ "${status}" != "ok" ]; then
    echo "DEPLOY-PARITY FAIL: verify reported status=${status}" >&2
    printf '%s\n' "${report}" >&2
    exit 1
fi

echo "DEPLOY-PARITY OK: deploy copy matches this checkout (${cmd[*]})"

# MFP-066: file parity does NOT refresh an already-running gateway — the
# api_server snapshots the plugin tool surface at process start, so new
# provides_tools verbs stay unreachable until a restart. After the file-parity
# step, run the served-surface probe. Auto-enabled on the live default run;
# throwaway --deploy-dir trees (tests, CI) skip it because they have no
# gateway to census.
if [ "${served_surface}" -eq 1 ] || [ -z "${deploy_dir}" ]; then
    served_deploy="${deploy_dir:-${HOME}/.hermes/plugins/memory-fabric}"
    served_cmd=(python3 "${repo_root}/scripts/check_served_surface.py" --plugin-yaml "${served_deploy}/plugin.yaml")
    if served_report=$("${served_cmd[@]}"); then
        echo "SERVED-SURFACE OK: live gateway surface covers every advertised tool (${served_cmd[*]})"
    else
        served_rc=$?
        if [ "${served_rc}" -eq 1 ]; then
            echo "SERVED-SURFACE FAIL: live gateway serves a stale plugin-tool snapshot; missing tools are in the report above (${served_cmd[*]})" >&2
            printf '%s\n' "${served_report}" >&2
            exit 1
        fi
        # Exit 2 = indeterminate (census transport failed). Fail closed: never
        # reported as parity, never reported as a shortfall.
        if [ "${served_rc}" -eq 2 ]; then
            echo "SERVED-SURFACE INDETERMINATE (exit 2): census transport failed — treat as NOT verified (${served_cmd[*]})" >&2
        else
            echo "SERVED-SURFACE ERROR (exit ${served_rc}): probe usage/config failure (${served_cmd[*]})" >&2
        fi
        printf '%s\n' "${served_report}" >&2
        exit "${served_rc}"
    fi
fi
