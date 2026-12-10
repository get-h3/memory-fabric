# memory-fabric release readiness — tick memory-fabric-releng-2026-12-10-16-57-07

Measured by tick `memory-fabric-releng-2026-12-10-16-57-07` (lane `memory-fabric-releng`,
satellite, verify-only), 2026-12-10 16:57–17:21 UTC. No development, no tag, no Release
object, no registry upload, no version edit, no deploy refresh.

## Identity

| item | value |
|---|---|
| product root | `/home/kara/memory-fabric-plugin` (real Git root) |
| lane stand-in CWD | `/home/kara/.hermes/stand-in/releng-lane/memory-fabric` (`.coding-hermes/board` → `/home/kara/memory-fabric-plugin/.coding-hermes/board`, re-read this pass; not a Git root by design) |
| release authority remote | `origin` = `git@github.com:get-h3/memory-fabric.git` (single remote; default branch `main` via `git ls-remote --symref`) |
| candidate | `11394a1216a4c5672729d327a93a7b879c287d2c` |
| candidate == origin/main | yes — `git fetch origin --tags --prune` exit 0; `git rev-parse HEAD` == `git rev-parse origin/main`; ahead/behind 0/0 |
| prior certified candidate | `95b5ccf46677f927adfa12b95b84a6a8eeb51d80` (tick `2026-12-09-18-20-18`) |
| tags | local 0 (`git tag` empty), remote 0 (`git ls-remote --tags origin` empty) |
| forge Releases | 0 (`gh release list --repo get-h3/memory-fabric` empty) → still a FIRST publication |

## Decision: NO-CUT

Carried product verdict, refreshed bindings. The product tree is byte-identical to the
certified candidate, so every SHA-bound product measurement carries; the tip advanced by
eight bookkeeping commits, so the binding is new even though the product is not.

Two classes hold the cut, in the release driver's own gate order read from
`scripts/release.sh` (gates: 1 clean tree → 2 tag absent → 3 build → 3b artifact inventory
→ 4 container gate; the script contains NO authorization check):

1. **Gate 1 — clean working tree** (`scripts/release.sh:37-42`) refuses first, from the
   canonical checkout, because `git status --porcelain` names two untracked paths. The
   product tree itself is clean; this is checkout residue — `DRIVER-ripg.md` (3664 bytes,
   sha256 `0bb357f9cdb1e3b41c81c765a74e685fe058cd1f31a1b9be19f5f252a1024df7`, unchanged
   since the prior pass) plus the live dogfood fire's in-progress evidence directory
   (transient). Filed as RELEASE-010 (P3); worker-fixable; this pass preserved both in place.
