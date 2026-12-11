# memory-fabric release readiness — tick memory-fabric-releng-2026-12-11-12-36-51

Measured by tick `memory-fabric-releng-2026-12-11-12-36-51` (lane `memory-fabric-releng`,
satellite, **verify-only**), 2026-12-11 12:36–12:52 UTC. No development, no tag, no Release
object, no registry upload, no version edit, no deploy write, no worker wave (WAVE_BUDGET=2 was
not spent: every finding below is a verify-only observation and a RELEASE-* row).

## Identity

| item | value |
|---|---|
| product root | `/home/kara/memory-fabric-plugin` (real Git root) |
| lane stand-in CWD | `/home/kara/.hermes/stand-in/releng-lane/memory-fabric` — `.coding-hermes/board` → `/home/kara/memory-fabric-plugin/.coding-hermes/board` (re-read this pass; not a Git root by design) |
| release authority remote | `origin` = `git@github.com:get-h3/memory-fabric.git` (single remote, no mirror) |
| default branch | `main` (`git ls-remote --symref origin HEAD` → `refs/heads/main`; `git fetch origin --tags` exit 0) |
| candidate / tip | `f4d2c530070b571e288f3295f3b8918215123928` |
| tip == origin/main | yes (`rev-list --left-right --count origin/main...HEAD` → `0 0`) |
| tags | local 0 (`git tag` empty), remote 0 (`git ls-remote --tags origin` empty) |
| forge Releases | 0 (`gh release list --repo get-h3/memory-fabric` empty) → still a **FIRST publication** |
| prior certified candidate | `7a2417fbb234d4c378ac4a7c0f97852dddba1706` (tick `2026-12-11-06-15-50`) |

## Decision: NO-CUT

The product tree MOVED since the prior certified candidate (6 commits, **3 product paths**), so
the carried verdict does not transfer and the product gates were re-executed at this tip. Both
mechanical release gates now fail, in the driver's own order (read from `scripts/release.sh`:
gate 1 clean tree → gate 2 tag absent → gate 3 build → gate 3b inventory → gate 4 bare-container;
the script contains **no authorization check**):

1. **Gate 4 — bare-container gate is RED at the tip, reproduced locally this pass.** The driver
   ran end-to-end in an isolated worktree at `f4d2c53` (dry-run posture, artifacts outside the
   tree): gate 1 passed, gate 2 passed, gate 3 build + 3b inventory passed, gate 4
   `scripts/container_gate.sh` **failed**, `DOCKER_EXIT_STATUS=1`,
   `CONTAINER_GATE_EXIT_STATUS=1` — `936 passed, 2 errors`, both errors
   `FileNotFoundError: [Errno 2] No such file or directory: 'git'` in
   `tests/test_release_driver.py::test_untracked_evidence_is_admitted_but_product_change_is_refused`
   and `::test_tracked_evidence_and_other_untracked_files_are_refused`. The clean
   `python:3.12-slim` image ships no `git` binary; those two tests and their fixture call bare
   `git` (`tests/test_release_driver.py:15-17`, `git init`/`add`/tag inside a temp repo), added
   by `d57d41a fix(release): RELEASE-013 …` (+98 lines to that test file). Hosted CI says the
   same thing at the same SHA (run **48762783346**, job `container
   (scripts/container_gate.sh)`, step `Container gate (clean python:3.12-slim)`): the other two
   jobs (`lint-and-test (py3.12, dev extra)`, `deploy-parity (bootstrap + negative control)`) are
   `success` — the red is container-arm-only. Filed **RELEASE-014**.
2. **Gate 1 — clean-tree check still refuses in the canonical checkout, on a NEW residue class.**
   The RELEASE-013 fix excludes only `?? .coding-hermes/evidence/*`; replicating the driver's
   exact filter (script lines 39-55) over the canonical `git status --porcelain -z
   --untracked-files=all` leaves one path:
   `?? .coding-hermes/waves/memory-fabric-foreman-2026-12-11-09-36-32.json` (untracked, and
   `git check-ignore -v` exits 1 — not ignored; sibling wave manifests ARE tracked, e.g.
   `.coding-hermes/waves/ripg-20261205-mfp043.json`). So a routine foreman wave manifest, not
   anyone's dirty product edit, is what refuses the cut. Filed **RELEASE-015**.
   `DRIVER-ripg.md` (RELEASE-010) stays gone and the dogfood evidence dir is now admitted — the
   RELEASE-013 remedy works for the class it named.
3. **Owner authorization (RELEASE-001, P0, blocked) — a POLICY gate, not a script gate.**
   `docs/releases.md` "Authorization" requires an authorized version + SHA recorded by the owner
   on the board. No such record exists; RELEASE-001 is still `blocked` with its 2026-12-02
   `blocked_reason` (anchor `11394a1`, now stale by this range). A mechanically green run would
   tag without it.
