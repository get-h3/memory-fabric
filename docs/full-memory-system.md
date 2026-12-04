# Full Memory System — readiness contract and delivery plan

Status: **not complete**. This document is the single inventory of what exists,
what is missing, and how each remaining capability will be proven. It is
deliberately evidence-first: a mechanism is complete only when a live tagged
session demonstrates it, not when a unit test or a config key exists.

Owner request driving this contract: agents must start with **pre-loaded,
pre-filled project memory**; lanes and different calls must be assignable to the
right memory; agents themselves must be able to **add, update and remove** what
the fabric remembers; and the fabric must have the **size, retention and layer
controls** needed for a full-fledged memory system.

## 1. Design authority

Read in this order:

1. `duckbrain/docs/design/memory-fabric-protocol-mvp.md` — protocol, layer
   semantics, POC/MVP scope, non-goals.
2. `memory-fabric-plugin/DRIVER.md` — implementation contract and milestone
   state.
3. `memory-fabric-plugin/docs/acceptance-battery.md` — evidence definitions.
4. `memory-fabric-plugin/docs/tag-arrival.md` — tag precedence and fail-closed
   rules.
5. `memory-fabric-plugin/docs/deploy-parity.md` — shipped-vs-live rules.
6. `memory-fabric-plugin/docs/monitoring.md` — receipts, health and degradation.

The two-system law is unchanged: **the plugin owns layer and selection
semantics; DuckBrain owns durable records and provenance.** A full memory
system therefore needs a scoped DuckBrain record contract, not a second plugin
store.

## 2. Capability inventory

Legend: **LIVE-PROVEN** = demonstrated by a live tagged session; **CODE-ONLY** =
tests/config exist but fleet use is unproven; **PARTIAL** = some projects or
operations; **MISSING** = not implemented.

| Capability | State | Evidence / remaining gap |
|---|---|---|
| Three-layer session profile | CODE-ONLY | L2-project, L3-task, L-file configured; ceilings, floors, pins and triggers exist. No end-to-end fleet acceptance. |
| Fail-closed tag grading | CODE-ONLY | `lane_tags.py` / `tag_arrival.py`; 571+ tests. Live prompt-lane propagation remains MFH-011. |
| Lane→project namespace aliases | LANDED, NOT LIVE-PROVEN | 728 lane ids map to 78 families; 5 unmapped. Merge `6b322e3`; 578 tests. Live grants still block mount. |
| Pre-loaded project memory | PARTIAL | `chd` 38 rows; `memory-fabric` 102; EduOS 1,406 migrated; fleet total ~142k rows. Most active projects not seeded; legacy rows lack selection taxonomy. |
| Mount / unmount / reslice session context | CODE-ONLY | Provider tools exist for mount/unmount; reslice dispatch exists but is not exposed as a tool schema. |
| Session size control | CODE-ONLY | Per-layer ceiling/floor, pin-while-resolving, cold-K unmount, signed budget deltas, hold timeouts. |
| Durable agent add | **MISSING** | `fabric_write` calls only `records:validate`; `on_memory_write` is explicitly pre-flight only. Both can look successful without storing a record. |
| Durable agent update | **MISSING** | DuckBrain has `PUT /api/memories/:id`; no scoped fabric verb exposes it. |
| Durable agent remove / forget | **MISSING** | DuckBrain has `DELETE /api/memories/:id`; no scoped fabric verb, no delete/forget receipt. `fabric_unmount` only affects context. |
| Record-level size and retention | **MISSING** | Per-record validation exists; no record cap, revision cap, TTL, compaction or project-memory GC. Existing receipt retention is not memory retention. |
| Selectable memory taxonomy | **MISSING / PARTIAL** | Seeder writes `kind=completed` and `kind=prd`; no complete `kind`/domain vocabulary across legacy rows, so rule selection cannot be trusted fleet-wide. |
| Per-project / per-lane grant provisioning | **BLOCKED** | MFH-009: shipped token covers `fabric-pilot` only; real namespaces refused. MFH-008 binding/record grant gaps remain. |
| Lane tag propagation to prompt sessions | **BLOCKED** | MFH-011: prompt-lane sessions resolve `scoped=false`; scheduler spawn tag has no effective consumer. |
| Live fleet proof | **MISSING** | No representative lane has demonstrated mount → read → write → update → recall → delete. |
| Owner-facing custom profiles/presets | **MISSING** | Profile is YAML-driven but there are no named presets or lane assignments that an agent can select reliably without editing global config. |
| POC/MVP acceptance | **PARTIAL** | MVP requires one lane, one bunker, one landed result. MFP-017 bunker pilot blocked; MFP-042 install leg skipped. |

