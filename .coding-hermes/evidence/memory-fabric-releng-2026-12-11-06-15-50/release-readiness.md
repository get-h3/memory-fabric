# memory-fabric release readiness — tick memory-fabric-releng-2026-12-11-06-15-50

Measured by tick `memory-fabric-releng-2026-12-11-06-15-50` (lane `memory-fabric-releng`,
satellite, verify-only), 2026-12-11 06:15–06:25 UTC. No development, no tag, no Release
object, no registry upload, no version edit, no deploy refresh, no worker wave (WAVE_BUDGET=2
was not spent: every finding below is a verify-only observation).

## Identity

| item | value |
|---|---|
| product root | `/home/kara/memory-fabric-plugin` (real Git root) |
| lane stand-in CWD | `/home/kara/.hermes/stand-in/releng-lane/memory-fabric` — `.coding-hermes/board` → `/home/kara/memory-fabric-plugin/.coding-hermes/board` (symlink re-read this pass; not a Git root by design) |
| release authority remote | `origin` = `git@github.com:get-h3/memory-fabric.git` (single remote, no mirror) |
| default branch | `main` (`git fetch origin --tags` exit 0) |
| candidate | `7a2417fbb234d4c378ac4a7c0f97852dddba1706` |
| candidate == origin/main | yes — ahead/behind `0/0` |
| tags | local 0 (`git tag` empty), remote 0 (`git ls-remote --tags origin` empty) |
| forge Releases | 0 (`gh release list --repo get-h3/memory-fabric` empty) → still a **FIRST publication** |
| prior certified candidate | `11394a1216a4c5672729d327a93a7b879c287d2c` (tick `2026-12-10-16-57-07`), ancestor of tip: yes |

## Decision: NO-CUT

The product tree MOVED since the prior certified candidate, so the carried verdict does not
transfer. Delta `11394a1..7a2417f`: **26 commits, 11 of them product-path** (`memory_fabric/`,
`tests/`, `scripts/`, `plugin.yaml`, `pyproject.toml`, `.github/`), **18 product paths**
(excluding `.coding-hermes`, `.gitreins`, `docs`, `reports`). Three of the moved product files
are `memory_fabric/cli.py`, `memory_fabric/controller.py`, `memory_fabric/tag_arrival.py` —
exactly the files the deploy-parity verifier now reports as unequal (finding 3).

Gates are listed in the release driver's OWN order, read from `scripts/release.sh`
(gate 1 clean tree → gate 2 tag absent → gate 3 build → gate 3b artifact inventory → gate 4
bare-container gate; the script contains **no authorization check**):

1. **Gate 1 — clean tree refuses, re-confirmed live this pass.** Run from the canonical
   checkout, `scripts/release.sh` exits **2** printing
   `?? .coding-hermes/evidence/memory-fabric-dogfood-2026-12-11-05-48-43/` and
   `release: working tree is dirty: commit, stash or remove the paths above before releasing`.
   The product tree is clean; the single dirty path is a CONCURRENT lane's in-progress
   dogfood evidence directory (92K, written 2026-12-11 05:48 host-local / 10:48 UTC, uncommitted,
   named by no board row). `DRIVER-ripg.md` from RELEASE-010 is gone — that row's remedy landed.
   This is the second consecutive pass in which gate 1 refuses because of transient
   cross-lane evidence residue, so the durable remedy is a driver-side exclusion, not another
   one-off cleanup: filed **RELEASE-013**.
2. **Gates 3/3b/4 PASS at the exact candidate** — see the dry-run receipt below. They are not
   the binding constraint.
3. **Owner authorization (RELEASE-001, P0, blocked) — a POLICY gate, not a script gate.**
   `docs/releases.md` "Authorization" section requires an authorized version + SHA recorded by
   the owner on the board. No such record exists: RELEASE-001 is still `blocked` with its
   2026-12-02 `blocked_reason` (anchor `11394a1`, now 26 commits / 18 product paths stale), the
   board events carry no authorization, and the lane memory family carries none. A mechanically
   green run would tag without it — hence NO-CUT, stated as one unmet owner gate.

## Gates measured this pass

### Dry run at the exact candidate (isolated worktree, scratch branch posture)

