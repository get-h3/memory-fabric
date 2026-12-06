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
| Lane→project namespace aliases | LANDED, NOT LIVE-PROVEN | 728 lane ids map to 78 families; 5 unmapped. Merge `6b322e3`; 578 tests. Grants no longer block mount for the five pilot namespaces (MFP-047), but no scheduler lane has been shown resolving its namespace through the alias map — the pilot sessions declare `project=` directly. Corrected 2026-12-06 (MFP-062). |
| Pre-loaded project memory | PARTIAL | `chd` 38 rows; `memory-fabric` 102; EduOS 1,406 migrated; fleet total ~142k rows. Most active projects not seeded; legacy rows lack selection taxonomy. |
| Mount / unmount / reslice session context | CODE-ONLY | Corrected 2026-12-06: provider tools exist for mount, unmount AND reslice — `fabric_reslice` is an advertised tool schema (`memory_fabric/tools.py:76`, `plugin.yaml:25`); the older "not exposed as a tool schema" claim was stale (`docs/evidence/MFP-048/independent-audit.md`). No live agent-driven mount lifecycle is independently observed (MFP-062). |
| Session size control | CODE-ONLY | Per-layer ceiling/floor, pin-while-resolving, cold-K unmount, signed budget deltas, hold timeouts. |
| Durable agent add | CODE-ONLY | `fabric_remember` (and the deprecated `fabric_write` alias) writes through `POST /api/fabric/v1/scoped-records` and returns `record_id`, `namespace`, `revision`, `receipt_id`, `persisted:true`; `on_memory_write` stays a PRE-FLIGHT bridge for built-in memory-tool writes and is not a fabric verb. Refs: `memory_fabric/record_contract.py`, `tests/test_durable_crud.py`. Corrected 2026-12-06: the live WIRE round trip is proven (MFP-047); the agent-tool verb leg itself is still not independently live-proven (MFP-062). |
| Durable agent update | CODE-ONLY | `fabric_update` requires `expected_revision`; a stale value is a 409 `REVISION_CONFLICT` with no mutation. Refs: `controller._tool_crud`, `client.scoped_record`. Corrected 2026-12-06: the live WIRE round trip is proven (MFP-047); the agent-tool verb leg itself is still not independently live-proven (MFP-062). |
| Durable agent remove / forget | CODE-ONLY | `fabric_forget` tombstones at `expected_revision`, returns the store's delete `receipt_id` and `hard_deleted:false`; `fabric_recall` reports `deleted` separately from `absent`. Refs: `tests/test_durable_crud.py`. Corrected 2026-12-06: the live WIRE round trip is proven (MFP-047); the agent-tool verb leg itself is still not independently live-proven (MFP-062). |
| Record-level size and retention | PARTIAL | The 65 536-byte canonical record cap is enforced plugin-side BEFORE wire I/O (`SIZE_OVER_CAP`) and again server-side; `retention_class` (`ephemeral`/`working`/`durable`) is carried as metadata. No TTL enforcement, revision cap, compaction or project-memory GC yet (MFP-046). |
| Selectable memory taxonomy | **MISSING / PARTIAL** | Seeder writes `kind=completed` and `kind=prd`; no complete `kind`/domain vocabulary across legacy rows, so rule selection cannot be trusted fleet-wide. |
| Per-project / per-lane grant provisioning | **PARTIAL** | Corrected 2026-12-06: per-lane scoped tokens were minted MANUALLY (one `duckbrain token … --fabric-writer` per lane) and worked live for five real namespaces — mount, recall and scoped writes with each lane's own token (`docs/evidence/MFP-047/live-rollout.md` §Seeding; `docs/evidence/MFP-048/independent-audit.md`). Provisioning is still a manual operator step with no automation, and the shipped pilot token still covers `fabric-pilot` only (`README.md:120`; MFH-009), so the capability is not done. |
| Lane tag propagation to prompt sessions | **BLOCKED** | MFH-011: prompt-lane sessions resolve `scoped=false`; scheduler spawn tag has no effective consumer. |
| Live fleet proof | **PARTIAL** | Corrected 2026-12-06: five lane namespaces (memory-fabric, code-factory, chd, eduos, auger) each demonstrated a declared-tag session mounting live memory (2 mounts, >0 bytes), a recall returning a project-traceable row, the live scoped-record round trip (create 201 → read 200 rev1 → update 200 rev2 → forget 200 rev3 → read-after-forget 410), a cross-project write refused 403 `namespace_scope` with no residue, a separate LOCAL zero-wire refusal (`UNDECLARED_NAMESPACE`, 0 client calls), an over-cap write refused at BOTH layers (plugin pre-wire `SIZE_OVER_CAP` with 0 calls; server HTTP 400 `SIZE_OVER_CAP`), and self-cleanup with 0 residual rows — 5/5 lanes PASS (MFP-047/055/059; `docs/evidence/MFP-047/live-rollout.md`, `docs/evidence/MFP-055/budget-enforcement.md`, `docs/evidence/MFP-059/fixture-cleanup.md`). The stale `404 ROUTE_NOT_FOUND` observation predates the 2026-12-06 daemon restart. Limits: the sessions declare tags directly to the provider (no scheduler-spawned prompt lane — see the lane-tag row), the CRUD ladder ran over the raw scoped-record route rather than the agent tool verbs, fleet-wide rollout is NOT proven, the MFP-017 bunker pilot is still open, and the shipped pilot token still covers `fabric-pilot` only (`README.md:120`). |
| Owner-facing custom profiles/presets | CODE-ONLY | Corrected 2026-12-06: four named presets ship and validate at load — `memory_fabric/defaults/{coding,review,ops,research}.yaml` (parametrized load test `tests/test_profiles.py`; packaged-set test `tests/test_packaging.py`). Lane assignment is still config-only: no live per-lane profile selection is proven. `fast` is NOT a shipped preset (MFP-060). |
| POC/MVP acceptance | **PARTIAL** | MVP requires one lane, one bunker, one landed result. MFP-017 bunker pilot blocked; MFP-042 install leg skipped. |

