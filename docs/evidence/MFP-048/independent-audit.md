# MFP-048 independent audit

Audit of `/home/kara/memory-fabric-plugin` at initial HEAD `cdcc448d8379c7ed65f8005847f23fcb816e8776`; daemon `http://127.0.0.1:3000`. No daemon restart, config change, token creation/revocation, board edit, staging or commit was performed. Credentials are [REDACTED]. The requested pilot run itself writes live control records and regenerated its tracked JSON report; the dry-run seeder did not write to DuckBrain. Scratch helper scripts and one-row scratch registry databases were used as explicitly permitted by the brief.

## Verdict table

| Item | Verdict | One-line evidence |
|---|---|---|
| 1. Commit containment | FAIL | 12 named rows have existing ancestor hashes and all extracted explicit repo paths exist in those trees; MFP-047 is pending and has no commit_hash; MFH-006 appears twice. |
| 2. Suite truth | PASS | 840 passed in 60.61s; measured wall 61.06s; matches the commit's 840 claim. |
| 3. Battery reproducibility | FAIL | 5 lanes each report 8/8 checks green, but budget enforcement, actual prefetch recall, and inspection of mount content are not established by those checks. |
| 4. Seeder reproducibility | PASS | chd: 4 planned/4 duplicates/1 refusal; auger: 4/4/0; both match live read-only duplicate census and original manifest context. |
| 5. Evidence honesty | FAIL | Stale current report hash, unsupported enforcement labels, and scheduler-time claims; live-rollout.md changed concurrently during the audit. |
| 6a. MFH-005 route claim | FAIL | With chd read token, POST binding with namespace and missing identity returns 422 BINDING_IDENTITY_REQUIRED, not 404 ROUTE_NOT_FOUND. |
| 6b. MFH-006 identity refusal | PASS | Scoped POST binding without project/grade using chd writer token returned 422 BINDING_IDENTITY_REQUIRED. |

## 1. Containment details

Checked every physical row occurrence; `git cat-file -e <hash>^{commit}`, `git merge-base --is-ancestor <hash> HEAD`, and `git cat-file -e <hash>:<path>` for literal repo paths in row worker_summary, foreman_note, acceptance_criteria and deliverables. Path presence proves tree containment, not that the commit changed the file or that the implementation meets the row's functional contract. Paths in generic prose, non-repository paths and unlisted implied files cannot be proven by this literal-path method. The complete board contains 13 requested IDs but 14 physical occurrences because MFH-006 is duplicated.

| Row | commit_hash | exists / ancestor | Explicit paths checked at that tree |
|---|---|---|---|
| MFH-005 | fc122e5708298a9f0bd728cabdc5f7b2d8b54069 | yes / yes | docs/evidence/MFH-003/live-isolation.md; docs/evidence/MFH-003/battery-2026-12-06T111510Z.json |
| MFH-006 (both rows) | 974ee788b8eba4d022e05d5a175ec15400ce3eb5 | yes / yes | docs/evidence/MFH-004/recall-flip.md; scripts/probe_binding_identity.py |
| MFH-008 | 925f569955568107fbfae964004edc9144651c51 | yes / yes | docs/evidence/MFH-004/recall-flip.md; docs/evidence/MFH-004/mfh008-wire-gaps.md |
| MFH-009 | b1e74e0c3c78c0d75a1df9b2c9955a334fc0364d | yes / yes | scripts/probe_live_wire.py; tests/test_probe_live_wire.py |
| MFH-010 | 29ec06ac465e169d670856f9796a658e2a6fd14b | yes / yes | docs/evidence/MFH-010/live-wire.md; scripts/probe_live_wire.py; tests/test_t0_initialize.py |
| MFH-011 | 5e956d3290a8f835bbf79ae1f8c51f271c0534bb | yes / yes | scripts/probe_lane_scope.py |
| MFP-041 | 2e85708a435c699c7c179aa3dd56f27f28628724 | yes / yes | memory_fabric/cli.py; memory_fabric/config.py; memory_fabric/controller.py; memory_fabric/defaults/coding.yaml; scripts/sync_plugin_deploy.py |
| MFP-043 | abcbb13b8fee0ba4abd2c38000ddb0833fac137b | yes / yes | docs/full-memory-system.md |
| MFP-044 | 9ad4f8530eb48e310f0f061edef1a3a73a1ad8a5 | yes / yes | docs/evidence/MFP-044/; docs/preload-taxonomy.md; memory_fabric/controller.py; memory_fabric/record_contract.py; scripts/preload_projects.py; tests/test_preload_projects.py |
| MFP-045 | bcb0a95417ae73a04fde79325437e91700c901be | yes / yes | No explicit repo paths in examined row fields; file-level claim unverified. |
| MFP-046 | 5e956d3290a8f835bbf79ae1f8c51f271c0534bb | yes / yes | No explicit repo paths in examined row fields; file-level claim unverified. |
| MFP-047 | missing | no / unverified | Board row is pending, not closed; commit-message association with cdcc448 does not supply the missing row hash. |
| RELEASE-007 | 2e85708a435c699c7c179aa3dd56f27f28628724 | yes / yes | memory_fabric/config.py; memory_fabric/controller.py; memory_fabric/defaults/coding.yaml; tests/test_project_aliases.py; scripts/sync_plugin_deploy.py |