## 3. Non-negotiable correctness rules

1. **No false success.** A write verb may not return `ok` unless a record exists
   and can be recalled by id. Validation-only responses must say
   `validated: true, persisted: false` or be removed.
2. **Fail-closed scope.** Undeclared cross-project writes are refused before any
   wire I/O. Cross-project reads remain allowed only when explicitly declared.
3. **Explicit aliases only.** Tags are never inferred. An unmapped lane keeps
   its own namespace and mounts nothing; empty is honest.
4. **Storage of record stays DuckBrain.** Provenance, revisions and receipts are
   DuckBrain responsibilities.
5. **No destructive migration.** Legacy rows and namespaces are copied, never
   moved; deletes are explicit and receipted.
6. **Live proof before fleet rollout.** Unit and stub tests are necessary, never
   sufficient.

## 4. Work breakdown

### Phase 0 — Land the foundation (owner-free)

- LANDED `6b322e3` (merge) then documented and reconciled at `fb4d944`:
  explicit lane aliases + canonical namespace names; 578 tests pass; remote main
  verified; live deploy parity 16/16 files, unequal `[]`.
- Disposition the existing live gaps instead of duplicating them:
  MFH-005, MFH-006, MFH-008, MFH-009, MFH-011.
- LAND path for RELEASE-007 is now committed and deployed; closeout evidence is
  being recorded against the exact tips.
- Fix stale worktree lock/collision procedure; do this from an isolated
  worktree, never the shared checkout.

### Phase 1 — Make real lanes able to reach real memory

Rows: **MFH-005, MFH-006, MFH-008, MFH-009, MFH-011** (existing).

Acceptance:

- A tagged scheduler lane resolves `scoped=true` and its mapped project
  namespace.
- The namespace grant is provisioned for that project, not only `fabric-pilot`.
- A mount of `duckbrain://ns/{project}/kinds/*` returns `mounted > 0`.
- A second project with no declaration gets zero I/O and a surfaced refusal.
- Binding rows persist with the exact tag source and grade.
- Evidence includes session id, lane id, canonical namespace, mounted count and
  request log — no config-only proof.

### Phase 2 — Pre-load every active project

Row: **MFP-044**.

- Define the memory taxonomy: `kind`, `domain`, `source`, `status`, `revision`,
  `effective_at`, `supersedes`, `owner`. Do not infer kind.
- Derive the project set from real workdirs, not stand-in boards.
- Seed: completed board rows, PRDs/DRIVER, operational decisions and verified
  incidents. Exclude test fixtures, scratch output and unverified claims.
- Make seeding idempotent by content hash and incremental (only new or changed
  facts).
- Produce a coverage manifest: project → namespace → row count by kind → sample
  query hit.
- Fail the phase if any active project has an empty namespace or returns no
  selection match for its own completed work.

### Phase 3 — Durable agent CRUD

Rows: **MFP-043** (fabric contract) + **DF-2026-41** (DuckBrain route contract).

Contract requirements:

- `fabric_remember(key, content, kind, scope, sources, ttl?)` creates a record
  and returns `record_id`, `namespace`, `revision`, `receipt_id`, `persisted:true`.
- `fabric_update(record_id, content, expected_revision, reason)` performs an
  optimistic-concurrency update; stale revision is refused.