Driver exercised from a detached worktree at `7a2417f` (outside the canonical checkout, so the
shared tree was not mutated), artifacts written outside the tree:

```
release: version=0.1.0 tag=v0.1.0 dry_run=1 out=<scratch>
release: inventory OK: memory_fabric-0.1.0-py3-none-any.whl manifest=memory_fabric-0.1.0.data/data/plugin.yaml license=memory_fabric-0.1.0.dist-info/licenses/LICENSE
release: inventory OK: memory_fabric-0.1.0.tar.gz manifest=memory_fabric-0.1.0/plugin.yaml license=memory_fabric-0.1.0/LICENSE
=== FULL PYTEST SUITE === 936 passed in 83.15s
=== PROTOCOL SECTION-3 ACCEPTANCE BATTERY (a)-(h) === 8 passed in 7.32s
DOCKER_EXIT_STATUS=0
CONTAINER_GATE_EXIT_STATUS=0
DRY-RUN OK
exit 0
```

Independently re-derived from the artifacts (not from the script's own print):

| artifact | sha256 | members |
|---|---|---|
| `memory_fabric-0.1.0-py3-none-any.whl` | `3903746fe81cd90d4778b494d81e94e943fd5e6caeee17b9e65dd44e322fc191` | 26 files; `plugin.yaml` and LICENSE present at the documented paths |
| `memory_fabric-0.1.0.tar.gz` | `fd8a6ffe8ca9a4298879f10043b9e56162424b63133c75e6b4a149bfb415c8e0` | 92 files; `plugin.yaml` and LICENSE present at the documented paths |

Prior pass's dry-run receipt is superseded, not carried: the product tree changed (18 product
paths), so the gate was re-executed at this candidate rather than quoted.

### CI truth on the candidate

Exact-SHA, `gh api repos/get-h3/memory-fabric/commits/7a2417f…/check-runs` → run
**48706893529** (push, 2026-12-11T03:35:10Z), all three jobs `success`:
`lint-and-test (py3.12, dev extra)`, `container (scripts/container_gate.sh)`,
`deploy-parity (bootstrap + negative control)`.

Last-20 cohort (`gh run list --limit 20`): 15 success, 2 failure, 3 cancelled. The two failures
are `42b1149d` (48703476309) and `e0b9279f` (48704107626); both were closed by the same-day
commits `e0b9279 style(preload): ruff-format` and `f0c3fd0 test(preload): isolate … CI green fix`,
and CI has been green on every push since. The 3 cancelled runs (`50a9b803`, `b13f89e2`,
`69b6f9ef`) were superseded pushes, not failures.

Hosted `deploy-parity` covers a **throwaway/bootstrapped deploy dir with a negative control**
(`.github/workflows/ci.yml:61-98`), so CI green says nothing about the LIVE deploy copy — see
finding 3.

### Version hygiene

`pyproject.toml` = `0.1.0`, `plugin.yaml` = `0.1.0`, `memory_fabric/__init__.py` `__version__` =
`0.1.0`. All three surfaces agree. No version bump is proposed by this pass (bumping is the
cut, and the cut is not authorized).

### Conventional-commit census (whole history — no release exists)

`conventional-commit-census.py <repo> fc080350 7a2417f` (root-to-tip; the root commit is the
base and is excluded, as the first-release census requires):

```
non_merge_total=386   feat=22  fix=56  docs=20  test=11  chore=100  ci=1  style=1
other_conventional=147  non_conventional=28  recognized_conventional=211  sum_check=386
unrecognized_types: board=83 dogfood=46 evidence=13 releng=3 preserve=1 wave=1
breaking_subjects=0 []  breaking_footers=0 []
bump_rule=minor
```

The helper's mechanical `minor` is a whole-history reading, correct for a first publication and
NOT a proposal to tag: zero BREAKING markers, 22 feat / 56 fix subjects. Judged by changed
paths, the bookkeeping majority (`board=`, `dogfood=`, `evidence=`, `releng=`, `wave=`) ships
no product behaviour.

### GitReins verdicts (candidate binding)

No verdict exists at the candidate SHA: `git grep -l 7a2417fbb234d4c378ac4a7c0f97852dddba1706
refs/gitreins/history` exits **1** with empty output, and the positive control
(`69b6f9ef…`, a known-graded SHA) exits 0 and lists paths — the absence is measured, not
assumed. Nearest verdicts (`.gitreins/history/2026-12-11/`):