No checked explicit paths were absent. `.coding-hermes/board/tasks.jsonl:26` and `:76` are both MFH-006 with the same hash; MFP-047 is at line 67. The board's status and row hashes are observations, not accepted proof of implementation.

## 2. Suite

`.venv/bin/python -m pytest -q`: exit 0; `840 passed in 60.61s (0:01:00)`; `/usr/bin/time -p`: real 61.06s, user 17.19s, sys 2.49s. The MFP-047 commit message claims 840, so the difference is 0. `PYTHONDONTWRITEBYTECODE=1` and `PYTEST_ADDOPTS='-p no:cacheprovider'` were set to avoid incidental product-tree cache writes.

## 3. Fresh live battery

Exit 0, wall 6.25s. All 40 reported check booleans were true. Each lane had 2 mounts and both had nonzero content_chars. Every lane returned CRUD `[201, 200, 200, 200, 410]`; cross write `403 FORBIDDEN`, reason `namespace_scope`, target-token residue GET 404; reported hygiene `[]`, foreign marks `[]`. The source evaluates those last two over provider prefetch text plus a fixed control string, not independently over every mounted byte.

| Lane | content_chars per mount | served_chars per mount | search HTTP / hits | prefetch contained keyword | reported checks |
|---|---|---|---|---|---|
| memory-fabric | 1939, 2184 | 1200, 1200 | 200 / 1 | false | 8/8 |
| code-factory | 1859, 2146 | 1200, 1200 | 200 / 1 | false | 8/8 |
| chd | 1639, 1074 | 1200, 1074 | 200 / 1 | false | 8/8 |
| eduos | 1839, 2285 | 1200, 1200 | 200 / 1 | false | 8/8 |
| auger | 1699, 2145 | 1200, 1200 | 200 / 1 | false | 8/8 |

Each budget response reported `enforced: true`, `usage_source: none`, project `used_bytes: 0`, `hard_bytes: 4194304`, `soft_bytes: 1048576`, and per-record `cap_bytes: 65536`. The battery sets `enforced` merely from tool success and a dict response (`scripts/pilot_rollout.py:222-232`); it does not attempt an over-budget write. Thus actual enforcement is UNVERIFIED despite the green check. Likewise recall is a separate search endpoint (`:206-216`), not proof that the session prefetch returned the hit, and isolation checks `text` (`:340-343`), not all `m.content`. No claim of complete mount-text isolation or session recall follows from these observations. Cross-write 403 is a server-wire refusal, not zero wire I/O as demanded by MFP-047 AC5.

The pilot creates/tombstones one control record per lane and may append multiple history rows and receipts; this audit did not remove them. It regenerates `docs/evidence/MFP-047/pilot-report.json` and leaves that rewrite uncommitted.

## 4. Dry-run seeder and historical manifests

