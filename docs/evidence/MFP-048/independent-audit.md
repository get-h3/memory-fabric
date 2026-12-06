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

## Capability matrix

Scope: the full-memory-system inventory, its phase requirements and definition of done, with the referenced protocol's in-scope mechanisms grouped below. Rows run in order through identity, preload and selection, working-set controls, durable CRUD, retention, then protocol and rollout. Historical artifacts are identified as such; they are not treated as fresh live proof. LIVE-PROVEN is reserved for a specific behavior directly observed in the re-tests below, not an entire fleet or workflow. PARTIAL identifies a freshly observed working leg and an unproven or failing leg. CODE-ONLY means an implementation exists but its complete live behavior was not independently observed in this pass; it does not mean the code has been proved correct. References to the prior audit and pilot report are runtime artifacts, not independent validation of their conclusions. A health 200 is only a daemon-availability observation.

| Capability | Class | path:line | runtime artifact | note |
|---|---|---|---|---|
| Three-layer session profile: L2-project, L3-task, L-file | CODE-ONLY | `memory_fabric/defaults/coding.yaml:12` | `docs/evidence/MFP-047/live-rollout.md:25` | Configuration and historical injected-tag mounts exist; all three layers in a real fleet session not freshly demonstrated. |
| Fail-closed tag grading and tag-source precedence | CODE-ONLY | `memory_fabric/controller.py:280`, `memory_fabric/tag_arrival.py:422` | `docs/evidence/MFP-048/independent-audit.md:80` | Missing or ambiguous chat identity is rejected in code; historical binding 422 is not a complete tag-arrival proof. |
| Lane→project namespace aliases | CODE-ONLY | `memory_fabric/controller.py:259` | `docs/evidence/MFP-047/live-rollout.md:17` | Explicit aliases exist; injected pilot tags do not establish production scheduler-to-canonical mapping. |
| Lane tag propagation to prompt sessions | CODE-ONLY | `memory_fabric/lane_tags.py:124`, `memory_fabric/controller.py:378` | `docs/evidence/MFP-048/independent-audit.md:74` | Derivation/grading exist; no fresh scheduler-spawn-to-consumer trace. |
| Per-project / per-lane grant provisioning | PARTIAL | `memory_fabric/wire_factory.py:200` | HTTP 403 and target 404, Re-tests A | One foreign namespace is refused with an existing scoped grant; provisioning and valid grants for every active lane are not established. |
| Explicit cross-project declarations and zero-wire refusal | PARTIAL | `memory_fabric/controller.py:2614`, `scripts/pilot_rollout.py:210` | HTTP 403, Re-tests A | Server refusal works; this re-test sent a request and therefore does not prove the separate zero-client-call rule or declared cross-project reads. |
| Binding identity and thread isolation | CODE-ONLY | `memory_fabric/client.py:223`, `memory_fabric/controller.py:862` | `docs/evidence/MFP-048/independent-audit.md:80` | Prior 422 refuses incomplete identity; positive binding persistence and two-thread uniqueness not freshly proven. |
| Pre-loaded project memory and coverage | PARTIAL | `scripts/preload_projects.py:541`, `scripts/preload_projects.py:838` | HTTP 200, Re-tests B; `docs/evidence/MFP-048/independent-audit.md:59` | CHD memory read returned 58 items; this does not prove every active project's seeded or selectable coverage. |
| Selectable memory taxonomy and provenance | PARTIAL | `scripts/preload_projects.py:208`, `memory_fabric/record_contract.py:158` | HTTP 200, Re-tests B; `docs/evidence/MFP-047/live-rollout.md:66` | CHD records are readable; completeness of kind/domain/source/status/revision/effective_at/supersedes/owner across legacy projects is unproven. |
| Incremental/idempotent seeding, coverage manifest and recall verification | CODE-ONLY | `scripts/preload_projects.py:811`, `scripts/preload_projects.py:931` | `docs/evidence/MFP-048/independent-audit.md:63` | Earlier dry-run duplicate census is not a fresh fleet-wide apply/readback. |
| Named profiles/presets: coding, review, ops, research | CODE-ONLY | `memory_fabric/config.py:514`, `memory_fabric/defaults/review.yaml:9` | `docs/evidence/MFP-047/live-rollout.md:25` | Profile selection and named shipped examples exist; live lane assignments were not verified here. |
| Named `fast` preset | MISSING | `memory_fabric/config.py:103`, `docs/full-memory-system.md:176` | `docs/evidence/MFP-047/pilot-report.json` | Searched shipped `memory_fabric/defaults/*.yaml`: coding, review, ops and research only; no shipped fast preset found. User-created external profiles were not enumerated. |
| Per-lane / per-call profile selection and precedence | CODE-ONLY | `memory_fabric/config.py:514` | `docs/evidence/MFP-047/pilot-report.json` | Call > lane > default is implemented; no live profile-switching session was observed. |
| Rules by kind/domain/source/recency and bounded selection | CODE-ONLY | `memory_fabric/defaults/coding.yaml:12`, `memory_fabric/config.py:230` | `docs/evidence/MFP-048/independent-audit.md:55` | Some rules are configured; all requested selector dimensions and real prefetch hits are not proven. |
| T0 mount, immutable-base prefetch, file slices and Auger task connector | CODE-ONLY | `memory_fabric/controller.py:1154`, `memory_fabric/controller.py:1760`, `memory_fabric/file_slices.py:106` | `docs/evidence/MFP-048/independent-audit.md:47` | Historical injected-tag mounts have content, but the prior audit found the keyword absent from prefetch; no fresh file or Auger end-to-end test. Protocol explicitly excludes Auger end-to-end from MVP. |
| Mount / unmount / reslice session context | CODE-ONLY | `memory_fabric/controller.py:2373`, `memory_fabric/controller.py:2468`, `memory_fabric/controller.py:2537`, `memory_fabric/tools.py:76` | `docs/evidence/MFP-047/pilot-report.json` | All three tool paths exist, including the reslice schema; the older inventory's claim that it is unexposed is stale. No live agent-driven lifecycle was independently observed. |
| Session size control: ceilings, floors, pinning, cold-K, signed deltas and hold timeouts | CODE-ONLY | `memory_fabric/controller.py:1629`, `memory_fabric/defaults/coding.yaml:12` | `docs/evidence/MFP-048/independent-audit.md:55` | Historical visibility is not an over-limit, pin, eviction or timing enforcement test. |
| Inspect own budget and remaining caps | CODE-ONLY | `memory_fabric/controller.py:2552`, `memory_fabric/retention.py:813` | `docs/evidence/MFP-047/pilot-report.json` | Historical response reports `usage_source: none`; remaining capacity is not demonstrated against actual consumption. |
| Durable agent add / fabric_remember and fabric_write alias | CODE-ONLY | `memory_fabric/controller.py:2614`, `memory_fabric/tools.py:128` | `docs/evidence/MFP-047/live-rollout.md:34` | Historical pilot's 201 is a raw HTTP leg, not proof of agent tool wiring or full fresh create/readback. |
| Durable agent recall and distinct absent / deleted | CODE-ONLY | `memory_fabric/tools.py:224`, `memory_fabric/client.py:276` | HTTP 404 `RECORD_NOT_FOUND`, Re-tests A | Target-record absence was observed on raw HTTP; no fresh agent recall or 410 tombstone was exercised. |
| Durable agent update / optimistic revision conflict | CODE-ONLY | `memory_fabric/controller.py:2614`, `memory_fabric/record_contract.py:153` | `docs/evidence/MFP-047/live-rollout.md:34` | Prior raw HTTP update is not a fresh agent operation; stale-revision rejection and unchanged data unverified here. |
| Durable agent remove / forget and delete receipt | CODE-ONLY | `memory_fabric/tools.py:197`, `memory_fabric/controller.py:2614` | `docs/evidence/MFP-047/live-rollout.md:34` | Historical raw HTTP forget/410 does not establish a current agent-facing end-to-end receipt. No deletion was performed in this pass. |
| Idempotency and content/revision conflict | CODE-ONLY | `memory_fabric/record_contract.py:119`, `memory_fabric/record_contract.py:136` | `docs/evidence/MFP-048/independent-audit.md:68` | Keys are derived; the historical seeder duplicate check is not a live scoped-write replay/conflict test. |
| Per-record size cap before wire and on server | CODE-ONLY | `memory_fabric/record_contract.py:106`, `memory_fabric/controller.py:2864` | `docs/evidence/MFP-047/pilot-report.json` | Cap is represented and checked in plugin code; neither oversized live rejection nor server enforcement was tested here. |
| Attribution, revisions, provenance, receipts and no false success | CODE-ONLY | `memory_fabric/controller.py:2614`, `memory_fabric/client.py:350` | `docs/evidence/MFP-047/live-rollout.md:35` | Historical receipt IDs exist; end-to-end attribution and failure/partial-persistence reconciliation were not freshly verified. Protocol explicitly warns record, receipt and idempotency writes are not atomic. |
| Record-level size and retention classes | CODE-ONLY | `memory_fabric/retention.py:169`, `memory_fabric/retention.py:336` | `docs/evidence/MFP-047/pilot-report.json` | Policy metadata and record-cap checks exist; metadata alone does not prove TTL enforcement. |
| Record limits: per-kind counts and revisions per key | CODE-ONLY | `memory_fabric/retention.py:282`, `memory_fabric/retention.py:813` | `docs/evidence/MFP-047/live-rollout.md:72` | Policy/report values exist; actual write rejection at either limit was not observed. |
| Project soft/hard caps, warnings and compaction proposals | CODE-ONLY | `memory_fabric/retention.py:420`, `memory_fabric/retention.py:681` | `docs/evidence/MFP-047/pilot-report.json` | Planner/evaluator exist; live counters and enforcement are not established. |
| TTL classes, pin overrides, supersession, tombstones and retention receipts | CODE-ONLY | `memory_fabric/retention.py:537`, `memory_fabric/retention.py:524` | `docs/evidence/MFP-047/live-rollout.md:68` | TTL planning and approval guard exist; no live expiry, pin override, GC or retention receipt was observed. |
| No destructive migration; explicit receipted deletion | CODE-ONLY | `scripts/preload_projects.py:838`, `memory_fabric/retention.py:524` | `docs/evidence/MFP-048/independent-audit.md:59` | Seeder and delete guard exist; exhaustive legacy migration and every delete path were not audited live. |
| Versioned authenticated HTTP, scoped grants and typed errors | PARTIAL | `memory_fabric/client.py:276`, `memory_fabric/wire_factory.py:200` | HTTP 200/403/404, Re-tests A–B | Authenticated read, scoped refusal and absent response observed; missing/wrong version, expired/revoked keys and all route/error cases not freshly tested. |
| Mount transactions and server-side budget deltas | CODE-ONLY | `memory_fabric/controller.py:1629`, `memory_fabric/client_stub.py:44` | `docs/evidence/MFP-047/live-rollout.md:31` | Delta construction exists; transaction atomicity, fencing and rollback were not tested live. |
| Receipts, monitoring and commit-gated change-stream observability | CODE-ONLY | `memory_fabric/controller.py:1457`, `memory_fabric/monitoring.py:725` | `docs/evidence/MFP-047/live-rollout.md:35` | Receipt machinery and historical IDs exist; change-stream replay, event timing and watchdog were not observed. |
| Retry, deterministic degradation and backend-down hold | CODE-ONLY | `memory_fabric/wire_factory.py:200`, `memory_fabric/controller.py:862` | HTTP 200 `/health` | Client/provider paths exist; an available daemon does not test timeout, retry, outage or hold budget. Daemon was not disrupted. |
| Receipt retention rollups and inactive session GC | CODE-ONLY | `/home/kara/duckbrain/src/ops/fabric-retention.ts:1`, `/home/kara/duckbrain/src/cli/fabric-retention.ts:2` | `docs/evidence/MFP-047/pilot-report.json` | Retention/GC planning and a CLI exist; no live cron execution, rollup, inactive-session GC or segment compaction was observed. |
| POC/MVP acceptance and fresh-install/bunker leg | CODE-ONLY | `memory_fabric/controller.py:862`, `scripts/pilot_rollout.py:277` | `docs/evidence/MFP-048/independent-audit.md:43` | Battery code and historical report exist; five injected sessions are not independent real scheduler lanes, and fresh install/bunker acceptance is not proven. |
| Five-lane live fleet proof and rollout | PARTIAL | `scripts/pilot_rollout.py:277`, `docs/full-memory-system.md:190` | HTTP 200/403, Re-tests A–B; `docs/evidence/MFP-048/independent-audit.md:43` | Read and refusal legs work now for CHD; full scheduler → mount → agent CRUD → budget → hygiene chain for five lanes is not proven and hygiene fails below. |
| No secret or test fixture persisted | PARTIAL | `scripts/preload_projects.py:177`, `scripts/pilot_rollout.py:102` | HTTP 200, Re-tests B | No selected secret-shaped patterns or exact checked token values matched; pilot control-marker lines were present, so the no-fixture requirement fails for the inspected response. This is not a whole-store secret scan. |