| run dir | commit | passed | pass_class | note |
|---|---|---|---|---|
| `27a0f3c6` | `dfa9d9b` | true | degraded | tier-1 PASS; 2 product paths of delta to tip (`scripts/preload_projects.py`, `tests/test_preload_commit_key_refusal.py`) → **not** candidate-bound; historical |
| `5ed9026d`, `9f315c45` | `69b6f9e` | false | judged | tier-2 items `unclassified` on `scripts/preload_projects.py` and the MFP-075 test; `verdict capped at needs_review by 4 unhandled finding(s)`; overall FAIL |

The two FAILs sit on MFP-075's subject matter and are the observable face of INT-GITREINS-002
(gitreins 0.23 evaluator downgrades/caps out-of-diff citations). Recorded as a standing
evidence gap: **no exact-candidate PASS exists**, and the degraded PASS at `dfa9d9b` cannot be
carried over the changed product paths.

### Dogfood

Newest battery: `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-11-05-48-43/` — 24 probe
files (watchdog/config/refusal/receipt/status legs), **uncommitted** and carrying no
`index.json`, so it binds to no HEAD and to no board row; it cannot be counted as coverage and
it is simultaneously the gate-1 dirty path (finding 1 / RELEASE-013). No committed dogfood
battery covers `7a2417f`.

### Deploy staleness (live served copy)

`bash scripts/check_deploy_parity.sh` exits **1** — `"status": "mismatch"`,
`"unequal": ["memory_fabric/cli.py", "memory_fabric/controller.py", "memory_fabric/tag_arrival.py"]`,
21 files compared, 0 missing, 0 extras. Content read from `~/.hermes/plugins/memory-fabric/`:

- `cli.py` — deploy copy predates `50a9b80 fix(ux): empty --config-root no longer claims
  file-config-root provenance (MFP-072)`; deployed file still strands `self.source` at
  `manifest-defaults` semantics and lacks the 5-line provenance block.
- `controller.py` — deploy copy still interpolates `{grade!r}` raw instead of the
  `'<invalid>'` redaction added on main (credential-bearing invalid input reaches the message).
- `tag_arrival.py` — deploy copy **lacks the `537407d fix: prevent declaration files forging
  channel identity` guard entirely** (the 6-line filter that strips `chat_id`/`thread_id` from
  worktree declarations before grading). Live code therefore still accepts a writable
  declaration file as chat/thread credential material.

Deploy mtimes 2026-12-05/12-06 confirm a copy older than the three fixes. Filed **RELEASE-012**.

### Open blockers carried (unchanged this pass)

RELEASE-001 (P0, owner authorization, blocked) · MFP-078 (P1, blocked) · MFP-075 (P3,
in_progress, close blocked by INT-GITREINS-002) · INT-GITREINS-002 (P1, pending) · MFP-066
(P2, blocked, owner-gated served-session proof) · MFP-017 / MFP-042 / MFP-067 / MFP-068 /
MFP-069 (blocked) · MFP-061 (P2, pending). Board census: 105 rows — 93 complete, 9 blocked,
2 pending, 1 in_progress. `board.jsonl` header `ticks_total=49`.

## Findings filed this pass

| row | priority | finding |
|---|---|---|
| RELEASE-013 | P3 | Gate 1 refuses on transient cross-lane untracked evidence dirs (second consecutive pass) — driver-side exclusion owed |
| RELEASE-012 | P1 | Live deploy copy is 3 fixes behind `7a2417f`, incl. the missing declaration-forging guard |
| RELEASE-011 | P2 | CHANGELOG candidate endpoint `537407d` is 10 product commits and 5 fix-class subjects stale; no "Known issues" section for the notes artifact |

## Rule-fired line

Verify-only lane: no tag, no Release object, no version edit, no deploy write, no worker wave.
Findings filed as RELEASE-* rows; the cut stays held by the owner authorization gate (P0) plus
the three filed rows, in the driver's gate order — gate 1 (dirty tree) is the first mechanical
refusal, gates 3/3b/4 pass at the candidate, and the policy gate refuses last.

Artifact digest: see the ledger record and the board row notes for the committed sha256.