## 3. Non-negotiable correctness rules

1. **No false success.** A write verb may not return `ok` unless `persisted` is
   `true` and the store returned a receipt naming that record and namespace.
   The validation-only path is removed: `fabric_write` is a deprecated alias of
   the durable `fabric_remember`, and `on_memory_write` remains an explicitly
   pre-flight bridge (it is not a write verb and never claims persistence).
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
- Delivered by `docs/preload-taxonomy.md` (normative taxonomy + refusal rules)
  and `scripts/preload_projects.py` (`--dry-run` manifest, `--apply` idempotent
  seeding, `--verify` read-back and keyword recall). The coverage manifest and
  run log are committed under `docs/evidence/MFP-044/`.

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

**Landing (2026-12-05) — plugin half landed, live round trip BLOCKED.**

- Verbs: `fabric_remember`, `fabric_update`, `fabric_forget`, `fabric_recall`;
  `fabric_write` is a deprecated DURABLE alias. `_tool_write` (the validate-only
  path) is deleted and `_tool_crud` never calls `records:validate`.
- Contract module `memory_fabric/record_contract.py`: canonical JSON identical to
  the store's, the closed `kind` enum, the 65 536-byte canonical cap, record-id
  and idempotency derivations, source validation, revision validation.
- Wire `FabricHttpClient.scoped_record` over `/api/fabric/v1/scoped-records`:
  `404 RECORD_NOT_FOUND` → absent, `410 RECORD_DELETED` → absent+tombstone,
  `404 ROUTE_NOT_FOUND` → unavailable (a deployment gap is NEVER "no record").
- A store ANSWER of `400/403/409/422` (a protocol refusal, `FabricRefused`)
  surfaces as `status: "refused"` with the envelope `code` and `http_status`
  intact — a refusal is never degraded into a transport failure (MFP-055,
  `tests/test_durable_crud.py::test_server_side_size_refusal_is_reported_as_a_refusal`).
- Evidence: `tests/test_durable_crud.py` (33 tests at that landing) covers AC1/AC2/AC3/AC4/AC6/
  AC7/AC8; full plugin suite `python -m pytest -q` → **625 passed**; `ruff check`
  and `ruff format --check` clean. Paired DuckBrain contract suite at duckbrain
  HEAD `e0f3de26`: `pnpm exec vitest run src/http/routes/fabric-record-contract.test.ts
  src/http/routes/fabric-records.test.ts` → **2 files / 36 tests passed**.
- **AC5 unfulfilled.** The live :3000 daemon (started 2026-12-01 02:02) predates
  the scoped-record route (duckbrain `b234aefd`, 2026-12-05 01:36): a recall probe
  with the fabric key answers `404 {"code":"ROUTE_NOT_FOUND"}`, and the legacy
  `GET /api/memories` answers `403` (namespace/table grant refusal). Blocker =
  owner-gated daemon restart/redeploy **plus** grants for a disposable namespace.
  No service was restarted and no live record was written or deleted; this row
  must not be closed as live-proven until the round trip is demonstrated.

  **Superseded 2026-12-06 (MFP-062):** the paragraph above records MFP-043's
  state at its landing. A later live battery demonstrated the round trip on five
  lane namespaces — create 201 → read 200 → update 200 → forget 200 →
  read-after-forget 410 — against a daemon that serves the route
  (`docs/evidence/MFP-047/live-rollout.md:34`; the same evidence is summarized in
  the §2 gap table). MFP-043's own AC5 was not re-run; the supersession is the
  pilot's, and it proves the wire, not the agent tool verbs.

### Phase 4 — Selection, customization and size governance

Row: **MFP-045** (taxonomy/profile selection) + **MFP-046** (retention and
record sizing).

- Named profiles/presets: `coding`, `review`, `ops`, `research` — the four
  templates that ship in `memory_fabric/defaults/`. **`fast` is NOT shipped.**
  The fast path named in the MVP design is the deterministic fast pass
  (`engines.fast_pass: deterministic`) declared inside each of those four
  presets, not a separate selectable profile. A user who wants one named `fast`
  creates it themselves at `~/.hermes/memory-fabric/fast.yaml` — the plugin
  reads live config from that root, never from its own package tree — and
  selects it with `--fabric-profile fast`; an unknown or invalid name fails
  closed (unscoped session, zero provider I/O), never a silent fallback.
  Corrected 2026-12-06: no shipped fast preset (MFP-060).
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
6. Budget ceilings/pins are reported with an honest `usage_source`, and an
   over-cap record write is REFUSED at a named layer (status + code + record id
   recorded) — never inferred from a successful tool call (MFP-055).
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
