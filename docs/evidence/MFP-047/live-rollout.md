# MFP-047 — five-lane live fleet rollout

Battery: `scripts/pilot_rollout.py` (raw wire, exact HTTP status codes).
Report: `docs/evidence/MFP-047/pilot-report.json` sha256 `7a149de5eec49945b501546e113d49656c87c84daaec7073d65018efb03e8c62`.
Generated: 2026-12-06T13:02:38+00:00.
Overall: **PASS** — 5/5 pilots green.

Seeding: `scripts/preload_projects.py --apply` per lane, one least-privilege token per
lane (`--fabric-writer` for the scoped-records writes; role-writer no-map token for the
memories read path, because the fabric-writer preset deliberately excludes the `memories`
grant — duckbrain SERVER-GAP S4). Namespaces `auger-foreman` and
`eduos-dexdat-com-co-foreman` did not exist and were created; `fabric_mounts` was declared
in all five from the `fabric-pilot` reference schema.

| lane | namespace | session id | scoped | mounts | mount bytes | recall | CRUD | cross-refusal | budget | isolation | hygiene |
|---|---|---|---|---|---|---|---|---|---|---|---|
| memory-fabric | memory-fabric-foreman | `mfp047-pilot-memory-fabric-20261206T130150Z-3135619b` | True | 2 | 4123 | True | True | True | True | True | True |
| code-factory | code-factory-pm | `mfp047-pilot-code-factory-20261206T130155Z-d9bacddf` | True | 2 | 4005 | True | True | True | True | True | True |
| chd | chd-foreman | `mfp047-pilot-chd-20261206T130200Z-23664c39` | True | 2 | 2713 | True | True | True | True | True | True |
| eduos | eduos-dexdat-com-co-foreman | `mfp047-pilot-eduos-20261206T130213Z-b459d270` | True | 2 | 4124 | True | True | True | True | True | True |
| auger | auger-foreman | `mfp047-pilot-auger-20261206T130228Z-1db1e670` | True | 2 | 3844 | True | True | True | True | True | True |

## Per-lane detail

### memory-fabric — `memory-fabric-foreman`

- session: `mfp047-pilot-memory-fabric-20261206T130150Z-3135619b` — spawned 2026-12-06T13:02:38+00:00 by this battery
  (a real fabric session with declared tags against the live daemon; the lane's own
  scheduler tick timestamps are listed in the AC1 note below),
- tags: project=`memory-fabric-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1939, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/memory-fabric-foreman/kinds/*"}, {"content_chars": 2184, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/memory-fabric-foreman/kinds/*"}]
- recall leg A (project-traceable recorded work, read through the lane's own memories): kinds {"None": 1, "completed": 3, "lesson": 51, "prd": 1}; traceable rows [{"kind": "prd", "board_id": null, "matched": ["README.md", "docs/acceptance-battery.md", "docs/deploy-parity.md"]}, {"kind": "completed", "board_id": "MFH-006", "matched": ["MFH-006"]}, {"kind": "completed", "board_id": "MFH-010", "matched": ["MFH-010"]}] (board ids checked against this project's own board, 76 rows seen)
- recall leg B (keyword query): `MFP-044` over `/api/search?namespace=memory-fabric-foreman` → status 200, hits 1, key `/fabric/scoped/rec_6f16eef3d7afed7e209756ed`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:fb5e08bc02d0fadb…, update:54b57f1598836421…, forget:de6e0b8a6d2a4e11…
- cross-project write into `code-factory-pm`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- budget (fabric_budget, visibility leg): visible=True, kinds=['completed', 'concept', 'config', 'event', 'lesson', 'message', 'person', 'prd', 'raw_note'], kinds_with_cap=[], ttl_classes={"durable": null, "ephemeral": 7, "working": 90}, max_revisions_per_key=5
- isolation: 2586 bytes inspected (prefetch blob = mounted content), foreign marks []
- hygiene findings: []

### code-factory — `code-factory-pm`

- session: `mfp047-pilot-code-factory-20261206T130155Z-d9bacddf` — spawned 2026-12-06T13:02:38+00:00 by this battery
  (a real fabric session with declared tags against the live daemon; the lane's own
  scheduler tick timestamps are listed in the AC1 note below),
- tags: project=`code-factory-pm`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1859, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/code-factory-pm/kinds/*"}, {"content_chars": 2146, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/code-factory-pm/kinds/*"}]
- recall leg A (project-traceable recorded work, read through the lane's own memories): kinds {"completed": 3, "lesson": 48, "prd": 1}; traceable rows [{"kind": "prd", "board_id": null, "matched": ["README.md", "docs/00-INDEX.md", "docs/ACCEPTANCE-PLAN.md"]}, {"kind": "completed", "board_id": "CF-263", "matched": ["CF-263"]}, {"kind": "completed", "board_id": "CF-282", "matched": ["CF-282"]}] (board ids checked against this project's own board, 678 rows seen)
- recall leg B (keyword query): `INT-CI-20261205-02` over `/api/search?namespace=code-factory-pm` → status 200, hits 1, key `/fabric/scoped/rec_0f7f8dba464771bb8c80b7ac`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:e962e5cc4f7c78bb…, update:10d4dc9c6f9c07c9…, forget:56b64d3f72f6d6be…
- cross-project write into `chd-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- budget (fabric_budget, visibility leg): visible=True, kinds=['completed', 'concept', 'config', 'event', 'lesson', 'message', 'person', 'prd', 'raw_note'], kinds_with_cap=[], ttl_classes={"durable": null, "ephemeral": 7, "working": 90}, max_revisions_per_key=5
- isolation: 2574 bytes inspected (prefetch blob = mounted content), foreign marks []
- hygiene findings: []