## Re-tests

All commands ran from `/home/kara/memory-fabric-plugin`; `jq` constructs curl configuration on stdin, so credential values are neither arguments nor output. No token was created, revoked or printed. These commands do not create local artifacts. HTTP statuses are from this pass, not the historical pilot. The observed 403 followed by 404 is server-side refusal and absence at this id, not a zero-wire observation.

A. Foreign write using the CHD writer against Auger, then read the exact id using the Auger writer:

    jq -r '"header = \"x-api-key: \(.token)\""' /home/kara/.hermes/cache/scratch/mfp047-tok-chd-foreman.json | curl --config - -sS -w '\nHTTP %{http_code}\n' -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' --data '{"id":"mfp048-cross-audit-control","project_ns":"auger-foreman","project":"auger-foreman","kind":"lesson","source":"MFP-048","content":"cross-project refusal control"}' http://127.0.0.1:3000/api/fabric/v1/scoped-records
    jq -r '"header = \"x-api-key: \(.token)\""' /home/kara/.hermes/cache/scratch/mfp047-tok-auger-foreman.json | curl --config - -sS -w '\nHTTP %{http_code}\n' -H 'X-Fabric-Version: 1' 'http://127.0.0.1:3000/api/fabric/v1/scoped-records/mfp048-cross-audit-control?namespace=auger-foreman'