2. **Owner authorization (RELEASE-001, P0, blocked) — a POLICY gate, not a script gate.**
   `docs/releases.md:89-91` ("A release is cut only when the owner records an authorized
   version + SHA on the board") is not enforced by the driver, so a mechanically-green
   script run would tag without it. No owner record exists on the board (RELEASE-001
   `blocked_reason` still reads the 2026-12-02 text), in the board events, or in the lane's
   memory family. The row's `942722b` anchor is now **220 commits / 73 product paths** stale
   (excluding `.coding-hermes`, `.gitreins`, `docs`, `reports`), and its "Review by
   2026-12-09" date has passed — that stale binding is what this pass refreshed.

## Gates measured this pass

| gate | receipt | result |
|---|---|---|
| exact-SHA hosted CI at `11394a1` | run `48472846648` (`memory-fabric CI`), created 2026-12-10T04:33:28Z | **success** |
| — lint-and-test (py3.12, dev extra) | check-run `148901102838` | success |
| — container (`scripts/container_gate.sh`) | check-run `148901102391` | success |
| — deploy-parity (bootstrap + negative control) | check-run `148901651625` | success |
| release driver dry run | **carried** from tick `2026-12-09-18-20-18` at `95b5ccf`: DRY-RUN OK, exit 0, bare-container gate 0 (suite 900 passed, acceptance battery (a)–(h) 8 passed), artifact inventory OK | carried, not re-executed — product tree identical (`95b5ccf..11394a1` product paths 0) |
| version surfaces | `pyproject.toml:10` 0.1.0 = `plugin.yaml:8` 0.1.0 = `memory_fabric/__init__.py:48` 0.1.0 | agree |
| deployed-copy freshness | `scripts/sync_plugin_deploy.py --source /home/kara/memory-fabric-plugin` (read-only verify, run this pass) | `status: ok` — 21 files `same`, 0 `unequal`, 0 `missing_deploy_parts`, 0 `extras` |
| GitReins exact-candidate verdict | newest disk runs `.gitreins/history/2026-12-09/{95e43314,3b976479}` (MFP-071, `passed: true`, `pass_class: degraded`, graded `edbd481`) | **no candidate-bound verdict** — standing gap; no new judgment landed since the prior pass |
| tag-triggered CI | `.github/workflows/ci.yml:9-13` at the candidate — `push: branches: [main]`, `pull_request`, `workflow_dispatch` only | **no tag trigger** (RELEASE-009 premise re-verified live at the candidate) |
| board census | `tasks.jsonl` 102 lines / 102 unique ids / 0 duplicate ids; last-copy statuses: blocked 8 + complete 85 + pending 9 = 102 | partition reconciles to the unique-id count |
| open rows (17) | INT-GITREINS-002, MFH-013, MFP-017, MFP-036-R2, MFP-042, MFP-061, MFP-066, MFP-067, MFP-068, MFP-069, MFP-072, MFP-073, MFP-074, MFP-075, RELEASE-001, RELEASE-009, RELEASE-010 | no P1 row gates the artifact cut |

## Product delta and carry

`git diff --name-only 95b5ccf46677f927adfa12b95b84a6a8eeb51d80 11394a1216a4c5672729d327a93a7b879c287d2c`
→ **76 changed paths, 0 of them outside `.coding-hermes/`**. The eight commits in the range
(`86ce84d`, `5a43ab6`, `13537d2`, `d7d83ad`, `bcb9efa`, `9eab792`, `76c35dc`, `11394a1`) are
releng/board/dogfood bookkeeping. No product path changed, so no re-census and no new bump:
the first-release inventory published at tick `2026-12-09-18-20-18` (352 non-merge commits,
root `fc08035` excluded and stated; feat 22, fix 48, docs 20, test 10, chore 90, ci 1, other
conventional 133, non-conventional 28; 0 breaking markers) stands as the carried inventory.

Dogfood battery `memory-fabric-dogfood-2026-12-10-04-01-38` (committed at `76c35dc`, whose
parent is `9eab792`): `git diff --name-only 9eab792...11394a1` outside `.coding-hermes` → **0
paths**, so the battery is **BOUND-VIA-ANCESTOR** to the candidate; both SHAs retained. Its
concurrent sibling fire `memory-fabric-dogfood-2026-12-10-16-42-43` was still writing
evidence during this pass (files 11:58–12:04 local) and is therefore **not** usable as
release evidence — labelled in-flight, not counted.

## New material since the prior pass

Five non-terminal rows are new (all `pending`, filed by the dogfood lane at `76c35dc`):
MFP-036-R2 (P2, README `--memory-tags` silently starts a paid chat session), MFP-073 (P2,
preload seeder writes lane-slug namespaces outside read scope), MFP-072 / MFP-074 / MFP-075
(P3). None is a mechanical artifact blocker; all five are **fresh material for RELEASE-009's
mandatory Known-issues section**, which is now the binding reason that row cannot be
discharged from a stale changelog.

## Open items (live status read this pass)

| row | status | note |
|---|---|---|
| RELEASE-001 | blocked (P0) | owner must name version + SHA + channel in writing; anchor refreshed this pass to `11394a1`; the 2026-09/12-07/12-09 sweep notes are append-only history `foreman_note` already carries |
| RELEASE-009 | pending (P2) | changelog inventory stops at `942722b`; no tag trigger in the workflow at the candidate; Known-issues material now MFP-036-R2/072/073/074/075 |
| RELEASE-010 | pending (P3) | `DRIVER-ripg.md` still untracked with the same sha256; gate 1 still refuses from the canonical checkout |
| MFP-017 | blocked (P1) | bunker live-wire pilot, owner-gated, deferred to 2026-12-23 — not an artifact gate |
| MFP-061 | pending (P2) | bunker fresh-install battery, deferred to 2026-12-20 |
| MFP-066 | blocked (P2) | served-session (gateway in-memory snapshot) staleness — runtime freshness, not an artifact property; file-level deploy parity is `ok` this pass |
| INT-GITREINS-002 | pending | GR-208 citation-scope defect; owns the exact-candidate verdict gap |

## Churn observation (lane hygiene, not a product finding)

Three releng fires landed today on one unchanged product tree: `2026-12-10-04-02-17`
(candidate `9eab792`), `2026-12-10-10-43-55` (candidate `11394a1`), and this one
(`2026-12-10-16-57-07`, candidate `11394a1`). Both earlier fires minted a ledger key and
committed **no** artifact and **no** board carrier — the 10-43-55 record states so
explicitly ("No board update or new artifact; incomplete handoff"). Ticks for the lane
report `code_commits: 0` / `board_commits: 0`. The ROI signal is that stream, not the
measurement: the audit variables did not move between 10-43-55 and now (same tip, same CI
run, same blockers), so this pass's in-repo carrier exists only to discharge the stale
RELEASE-001 binding, not to restate a fresh measurement. Scheduler admission is owner-held
config; this observation is reported, not filed against the product board.

## Lineage

Family `/releng/memory-fabric/…`, namespace `memory-fabric`, domain `event`, partition
`event/2026-12/current.jsonl`. Enumerated this pass: 11 keys —
`2026-12-02-21-44-16/pass-02..05`, `2026-12-02-22-25-56/pass-01`, `2026-12-03-04-47-21/pass-01`,
`2026-12-09-18-20-18/pass-01` + `-delivery`, `2026-12-10-04-02-17/pass-01`,
`2026-12-10-10-43-55/pass-01` + `-delivery`. Prior in-repo carriers: `2026-12-07-18-34-33`
(commit `1f6883c`), `2026-12-09-18-20-18` (commit `86ce84d`, artifact + board `5a43ab6`).
This pass mints `2026-12-10-16-57-07/pass-01`.

## Correction — mid-pass tip advance (2026-12-10T17:27Z)

The tip moved twice AFTER the measurements above, in the shared canonical checkout, so the
candidate binding above is a measured-at value, not the current tip. Recorded here as a
dated correction rather than an amend, per the no-cut carry rule.

| step | SHA | when (UTC) | paths |
|---|---|---|---|
| measured candidate | `11394a1216a4c5672729d327a93a7b879c287d2c` | 2026-12-10T04:31:50Z (commit ts) | — |
| sibling dogfood fire `2026-12-10-16-42-43` committed + pushed | `e31ff8c75293d4c7448c4e3f561ed4593d34e6b9` | 2026-12-10T17:20:25Z | bookkeeping only |
| this pass's artifact carrier | `3f1e72bef2eb095d21897b8150d6d2e0bc0a3b38` | 2026-12-10T17:24:57Z | 2 evidence paths |

- `git diff --name-only 11394a1 3f1e72b` → **19 paths, 0 outside `.coding-hermes/`**
  (board `tasks.jsonl` + `events.jsonl` + `dogfood-log.md`, the 16-42-43 dogfood evidence,
  and this pass's artifact). Classified **bookkeeping-only**: the product verdict carries and
  no re-census is owed.
- Exact-SHA CI on the new tips, queried per SHA: `e31ff8c` run `48603386064` — **success**;
  `3f1e72b` run `48604240764` created 2026-12-10T17:26:50Z — **queued at write time,
  reported PENDING, not green**. The exact-SHA green receipt for the measured product
  candidate remains run `48472846648` at `11394a1`.
- Board re-census read from the committed tree at `3f1e72b` (not the working file):
  **104 lines / 104 unique ids / 0 duplicate ids**; last-copy statuses blocked 8 + complete
  85 + pending 11 = 104. The 19 non-terminal ids are the 17 above plus **MFP-076** and
  **MFP-077** (both P3, filed by that sibling fire): README bootstrap writes a hard-coded
  `raw_note` record id that no shipped L2 rule selects, and `fabric_mount`/`fabric_unmount`/
  `fabric_write` refusals carry no cause or remedy on an unscoped session. Same class as
  MFP-072/074/075: **Known-issues material for RELEASE-009, not mechanical cut blockers.**
- The in-flight dogfood evidence directory named as "transient" under RELEASE-010's gate-1
  reading was that same sibling fire; it is now committed at `e31ff8c`, so the canonical
  checkout's untracked set is back to `DRIVER-ripg.md` alone plus this pass's own artifact
  directory while it was being written.

## Mutations

None on the product, tag space, forge Releases, registry, version surfaces or the deploy
copy. Planned writes: this artifact + `SHA256SUMS` (own carrier commit), then one board
carrier commit appending notes to RELEASE-001 / RELEASE-009 / RELEASE-010, then the ledger
record, then delivery to the lane's `deliver` target. `WAVE_BUDGET 2` unspent — this lane
files rows and verifies; it does not dispatch workers.
