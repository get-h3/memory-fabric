# memory-fabric release readiness — sweep 2026-12-11-19-29-15 (pass-01)

Measured by tick `memory-fabric-releng-2026-12-11-19-29-15` (verify-only releng satellite).
Pass ordinal 1: no `/releng/memory-fabric/2026-12-11-19-29-15/` key family exists in
`duckbrain/namespaces/memory-fabric/event/2026-12/` at the time of this pass.

## Decision: NO-CUT

First publication: still zero tags and zero Release objects on the forge. The release is
owner-gated (RELEASE-001), and one mechanical gate (driver gate 1) still refuses from the
canonical checkout. Nothing was tagged, published, or deployed by this pass.

## Target identity

| item | value |
|---|---|
| product checkout | `/home/kara/memory-fabric-plugin` (git root, `rev-parse --show-toplevel` = itself) |
| release remote | `origin` = `git@github.com:get-h3/memory-fabric.git` (fetch + push) |
| forge | GitHub — `get-h3/memory-fabric` |
| default branch | `main` |
| candidate (this pass) | `387e2b767a6a4d4efaec613f9058276d4503cd24` |
| candidate == origin/main | yes — `git fetch --no-tags origin main` rc 0, `git status -sb` reports `## main...origin/main` with no ahead/behind |
| lane stand-in | `/home/kara/.hermes/stand-in/releng-lane/memory-fabric` (`.coding-hermes/board` symlink only) |

Previous certified candidate (sweep 2026-12-11-12-36-51): `f4d2c530070b571e288f3295f3b8918215123928`.

Product paths changed between the two candidates (4, all release-driver):
`scripts/release.sh`, `tests/test_release_driver.py`, `tests/test_release_driver_wave_exclusion.py`,
`docs/releases.md`. Everything else in `git diff --name-only f4d2c53 387e2b7` is
`.coding-hermes/` board + evidence bookkeeping.

## Version hygiene

| surface | value | line |
|---|---|---|
| `pyproject.toml` | 0.1.0 | 10 |
| `plugin.yaml` | 0.1.0 | 8 |
| `memory_fabric/__init__.py` | 0.1.0 | 48 |

All three agree. Standing release proposal remains v0.1.0 (owner decision, not derived).

## Publication channel

| probe | result |
|---|---|
| `git ls-remote --tags origin` | empty, rc 0 |
| `gh api repos/get-h3/memory-fabric/tags` | empty, rc 0 |
| `gh release list --repo get-h3/memory-fabric` | empty, rc 0 |

Zero tags, zero Release objects → FIRST publication. Both facts were cross-checked with
two independent probes (git transport and forge API) because a bare empty `ls-remote`
pattern can read as absence.

## Census (since the documented CHANGELOG anchor)

`python3 coding-hermes-releng/scripts/conventional-commit-census.py /home/kara/memory-fabric-plugin 942722b 387e2b767a6a4d4efaec613f9058276d4503cd24`

```
non_merge_total=226  feat=9  fix=33  chore=79  docs=19  test=9  ci=1  style=1
other_conventional=63  non_conventional=12  unrecognized_types: board=32 dogfood=27 releng=3 preserve=1
sum_check=226 (== total)   breaking_subjects=0   breaking_footers=0
bump_rule=minor (mechanical default; the tree is already stamped 0.1.0 and no release
exists, so the first-release version is an owner decision, not this rule)
```

Every one of the 12 non-conventional subjects is a board/evidence bookkeeping subject; none
touches a shipped path without a conventional twin except the MFP-0xx task rows already
covered by their `fix:`/`feat:` commits in the range.

## CI truth at the candidate (exact SHA)

Run `48818587357` — `memory-fabric CI`, success, created 2026-12-11T15:52:56Z:

| check-run id | job | status | conclusion | annotations |
|---|---|---|---|---|
| 150100930129 | lint-and-test (py3.12, dev extra) | completed | success | 1 warning (Node 20 deprecation) |
| 150100930561 | container (scripts/container_gate.sh) | completed | success | 1 warning (Node 20 deprecation) |
| 150102023494 | deploy-parity (bootstrap + negative control) | completed | success | 1 warning (Node 20 deprecation) |

All three annotations were read and classified: `annotation_level=warning`, Node.js 20
deprecation notices only — no failure-level annotation on any job.

### The gate-4 red of record is CLOSED at this tip