Observed POST **403** `FORBIDDEN`, `namespace_scope`; target GET **404** `RECORD_NOT_FOUND`. These results test this credential pair and target only. No positive authorized write or plugin-side no-wire test was run.

B. Inspect actual returned record contents, without printing them. HTTP verification and response census:

    jq -r '"header = \"x-api-key: \(.token)\""' /home/kara/.hermes/cache/scratch/mfp047-read-tok-chd-foreman.json | curl --config - -sS -w '\nHTTP %{http_code}\n' -o /dev/null 'http://127.0.0.1:3000/api/memories?namespace=chd-foreman&limit=200'
    jq -r '"header = \"x-api-key: \(.token)\""' /home/kara/.hermes/cache/scratch/mfp047-read-tok-chd-foreman.json | curl --config - -fsS 'http://127.0.0.1:3000/api/memories?namespace=chd-foreman&limit=200' | jq '{items: (.items | length), total, next_cursor, has_more}'

Observed GET **200**, 58 items, reported total 58, `next_cursor` and `has_more` null. The scan is of `.items[].content` in separate live responses at this endpoint, not every mount, metadata field, namespace, revision history or possible secret.

    jq -r '"header = \"x-api-key: \(.token)\""' /home/kara/.hermes/cache/scratch/mfp047-read-tok-chd-foreman.json | curl --config - -fsS 'http://127.0.0.1:3000/api/memories?namespace=chd-foreman&limit=200' | jq -r '.items[] | .content // empty' | grep -Eic 'sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{10,}|Bearer[[:space:]]+[A-Za-z0-9._-]{16,}|BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY|fixture|/home/kara/[.]hermes/cache/scratch|/tmp/[A-Za-z0-9_-]{4,}'
    jq -r '"header = \"x-api-key: \(.token)\""' /home/kara/.hermes/cache/scratch/mfp047-read-tok-chd-foreman.json | curl --config - -fsS 'http://127.0.0.1:3000/api/memories?namespace=chd-foreman&limit=200' | jq -r '.items[] | .content // empty' | grep -F -c -f <(jq -r '.token' /home/kara/.hermes/cache/scratch/mfp047-tok-chd-foreman.json /home/kara/.hermes/cache/scratch/mfp047-tok-auger-foreman.json /home/kara/.hermes/cache/scratch/mfp047-read-tok-chd-foreman.json)
    jq -r '"header = \"x-api-key: \(.token)\""' /home/kara/.hermes/cache/scratch/mfp047-read-tok-chd-foreman.json | curl --config - -fsS 'http://127.0.0.1:3000/api/memories?namespace=chd-foreman&limit=200' | jq -r '.items[] | .content // empty' | grep -Eic 'pilot round-trip control|mfp047-crud'