- `fabric_forget(record_id, reason)` soft-deletes first, hard-deletes only under
  explicit policy; returns a delete receipt.
- Same key + same content is idempotent; same key + changed content creates a
  revision only when `expected_revision` matches.
- Scope: own project by default; declared project allowed; undeclared refused.
- Record caps enforced before wire I/O; oversized payloads refused with a
  machine-readable reason.
- Round trip: create → recall by id → update → recall revision 2 → forget →
  absence confirmed. All operations attributed to actor and session.
- Replace `fabric_write`; do not leave a validation-only verb that implies
  persistence.

### Phase 4 — Selection, customization and size governance

Row: **MFP-045** (taxonomy/profile selection) + **MFP-046** (retention and
record sizing).

- Named profiles/presets: `coding`, `review`, `ops`, `research`, `fast`.
- Per-lane and per-call selection with explicit precedence; a call may request
  a profile, never silently inherit another project's memory.
- Rules selectable by kind/domain/source/recency; budgets preserved.
- Expose reslice so an agent can change its working set without editing YAML.
- Record limits: bytes, count per kind, revisions per key.
- Project limits: soft/hard row caps with warning and compaction proposal, never
  silent deletion.
- Retention: TTL classes (`ephemeral`, `working`, `durable`), pin overrides,
  supersession, tombstones, retention receipts.
- Agents can inspect their own budget and remaining caps.

### Phase 5 — Live fleet rollout and morning acceptance

Row: **MFP-047**. Depends on Phase 1 + MFP-043..046.

Pilot lanes (one per family, real workdir): `memory-fabric`,
`code-factory`, `chd`, `eduos`, `auger`.

For each lane prove:

1. Tagged spawn resolves the canonical project namespace.
2. Mount has at least one project record and at least one PRD/completed fact.
3. A recall returns a seeded row (not empty).
4. Create → update → forget round trip succeeds and is audit-visible.
5. Undeclared cross-project write is refused with zero wire I/O.
6. Budget ceilings/pins are visible and enforced.
7. No secret or test fixture is persisted.

Fleet roll out in waves only after all five lanes pass. Publish a one-page
evidence report with session ids and query outputs.

### Phase 6 — Re-evaluate the whole system

Row: **MFP-048**.

A fresh audit re-derives this table from source and live probes after Phases
1–5. It must not reuse this document's claims. Any row marked complete without
live evidence is reopened.

## 5. Morning execution order

1. **00:10–01:00** Phase 1: verify live tag propagation and grant refusal with
   exact session traces; implement missing per-project grant provisioning.
2. **01:00–02:30** Phase 2: taxonomy + full active-project preload dry run;
   produce coverage manifest before writes.
3. **02:30–04:30** Phase 3: DuckBrain record contract, then plugin CRUD verbs,
   failure-path and concurrency tests.
4. **04:30–05:30** Phase 4: named profiles, per-call selection, record and
   retention controls.
5. **05:30–06:30** Phase 5: five-lane live battery; rerun full suites; publish
   evidence.
6. **06:30–07:00** Phase 6 audit and morning report.

Owner gates that cannot be bypassed:

- **Gateway restart** is required for gateway-hosted sessions to load the new
  profile schema and aliases. It must be scheduled by the owner; no unauthorised
  restart.
- Any live-record delete policy beyond soft-delete needs owner approval.
- Bunker/fresh-install evidence depends on an available host and launcher that
  passes the lifecycle guard.

## 6. Definition of done

The system is "full-fledged" only when all of the following are simultaneously
true:

- Every active lane has an explicit project namespace and a valid grant.
- Every active project has non-empty, kind-classified memory seeded from its own
  work.
- Agents can create, update and delete records through scoped tools, with
  receipts and no false-success responses.
- Size and retention controls are enforced and inspectable.
- Five independent lanes pass the live battery above.
- The re-audit reproduces the result from fresh evidence.
