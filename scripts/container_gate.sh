#!/usr/bin/env bash
# Reproducible MFP-018 gate: clean python:3.12-slim, declared dev install,
# full suite, then the protocol section-3 acceptance battery. No custom image,
# no host environment, and a read-only mount of this source tree only.
set -euo pipefail

SOURCE_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
LOG_FILE=${MFP_018_LOG_FILE:-"${SOURCE_ROOT}/docs/evidence/MFP-018/container_gate.log"}
mkdir -p -- "$(dirname -- "${LOG_FILE}")"
: >"${LOG_FILE}"
exec > >(tee -a "${LOG_FILE}") 2>&1

trap 'status=$?; printf "CONTAINER_GATE_EXIT_STATUS=%d\n" "${status}"' EXIT
printf 'SOURCE_ROOT=%s\n' "${SOURCE_ROOT}"
printf 'LOG_FILE=%s\n' "${LOG_FILE}"

CONTAINER_SCRIPT=$(cat <<'EOF'
run() {
    printf '+'
    printf ' %s' "$@"
    printf '\n'
    status=0
    "$@" || status=$?
    printf 'EXIT_STATUS=%s\n' "${status}"
    return "${status}"
}

run cp -a /source/. /work/
run python -m pip install -e '.[dev]'
run useradd --create-home --shell /bin/sh mfpuser
# The test user is why the root-only filesystem-mode battery arm also runs:
# pip remains a root install, pytest does not.
printf '=== FULL PYTEST SUITE ===\n'
run runuser -u mfpuser -- env HOME=/home/mfpuser python -m pytest tests -q
printf '=== PROTOCOL SECTION-3 ACCEPTANCE BATTERY (a)-(h) ===\n'
run runuser -u mfpuser -- env HOME=/home/mfpuser python -m pytest tests/test_acceptance_battery.py -q
EOF
)

status=0
printf '+ docker run --rm --volume <source>:/source:ro python:3.12-slim sh -eu -c <declared-gate>\n'
docker run --rm \
    --volume "${SOURCE_ROOT}:/source:ro" \
    --env HOME=/tmp/memory-fabric-home \
    --env PIP_DISABLE_PIP_VERSION_CHECK=1 \
    --env PYTHONDONTWRITEBYTECODE=1 \
    --workdir /work \
    python:3.12-slim \
    sh -eu -c "${CONTAINER_SCRIPT}" || status=$?
printf 'DOCKER_EXIT_STATUS=%d\n' "${status}"
exit "${status}"