The first two scans printed **0** matching lines each (grep exit 1 means no match); the third printed **54 matching lines** (exit 0). These are line counts, not distinct records. The third searches the exact pilot control label / id prefix defined at `scripts/pilot_rollout.py:288,409`; these are test-control artifacts, so the requested no-fixture condition is not met for this read path. The same markers could recur inside larger record content; the count does not identify how many individual test records exist. Pattern scanning cannot prove absence of arbitrary unknown secrets or fixtures.

Daemon availability separately observed: `curl -sS -o /dev/null -w 'health HTTP %{http_code}\n' http://127.0.0.1:3000/health` → **HTTP 200**. No restart, stop or reconfiguration was performed.

## Completeness conclusion

The user-requested full memory system is NOT COMPLETE. Priority gaps are: (1) pilot test-control content is present in the exercised CHD record path, and the hygiene check does not establish absence of all secrets or fixtures; (2) real scheduler-tag propagation and the five-lane mount → agent CRUD → receipt round trip remain unproven; (3) live size, revision, project-cap, TTL, pin and garbage-collection enforcement remain unproven; (4) complete project seeding, taxonomy and grant coverage remain unproven; and (5) the shipped `fast` preset is missing, and real preset/selector, change-stream, outage, retention-cron and fresh-install/bunker acceptance remain unproven. A working daemon, raw HTTP refusal, historical pilot or unit tests alone cannot close these gaps.