| run | sha | arm | result |
|---|---|---|---|
| 48762783346 | f4d2c53 | container → "Container gate (clean python:3.12-slim)" | failure |
| 48786764046 | 11c5309 | same job / same step | failure |
| 48787643704 | 76c1e79 | same job / same step (job 149992085328) | failure |
| 48816590566 | e698dd9 | same job / same step | success |
| 48818046548 | 5f78f2e | all three jobs | success |
| 48818587357 | 387e2b7 | all three jobs | success |

Three consecutive reds on one named arm, then three consecutive greens once the RELEASE-014
fix landed (d1ba878 "declare container-gate git skip instead of erroring"). The arm is closed
at the candidate, not merely absent.

## Release tooling (repository-owned, inventoried recursively)

| tool | role |
|---|---|
| `scripts/release.sh` | driver: gate 1 clean tree → gate 2 tag absent → gate 3 `uv build` outside the tree → gate 3b artifact inventory → gate 4 `scripts/container_gate.sh`; tag only when `RELEASE_DRY_RUN=0` |
| `scripts/container_gate.sh` | bare `python:3.12-slim` gate: full pytest + acceptance battery, read-only source mount |
| `scripts/check_deploy_parity.sh` | deploy-copy + served-surface verifier (read-only) |
| `scripts/sync_plugin_deploy.py` | documented deploy refresh (not run this pass) |
| `docs/releases.md` | release contract, version surfaces, artifact inventory, distribution posture, authorization policy |
| `CHANGELOG.md` | sole notes source; `## Unreleased (target v0.1.0)` |
| `.github/workflows/ci.yml` | `push` on `branches: [main]` **and** `tags: ['v*']`, `pull_request`, `workflow_dispatch`; jobs lint-and-test / container / deploy-parity |
| `tests/test_ci_tag_trigger.py` | pins the workflow triggers and the candidate version tag |

There is no goreleaser, no Dockerfile, no npm/pyproject publisher step, and no Release-object
job. The tag push is the publication action; a Release object does not exist yet and nothing
in the repository creates one.

## Driver probe — executed at the exact candidate

Isolated worktree `/home/kara/memory-fabric-releng-19-29-15`, scratch branch
`releng-probe-2026-12-11-19-29-15`, HEAD `387e2b7`, build output outside the tree
(`RELEASE_OUT_DIR=/home/kara/.hermes/cache/scratch/mf-release-19-29-15`), `RELEASE_DRY_RUN=1`:

```
release: version=0.1.0 tag=v0.1.0 dry_run=1
release: inventory OK: memory_fabric-0.1.0-py3-none-any.whl manifest=memory_fabric-0.1.0.data/data/plugin.yaml license=memory_fabric-0.1.0.dist-info/licenses/LICENSE
release: inventory OK: memory_fabric-0.1.0.tar.gz manifest=memory_fabric-0.1.0/plugin.yaml license=memory_fabric-0.1.0/LICENSE
EXIT_STATUS=0                     (container gate, editable install)
936 passed, 3 skipped in 76.74s   (full suite inside python:3.12-slim)
8 passed in 6.68s                 (protocol section-3 acceptance battery a-h)
DOCKER_EXIT_STATUS=0
CONTAINER_GATE_EXIT_STATUS=0
DRY-RUN OK                        (exit 0)
```