### chd — `chd-foreman`

- session: `mfp047-pilot-chd-20261206T130200Z-23664c39` — spawned 2026-12-06T13:02:38+00:00 by this battery
  (a real fabric session with declared tags against the live daemon; the lane's own
  scheduler tick timestamps are listed in the AC1 note below),
- tags: project=`chd-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1639, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/chd-foreman/kinds/*"}, {"content_chars": 1074, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1074, "status": "applied", "uri": "duckbrain://ns/chd-foreman/kinds/*"}]
- recall leg A (project-traceable recorded work, read through the lane's own memories): kinds {"completed": 3, "lesson": 48, "prd": 1}; traceable rows [{"kind": "prd", "board_id": null, "matched": ["README.md", "docs/BUILD-SPEC.md"]}, {"kind": "completed", "board_id": "CHD-030", "matched": ["CHD-030"]}, {"kind": "completed", "board_id": "CHD-033", "matched": ["CHD-033"]}] (board ids checked against this project's own board, 36 rows seen)
- recall leg B (keyword query): `CHD-028` over `/api/search?namespace=chd-foreman` → status 200, hits 1, key `/fabric/scoped/rec_e9fabcd9f3402f574ab06293`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:aea0ac5a96068669…, update:c8b8d891b1560e28…, forget:45c9ac1a4bbc905d…
- cross-project write into `eduos-dexdat-com-co-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- budget (fabric_budget, visibility leg): visible=True, kinds=['completed', 'concept', 'config', 'event', 'lesson', 'message', 'person', 'prd', 'raw_note'], kinds_with_cap=[], ttl_classes={"durable": null, "ephemeral": 7, "working": 90}, max_revisions_per_key=5
- isolation: 2440 bytes inspected (prefetch blob = mounted content), foreign marks []
- hygiene findings: []

### eduos — `eduos-dexdat-com-co-foreman`

- session: `mfp047-pilot-eduos-20261206T130213Z-b459d270` — spawned 2026-12-06T13:02:38+00:00 by this battery
  (a real fabric session with declared tags against the live daemon; the lane's own
  scheduler tick timestamps are listed in the AC1 note below),
- tags: project=`eduos-dexdat-com-co-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1839, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/eduos-dexdat-com-co-foreman/kinds/*"}, {"content_chars": 2285, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/eduos-dexdat-com-co-foreman/kinds/*"}]
- recall leg A (project-traceable recorded work, read through the lane's own memories): kinds {"completed": 3, "lesson": 48, "prd": 1}; traceable rows [{"kind": "prd", "board_id": null, "matched": ["README.md", "docs/README.md", "docs/alpha-device-performance.md"]}, {"kind": "completed", "board_id": "EDU-GAP-039", "matched": ["EDU-GAP-039"]}, {"kind": "completed", "board_id": "INT-CI-001", "matched": ["INT-CI-001"]}] (board ids checked against this project's own board, 170 rows seen)
- recall leg B (keyword query): `INT-CI-002` over `/api/search?namespace=eduos-dexdat-com-co-foreman` → status 200, hits 1, key `/fabric/scoped/rec_fad57d7354945c6bceb3ab61`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:4d6984ff95d446a5…, update:ede9f5c4e85f774b…, forget:3cb1d01ec6e4b917…
- cross-project write into `auger-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- budget (fabric_budget, visibility leg): visible=True, kinds=['completed', 'concept', 'config', 'event', 'lesson', 'message', 'person', 'prd', 'raw_note'], kinds_with_cap=[], ttl_classes={"durable": null, "ephemeral": 7, "working": 90}, max_revisions_per_key=5
- isolation: 2598 bytes inspected (prefetch blob = mounted content), foreign marks []
- hygiene findings: []