4. **RELEASE-011's notes artifact is stale again by one product commit.** The refresh at
   `1abc42c` states candidate range `942722b..f0c3fd0` = 211 non-merge / 9 `feat` / 29 `fix`;
   a live recompute of that exact range reproduces **211 / 9 / 29** exactly (the refresh was
   accurate at its endpoint), but `942722b..f4d2c53` is now **219 / 9 / 30** — the unlisted one
   is `d57d41a fix(release)`. Filed **RELEASE-016** (P3); it must be refreshed again after the
   gate-4 red is fixed, since that fix will move the endpoint once more.

## Gates measured this pass

### Driver dry run at the exact candidate (isolated worktree, artifacts outside the tree)

```
release: version=0.1.0 tag=v0.1.0 dry_run=1 out=<scratch>
release: inventory OK: memory_fabric-0.1.0-py3-none-any.whl manifest=memory_fabric-0.1.0.data/data/plugin.yaml license=memory_fabric-0.1.0.dist-info/licenses/LICENSE
release: inventory OK: memory_fabric-0.1.0.tar.gz manifest=memory_fabric-0.1.0/plugin.yaml license=memory_fabric-0.1.0/LICENSE
EXIT_STATUS=0                      (build)
EXIT_STATUS=0                      (inventory leg)
EXIT_STATUS=0                      (acceptance battery, pre-container)
=== FULL PYTEST SUITE === 936 passed, 2 errors in 78.71s
EXIT_STATUS=1
DOCKER_EXIT_STATUS=1
CONTAINER_GATE_EXIT_STATUS=1
DRIVER_EXIT=1
```