Gates 1, 2, 3, 3b and 4 all pass at the candidate. The 3 skips are the disclosed
container-gate git-absent skips (RELEASE-014 fix + RELEASE-015's companion guard), not
uncollected cases.

## Driver probe — canonical checkout

```
$ cd /home/kara/memory-fabric-plugin && RELEASE_DRY_RUN=1 ... bash scripts/release.sh
?? .memory-fabric.tags
release: working tree is dirty: commit, stash or remove the paths above before releasing
exit 2
```

Exactly one path refuses: `.memory-fabric.tags` (untracked, `git check-ignore -v` exits 1 —
not ignored). Its content is a scheduler lane nonce marker
(`project=memory-fabric-foreman`, `nonce=memory-fabric-foreman-2026-12-11-16-05-49`), written
by another lane's spawn. The driver's transient-class exclusion admits untracked
`.coding-hermes/evidence/` directories and `.coding-hermes/waves/*.json` but not this file, so
the documented cut path cannot be run from the canonical checkout. Filed as RELEASE-017.

The wave manifests that refused this gate last pass are now admitted — this run's only
refusal is the nonce marker, which verifies RELEASE-015's fix in the canonical checkout.

## Deployment staleness

`bash scripts/check_deploy_parity.sh` (read-only):

| leg | result |
|---|---|
| deploy copy vs checkout | `DEPLOY-PARITY OK: deploy copy matches this checkout` (21 files, 0 unequal) |
| served gateway surface | `SERVED-SURFACE FAIL` — advertised 10 tools, served 4; missing `fabric_reslice`, `fabric_remember`, `fabric_update`, `fabric_forget`, `fabric_recall`, `fabric_budget` |

The probe now sees two gateway processes (pid 1408255 "profile voice", pid 2312001 "default
api_server") and skips its age signal as ambiguous; the served census is the default
api_server pid 2312001. Remediation is the owner-gated gateway restart (MFP-066), unchanged —
RELEASE-012 stays blocked on that, not on file drift.

## GitReins

- No verdict carries the candidate `387e2b7` (`git grep -l <full-sha> refs/gitreins/history`
  exit 1; the same search over `e698dd9` returns a known hit, so the probe shape is controlled).
- Newest product-tip verdict `ce4cfcd8` grades `e698dd9b8d13dd2af348d36744f5e3350057a8c7`:
  `passed=false`, `pass_class=judged`, `tier2_skipped=false`, task `RELEASE-015`. Its criterion
  band reads pass while the second-opinion leg fails because the reviewer receives no diff —
  the engine class tracked by INT-GITREINS-002 (blocked, P1), not a product verdict.
- RELEASE-014 also carries three graded runs (55ffb248, 2d2bb1cc, 239b9c65) with the same
  shape.

So: no candidate-bound GitReins PASS exists, and the absence is engine-caused and already
rowed. This pass did not mint a new finding for it.

## Dogfood / QA

| store | newest | bound SHA | usable at candidate |
|---|---|---|---|
| `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-10-16-42-43/` | 2026-12-10 | HEAD `11394a1` | no — 220 commits behind, historical |
| `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-11-05-48-43/` | 2026-12-11 | none (no walk.md, uncommitted) | no — partial battery, unbound |
| `~/.hermes/qa/evidence/memory-fabric/qa-20261210T170631Z/` | 2026-12-10 | 11394a1 era | no — historical |

Candidate dogfood/QA coverage this pass: UNVERIFIED. No new battery was run by this
verify-only lane (a fresh battery is dispatchable work, not a measurement).

## Board census at pass time

Open rows: 11 blocked, 2 pending, 3 in_progress (16 total). Release-relevant:

| row | state | relationship to this pass |
|---|---|---|
| RELEASE-001 | blocked P0 | owner authorization + channel; still the binding decision |
| RELEASE-012 | blocked P1 | served-surface restart, owner-gated (MFP-066) |
| RELEASE-014 | in_progress P1 | product landed; its gate-4 red verified CLOSED at this tip |
| RELEASE-015 | in_progress P3 | product landed; wave-manifest class verified admitted |
| RELEASE-016 | pending P3 | CHANGELOG endpoint stale again — re-measured, still open |
| RELEASE-017 | new P2 (this pass) | canonical gate 1 refuses on the untracked nonce marker |
| RELEASE-018 | new P3 (this pass) | release contract has no Release-object/notes publication step |

## Gate order for the cut (from the driver itself, not from the previous pass's list)

1. **Gate 1 clean tree** — REFUSES today on `.memory-fabric.tags` (RELEASE-017). This is the
   first mechanical refusal and it is worker-closable.
2. **Gate 2 tag absent** — passes (`v0.1.0` does not exist).
3. **Gate 3 / 3b build + inventory** — pass.
4. **Gate 4 container gate** — passes (exit 0, 936 passed / 3 skipped).
5. **Owner authorization** — a POLICY gate the script does not enforce (docs/releases.md
   "Authorization"); RELEASE-001, and it now names a stale anchor (`11394a1`).
6. **Notes currency** — CHANGELOG endpoint `f0c3fd0` is 15 commits stale (RELEASE-016).
7. **Publication** — tag push triggers CI on `v*`; no Release object is created by anything in
   the repo (RELEASE-018), and RELEASE-001's own criteria requires `gh release view` output.

Owning the sequence matters: item 1 and item 6 are worker-executable today, item 5 is the
owner's, and item 7 needs a documented step before an authorized cut can produce a Release.

## What this pass did not do

No tag, no Release, no version bump, no product edit, no board status flip, no worker wave
(WAVE_BUDGET 2 unspent — this lane files findings; it does not dispatch). Deploy refresh not
run (file-level parity already OK; served surface is the owner-gated restart).