One-row SQLite registry copies were made in scratch from scheduler.db, setting enabled=1 in the copies only so discovery includes the target (auger's real DB row was 0). Both dry-run commands supplied the respective writer token by file and performed GET duplicate checks. They exited 0, with zero denylist findings, excluded projects, creates or revisions:

| Lane | planned | duplicate GET matches | refusals | existing apply manifest |
|---|---|---|---|---|
| chd-foreman | 4 | 4 | 1: RELEASE-002 completed row without a commit | mode apply, created 0, duplicates 4, revised 0, planned 4, refusals 1 |
| auger-foreman | 4 | 4 | 0 | mode apply, created 4, duplicates 0, revised 0, planned 4, refusals 0 |

The manifests are `/home/kara/.hermes/cache/scratch/mfp047-man-chd-foreman.json` and `/home/kara/.hermes/cache/scratch/mfp047-man-auger-foreman.json`. The auger manifest records the original create, not a rerun. Current live GET census shows 4 matching source hashes and `scripts/preload_projects.py:853-881` takes the duplicate branch for each; this supports expected idempotence without claiming an apply was run now. `live-rollout.md` does not give chd/auger planned/refusal counts, so there is no numerical table there to compare. CHD had 26 completed rows and auger 312 in this dry-run census.

## 5. Evidence honesty and concurrent edits

The committed report bytes, obtained by `git show HEAD:docs/evidence/MFP-047/pilot-report.json`, hash to `f2f5844f357bb60a9add4621d4a5f47779e30c77ca66da871f44cb40db0c2557`, matching `live-rollout.md:4`. The requested fresh battery rewrote the worktree report; its current hash at measurement was `91c4ff07f89cebe53bc69d5d45a22e8374694144422f73b559c5490a1b8a233d`, so that line no longer identifies the current worktree file. The old table and session IDs remain historical, not the fresh run.

At first read, live-rollout.md said all five fleet.toml lanes were disabled and correctly disclaimed scheduler spawns. During this audit another actor modified that file; `git diff -- docs/evidence/MFP-047/live-rollout.md` showed a replacement claiming separate scheduler timestamps at lines 102-110. I did not write that change. The revised text distinguishes battery sessions from scheduler ticks, but these other tick timestamps do not prove scheduler spawn times for the pilot sessions. Also its claim that `generated_at` plus the session suffix gives each session spawn time is imprecise: `scripts/pilot_rollout.py:138-140,415-416` makes per-session IDs at probe start and generated_at after the loop. The text discloses six labelled `MFP-047` lesson rows per lane at lines 123-126; independently counting those historical rows was not done.

Measured fleet.toml enabled values: memory-fabric false, code-factory true, chd true, eduos false, auger false. Read-only scheduler.db values: memory-fabric 1, code-factory 1, chd 1, eduos 0, auger 0. Thus the brief's all-disabled premise is false for the current mirror; the memory-fabric mirror also differs from DB. These observations are point-in-time and do not prove the earlier state.

## 6. Live border probes

All requests sent `X-Fabric-Version: 1`, JSON and a scoped token from the specified scratch files; values were never printed. Initial missing-namespace POST `/api/fabric/v1/binding` with read token returned 403 FORBIDDEN / namespace_scope, so it could not determine routing. Retried POST `/api/fabric/v1/binding?project_ns=chd-foreman` with read token and body `{session_id: mfp048-unbound, mode: live}`: 422 BINDING_IDENTITY_REQUIRED. A read-token request with explicit project and declared grade but no chat/thread returned 422 SCHEMA. These domain validations demonstrate the route exists; neither is a 404. The latter is not a positive write authorization test.

POST the same namespaced binding endpoint using the writer token and the no-project/no-grade body returned 422 BINDING_IDENTITY_REQUIRED. An initial POST `/scoped-records` with no namespace returned 400 VALIDATION_ERROR and did not establish the identity rule; the correctly targeted binding request above is the relevant result. No positive binding write or token mint was performed.

## Findings

1. **Missing row commit / wrong premise** — `.coding-hermes/board/tasks.jsonl:67`: MFP-047 is pending and has no commit_hash. It cannot pass the requested row-hash containment test; the cdcc448 message does not repair the row. MFH-006 occurs twice at lines 26 and 76.
2. **Green budget is only visibility** — `scripts/pilot_rollout.py:222-232,354` and `docs/evidence/MFP-047/live-rollout.md:36,51,66,81,96`: `enforced=True` means only a successful budget dict, not a tested rejection; all five current reports say `usage_source=none`. Budget enforcement remains unverified.
3. **Recall / isolation green checks overstate their scope** — `scripts/pilot_rollout.py:206-216,340-356`: direct search supplies recall and all five `prefetch_contained_keyword` values were false; foreign-mark/hygiene checks operate on prefetch text rather than independently on all mount content. The document's claims at lines 15-21 are valid only as the battery's narrower booleans.
4. **Cross-write proof does not meet zero-wire criterion** — `.coding-hermes/board/tasks.jsonl:67` AC5 and `scripts/pilot_rollout.py:311-338`: a real POST is made and refused 403; this proves a server-side boundary, not zero wire I/O.
5. **Current evidence digest mismatch** — `docs/evidence/MFP-047/live-rollout.md:4`: cited f2f5844f357bb60a9add4621d4a5f47779e30c77ca66da871f44cb40db0c2557 matches the committed historical file, not regenerated worktree SHA 91c4ff07f89cebe53bc69d5d45a22e8374694144422f73b559c5490a1b8a233d.
6. **Scheduler distinction and concurrent change** — `docs/evidence/MFP-047/live-rollout.md:102-118`: concurrent uncommitted edit adds scheduler tick timestamps unrelated to the named battery-created sessions; pilot scheduler spawn remains unverified. Original blanket disabled claim was inconsistent with current fleet.toml; fleet.toml and DB also disagree for memory-fabric.
7. **Historical route claim is not live** — POST `/api/fabric/v1/binding?project_ns=chd-foreman`: read token returned 422 BINDING_IDENTITY_REQUIRED, not the asserted 404. This falsifies the alleged residual, not necessarily the current server behavior.

## Exact commands and method

Working directory was `/home/kara/memory-fabric-plugin` except as indicated. Commands below show token file paths, never token values. Helper scripts are scratch artifacts, not product edits; their source is available at the listed paths while the scratch cache survives. They print no credentials.

    git status --short --branch && git rev-parse HEAD && git log -1 --format=%B
    env PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='-p no:cacheprovider' /usr/bin/time -p .venv/bin/python -m pytest -q
    env PYTHONDONTWRITEBYTECODE=1 /usr/bin/time -p .venv/bin/python scripts/pilot_rollout.py
    .venv/bin/python scripts/preload_projects.py --help
    env PYTHONDONTWRITEBYTECODE=1 .venv/bin/python /home/kara/.hermes/cache/scratch/audit-mfp048.py
    env PYTHONDONTWRITEBYTECODE=1 .venv/bin/python /home/kara/.hermes/cache/scratch/audit-mfp048-border.py
    env PYTHONDONTWRITEBYTECODE=1 .venv/bin/python /home/kara/.hermes/cache/scratch/audit-mfp048-extra.py
    env PYTHONDONTWRITEBYTECODE=1 .venv/bin/python /home/kara/.hermes/cache/scratch/audit-mfp048-read-binding.py
    git diff -- docs/evidence/MFP-047/live-rollout.md
    git status --short --branch && sha256sum docs/evidence/MFP-047/pilot-report.json && git diff --stat

The first audit helper executes `git cat-file -e <hash>^{commit}`, `git merge-base --is-ancestor <hash> HEAD`, `git cat-file -e <hash>:<path>` for extracted literal paths, builds one-row scratch registries and invokes these exact seeder commands (absolute python/script paths, environment restricted to HOME, PATH and PYTHONDONTWRITEBYTECODE):

    .venv/bin/python scripts/preload_projects.py --dry-run --registry /home/kara/.hermes/cache/scratch/audit-chd-registry.sqlite --token-file /home/kara/.hermes/cache/scratch/mfp047-tok-chd-foreman.json
    .venv/bin/python scripts/preload_projects.py --dry-run --registry /home/kara/.hermes/cache/scratch/audit-auger-registry.sqlite --token-file /home/kara/.hermes/cache/scratch/mfp047-tok-auger-foreman.json

The helpers read the board, manifests, pilot report and fleet.toml, query scheduler.db with `mode=ro`, calculate SHA-256, and make the HTTP requests described in section 6. The extra helper executes `git show HEAD:docs/evidence/MFP-047/pilot-report.json` to hash the committed bytes. No apply seeding was run.