Artifacts re-derived independently from the built files (not from the script's own print):

| artifact | sha256 | members |
|---|---|---|
| `memory_fabric-0.1.0-py3-none-any.whl` | `86b5e842384ab0f1602735474e29fdde57f12c71df2b3018bd70be5f7ce99aa6` | 26; `plugin.yaml` + LICENSE present at documented paths |
| `memory_fabric-0.1.0.tar.gz` | `076f65ec56d2f201063cb2e89ab90556497033bacd93491497eb52c3e4abc9a2` | 93; `plugin.yaml` + LICENSE present at documented paths |

The worktree was clean before and after the run (`git status --porcelain` empty; the container
log was redirected outside the tree), so no artifact of this probe is left in the candidate.

### CI truth on the candidate (exact-SHA)

`gh api repos/get-h3/memory-fabric/commits/f4d2c53…/check-runs` → job ids 149906813549
(`lint-and-test`) **success**, 149907639119 (`deploy-parity`) **success**, 149906813136
(`container`) **failure** — run **48762783346** (push, 2026-12-11T10:21:00Z), step
`Container gate (clean python:3.12-slim)`, annotation `Process completed with exit code 1`.
Failing-arm identity is the step name plus the summary counters (`936 passed, 2 errors`), not the
run id alone. Contrast: run **48758914103** at `ffef831` (pre-`d57d41a`) is `success` with the
same container job — the red is introduced by `d57d41a`.

Per-SHA CI on `d57d41a` itself: **absent** (`gh api …/commits/d57d41a…/check-runs` returns no
check runs) and its sibling `ad275df` has `container` + `deploy-parity` **cancelled**
(concurrency supersede), `lint-and-test` success. Both `ad275df` and `f4d2c53` are bookkeeping-only
against `d57d41a` (`git diff --name-only d57d41a HEAD` = `.coding-hermes/board/events.jsonl`,
`.coding-hermes/board/tasks.jsonl`), so the hosted red at `f4d2c53` grades the `d57d41a` product
tree.

Last-20 cohort: 14 success, 2 failure, 4 cancelled. The two failures are `42b1149d`
(48703476309) and `e0b9279f` (48704107626), both pre-`d57d41a` and both closed by later
commits — they are not this arm. Cancelled runs are superseded pushes.

### Product delta since the prior certified candidate

`git diff --name-only 7a2417f HEAD` → 11 paths, **3 product**: `CHANGELOG.md`,
`scripts/release.sh`, `tests/test_release_driver.py` (the rest is `.coding-hermes/` board and
evidence bookkeeping plus `docs/releases.md`). Commits: `7a2417f` is the base; the range is 6
commits (`3244159`, `1abc42c`, `ffef831`, `d57d41a`, `ad275df`, `f4d2c53`). Because product paths
moved, the prior pass's dry-run receipt is **superseded, not carried**, and was re-executed above.

### Version hygiene

`pyproject.toml` `version = "0.1.0"` · `plugin.yaml` `version: 0.1.0` · `memory_fabric/__init__.py`
`__version__ = "0.1.0"` — all three surfaces agree. No bump is proposed by this pass (bumping is
the cut; the cut is not authorized).

### Conventional-commit census (whole history — no release exists)

Changelog-range census, both endpoints, so the RELEASE-011 refresh claim is checkable:

| range | non-merge | feat | fix | chore | docs | test | notes |
|---|---|---|---|---|---|---|---|
| `942722b..f0c3fd0` (as published) | 211 | 9 | 29 | 69 | 18 | — | reproduces the CHANGELOG numbers exactly |
| `942722b..f4d2c53` (live) | 219 | 9 | 30 | 75 | 19 | 9 | +8 commits, +1 `fix` (`d57d41a`) |

Zero BREAKING subjects and zero BREAKING footers in the range. Whole-history first-publication
bump remains `minor` (mechanical default; not a proposal to tag).

### GitReins verdicts (candidate binding)

No verdict exists at the tip: `git grep -l f4d2c53…  refs/gitreins/history` exits **1** with empty
output, and the positive control (`69b6f9e…`, a known-graded SHA) exits **0** and lists paths —
the absence is measured, not assumed.

Nearest verdicts (`.gitreins/history/2026-12-11/`), read from `verdict.json`:

| run dir | commit | passed | pass_class | note |
|---|---|---|---|---|
| `58f29614` | `d57d41a` | true | degraded | tier1 PASS; tier2 **INCOMPLETE** — one coverage item `ungraded` (a pytest case staging an untracked evidence dir). BOUND-VIA-ANCESTOR to the tip is provable: `git diff --name-only d57d41a HEAD` = board files only |
| `01b3a586` | `d57d41a` | true | degraded | same tree, same class |
| `f341c5c7`, `1fcb6250` | `1abc42c` | true | degraded | RELEASE-011 close; superseded by `d57d41a` on product paths |
| `5ed9026d`, `9f315c45` | `69b6f9e` | false | judged | pre-range, MFP-075 subject matter |

Carried as an evidence gap: **no exact-tip verdict, and no non-degraded verdict anywhere** — the
two `d57d41a` PASSes are degraded with an ungraded coverage item. Note also that the judge runs
on a host WITH `git`, so a green judge cannot see the container-arm red found above; the two
gates are independent and both must be read.

### Dogfood

Newest battery: `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-11-05-48-43/` — 23 probe
files, still **uncommitted**, still no `index.json`, so it binds to no HEAD and to no board row and
cannot be counted as coverage. No committed dogfood battery covers `f4d2c53`.

### Deploy staleness (live served copy)

`bash scripts/check_deploy_parity.sh` exits **1**, with the two legs now SPLIT (this is the
change since the prior pass):

- `DEPLOY-PARITY OK: deploy copy matches this checkout` — the file-level drift RELEASE-012 named
  (3 fixes behind, incl. the missing declaration-forging guard) is **resolved**; deploy copy
  matches the checkout.
- `SERVED-SURFACE FAIL` — the live gateway (pid 2312001, default api_server; a second profile
  gateway pid 1408255 = `voice`) still serves a stale plugin-tool snapshot: `advertised` 10 tools,
  `served` 4, `missing` = `fabric_reslice`, `fabric_remember`, `fabric_update`, `fabric_forget`,
  `fabric_recall`, `fabric_budget`; `status: shortfall`. Remediation is the `docs/deploy-parity.md`
  §8 gateway restart, which is OWNER-GATED (MFP-066).

So RELEASE-012's remaining leg is exactly the owner-gated restart; its file-drift criterion is met
and re-verified this pass.

### Open blockers carried (census this pass)

108 board rows: **95 complete, 10 blocked, 2 pending, 1 in_progress**. Open:
RELEASE-001 (P0 owner authorization) · RELEASE-012 (P1, blocked: served-surface restart, owner
gate) · RELEASE-014/015/016 (filed this pass) · MFP-017 (P1) · MFH-013 (P1) · MFP-078 (P1) ·
INT-GITREINS-002 (P1) · MFP-042/MFP-061 (P2 install-bunker) · MFP-066 (P2) · MFP-067/068/069 (P2
docs-vs-artifact) · MFP-075 (P3 in_progress, close blocked by INT-GITREINS-002).
`board.jsonl` header `ticks_total=49` (unchanged; no tick write this pass).

### Contention

`contention-census.sh /home/kara/memory-fabric-plugin` → no runner names the checkout (only this
session's own helper PIDs at `cwd=<repo>`), newest wave manifest
`memory-fabric-foreman-2026-12-11-09-36-32.json` names no worktree, no worker active. The
container-gate probe was the only heavy job and ran alone.

## Findings filed this pass

| row | priority | finding |
|---|---|---|
| RELEASE-014 | P1 | Container gate RED at `f4d2c53`: 2 `FileNotFoundError: 'git'` errors in the `tests/test_release_driver.py` cases added by `d57d41a`; blocks driver gate 4 and tag CI |
| RELEASE-015 | P3 | Gate 1 still refuses: the evidence-only exclusion does not cover untracked `.coding-hermes/waves/*.json` foreman wave manifests |
| RELEASE-016 | P3 | CHANGELOG candidate endpoint stale: `942722b..f4d2c53` is 219/9/30 vs the published 211/9/29; `d57d41a` unlisted |

## Rule-fired line

Verify-only lane: no tag, no Release object, no version edit, no deploy write, no worker wave
(WAVE_BUDGET=2 unused). The cut is held, in the driver's gate order, first by **gate 1** (untracked
wave manifest in the canonical checkout → RELEASE-015) and then by **gate 4** (container arm red at
the tip → RELEASE-014); the policy gate (RELEASE-001 owner authorization) refuses last and would
not be sufficient on its own this pass.
