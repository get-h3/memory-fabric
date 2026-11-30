# MFP-018 evidence — Docker portability gate

All commands ran on `wt/MFP-018`; the clean-container gate mounts this checkout
read-only, copies it into `/work` inside the container, and bakes no image.
No host credential, host env var, or host file other than this source tree is
passed into the container.

## Baseline RED (clean export at 60170d6)

1. Git archive of `60170d6` into scratch, then a clean `python:3.12-slim`
   container with only a legacy ad hoc `pytest==8.4.2` install and the base
   full suite (the pre-MFP-018 test path). Recorded in
   `base-60170d6-legacy-red.log`:
   `126 failed, 282 passed, 3 skipped in 25.98s`; outer
   `BASELINE_LEGACY_EXIT_STATUS=1`. The failures are the undeclared runtime
   surface (YAML parser + optional Hermes integration tests) plus container/
   interpreter portability gaps.
2. The committed gate harness itself, copied only as harness into the base
   export, records the packaging failure in `base-60170d6-container-gate-red.log`:
   `ERROR: file:///work does not appear to be a Python project`; install
   `EXIT_STATUS=1`, docker `DOCKER_EXIT_STATUS=1`, gate
   `CONTAINER_GATE_EXIT_STATUS=1`.

## Final GREEN (gate exactly as committed)

`scripts/container_gate.sh` (log `final-container-suite-and-battery.log`
identical to the gate's rerunnable `container_gate.log`; it truncates/recreates
its log on every run): clean `python:3.12-slim`

```text
run python -m pip install -e '.[dev]'          EXIT_STATUS=0
run runuser -u mfpuser -- ... python -m pytest tests -q
                                               419 passed in 38.35s; EXIT_STATUS=0
run runuser -u mfpuser -- ...
python -m pytest tests/test_acceptance_battery.py -q
                                               8 passed in 6.74s; EXIT_STATUS=0
DOCKER_EXIT_STATUS=0
CONTAINER_GATE_EXIT_STATUS=0
```

`mfpuser` is the only reason the suite can run its `euid == 0`-gated filesystem
arm in a root image; the declared pip install itself is still root. This arm is
not acceptance weakening: it is the same suite command, and the container run
has zero skipped tests.

`noneditable-wheel-smoke.log` records a wheel build + fresh pip venv + import
smoke. It proves `memory_fabric/defaults/coding.yaml` is packaged:
`NONEDITABLE_SMOKE_OK version=0.1.0`.

The exact staged tree also passed GitReins' full Tier-1 guard:
`guard-final-PASS.log` (secrets, lint, tests, static analysis; exit 0).

## Packaging / test-path reconciliation

* `pyproject.toml`: `requires-python = ">=3.12,<3.13"`, explicit
  `memory_fabric*` discovery, `defaults/coding.yaml` package data, PEP 660
  editable dev install. Runtime `dependencies = []`: the runtime remains stdlib
  only. The dev extra pins `PyYAML==6.0.3`, `hermes-agent==0.19.0`,
  `pytest==8.4.2`, `ruff==0.17.5`. PyYAML is a test dependency for the
  fail-closed YAML seam; Hermes supplies the real provider ABC and real manifest
  parser so the container has no skipped integration tests. A direct
  commit-pinned Hermes source dependency was attempted and rejected because
  upstream deliberately blocks non-editable wheel builds (`RuntimeError:
  Building wheels or sdists for hermes-agent is not supported`).
* `tests/` is now a real package with explicit `tests.conftest` /
  `tests.acceptance_stub` imports. This gives pytest and mypy one module path
  and resolves the pre-existing duplicate-conftest ambiguity without suppressing
  test diagnostics.
* `tests/test_lint_baseline.py` deliberately carries forward the MFP-016
  prohibition's explanatory contract only as a superseded contract: packaging
  is now required, the marker test is positive for exactly `pyproject.toml`,
  and the Ruff select set and no-ignore/no-exclude rule are unchanged. The
  tracked-file scan falls back to a recursive scan when VCS is absent; a bare
  container has no `git` binary, and the fallback is the same contract, not an
  exemption.
* Ruff target is `py312` and matches the Python support line. Host
  `python3 -m pytest tests -q` = `419 passed` (no skips),
  `python3 -m ruff check .` = exit 0, `python3 -m ruff format --check .` = exit
  0.

## Static-analysis lane

Adding the packaging marker activated GitReins' static-analysis lane. The
pre-fix whole-tree mypy run recorded 61 diagnostics (the old MFP-016 baseline
was 56; test-path fixes expose two additional unpacking findings and my packaging
tests add imports). Actions, all committed:

* Fixed the concrete non-Hermes typing findings: dynamic HTTP stub attributes
  typed via an explicit subprocess server subclass, Optional responder call
  signatures, bytes-safe URL host formatting, typed overrides, exact
  narrowing guards at the `ProfileConfig`/`TagGrade` seams, and a local module
  resolver for `scripts/memory_fabric_watchdog.py`.
* Added a tests package and explicit test imports (above), which removes the
  duplicate-conftest class without per-test suppressions.
* Used three narrow pyright/mypy baselines, each documented in
  `pyproject.toml`: pyright keeps unresolved imports visible as warnings in any
  checker environment (its GitReins interpreter lacks pytest and optional
  Hermes, while the real runtime/container has them); mypy
  `ignore_missing_imports = true` only for the same optional Hermes modules;
  and mypy `disable_error_code = ["assignment"]` only for
  `memory_fabric.config`, whose documented stripped-install fallback sets the
  imported YAML module alias to None. There are no file exclusions, broad error
  suppressions, or test skips. Final
  `mypy --no-error-summary --explicit-package-bases .` exit status is 0 and
  `npx pyright --outputjson .` contains 0 diagnostics when run in the declared
  dev environment (the checker-env-only unresolved imports remain warnings by
  design).