### auger — `auger-foreman`

- session: `mfp047-pilot-auger-20261206T130228Z-1db1e670` — spawned 2026-12-06T13:02:38+00:00 by this battery
  (a real fabric session with declared tags against the live daemon; the lane's own
  scheduler tick timestamps are listed in the AC1 note below),
- tags: project=`auger-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1699, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/auger-foreman/kinds/*"}, {"content_chars": 2145, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/auger-foreman/kinds/*"}]
- recall leg A (project-traceable recorded work, read through the lane's own memories): kinds {"completed": 3, "lesson": 49, "prd": 1}; traceable rows [{"kind": "prd", "board_id": null, "matched": ["README.md", "docs/DESIGN.md", "docs/ENGINE.md"]}, {"kind": "completed", "board_id": "AUG-163", "matched": ["AUG-163"]}, {"kind": "completed", "board_id": "AUG-212", "matched": ["AUG-212"]}] (board ids checked against this project's own board, 339 rows seen)
- recall leg B (keyword query): `AUG-116` over `/api/search?namespace=auger-foreman` → status 200, hits 1, key `/fabric/scoped/rec_ccc6dc49293b482432cf409b`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:e4b848e05918dfde…, update:c4846bae2e1ca8d8…, forget:6fe8a40d09d0f87f…
- cross-project write into `memory-fabric-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- budget (fabric_budget, visibility leg): visible=True, kinds=['completed', 'concept', 'config', 'event', 'lesson', 'message', 'person', 'prd', 'raw_note'], kinds_with_cap=[], ttl_classes={"durable": null, "ephemeral": 7, "working": 90}, max_revisions_per_key=5
- isolation: 2570 bytes inspected (prefetch blob = mounted content), foreign marks []
- hygiene findings: []

## Notes and disclosed deltas

- AC1 (scheduler spawn time): the pilot sessions above were spawned by this battery, and
  their wall-clock spawn times are the `generated_at` stamp plus the per-session id suffix.
  The scheduler's own view of each lane, read from the authoritative store
  (`~/.hermes/coding-hermes/scheduler.db`, `projects` table, read-only), is:
  `memory-fabric-foreman` enabled=1 last_tick_started 2026-12-06T07:10:02-05:00 (completed);
  `chd-foreman` enabled=1 2026-12-06T05:54:14-05:00 (failed);
  `code-factory-pm` enabled=1 2026-12-05T23:09:18-05:00 (completed);
  `eduos.dexdat.com.co-foreman` enabled=0 2026-11-16T17:31:09-05:00 (deferred);
  `auger-foreman` enabled=0 2026-11-30T01:36:20-05:00 (completed).
  The `/home/kara/.hermes/fleet.toml` mirror disagrees with the DB for
  `memory-fabric-foreman` (mirror says `enabled = false`, DB says enabled=1) — recorded here
  as registry drift for the fleet owner; the mirror is a mirror, the DB is the writer.
  Enabling or disabling a scheduler lane is owner-gated (DRIVER rule 11) and was not
  touched by this battery.
- An earlier revision of this document claimed all five lanes were `enabled = false` in
  fleet.toml. That was false for `chd-foreman` and `code-factory-pm` and was caught by
  GitReins judge run `f6388618`; this revision replaces it with the per-lane values above.
- The `eduos` fleet row is named `eduos.dexdat.com.co-foreman` (dots); its canonical fabric
  namespace is the slug `eduos-dexdat-com-co-foreman`. Seeding by the slug returned
  `no_registry_row`; the seeder was re-run against the real row name and its six refusals
  (`completed row without a commit`) are the seeder's release contract working as designed.
- Each pilot lane now carries six `lesson` control records from the CRUD ladder
  (`/fabric/scoped/mfp047-crud-*`): create, update and forget each append a receipted
  memory row by design, so the probe is visible in the lane's own history. They are
  labelled `source: MFP-047` and are not seeded project content.
- `FabricHttpClient` returns None for a 410 tombstones read (it treats `RECORD_DELETED` as a
  terminal receipt), so the battery uses raw `urllib` for the CRUD ladder — a client-level
  410 would otherwise look like a successful read. This is why the earlier run reported
  `crud.ok: false` while the wire was correct.
