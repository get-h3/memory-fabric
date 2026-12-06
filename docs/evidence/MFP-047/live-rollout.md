# MFP-047 — five-lane live fleet rollout

Battery: `scripts/pilot_rollout.py` (raw wire, exact HTTP status codes).
Report: `docs/evidence/MFP-047/pilot-report.json` sha256 `26ee701df9e4a1bb5018d237391640af55ed3aae39f4336928bb5614efd24b7d`.
Generated: 2026-12-06T13:06:31+00:00.
Overall: **PASS** — 5/5 pilots green.

Seeding: `scripts/preload_projects.py --apply` per lane, one least-privilege token per
lane (`--fabric-writer` for the scoped-records writes; role-writer no-map token for the
memories read path, because the fabric-writer preset deliberately excludes the `memories`
grant — duckbrain SERVER-GAP S4). Namespaces `auger-foreman` and
`eduos-dexdat-com-co-foreman` did not exist and were created; `fabric_mounts` was declared
in all five from the `fabric-pilot` reference schema.

| lane | namespace | session id | scoped | mounts | mount bytes | recall | CRUD | cross-refusal | budget | isolation | hygiene |
|---|---|---|---|---|---|---|---|---|---|---|---|
| memory-fabric | memory-fabric-foreman | `mfp047-pilot-memory-fabric-20261206T130604Z-504732d5` | True | 2 | 4123 | True | True | True | True | True | True |
| code-factory | code-factory-pm | `mfp047-pilot-code-factory-20261206T130617Z-60c88e88` | True | 2 | 4005 | True | True | True | True | True | True |
| chd | chd-foreman | `mfp047-pilot-chd-20261206T130627Z-7a5bda94` | True | 2 | 2713 | True | True | True | True | True | True |
| eduos | eduos-dexdat-com-co-foreman | `mfp047-pilot-eduos-20261206T130628Z-5810cc0e` | True | 2 | 4124 | True | True | True | True | True | True |
| auger | auger-foreman | `mfp047-pilot-auger-20261206T130630Z-6dc80058` | True | 2 | 3844 | True | True | True | True | True | True |

## Per-lane detail

### memory-fabric — `memory-fabric-foreman`

- session: `mfp047-pilot-memory-fabric-20261206T130604Z-504732d5` — spawned 2026-12-06T13:06:31+00:00 by this battery
  (a real fabric session with declared tags against the live daemon; the lane's own
  scheduler tick timestamps are listed in the AC1 note below),
- tags: project=`memory-fabric-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1939, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/memory-fabric-foreman/kinds/*"}, {"content_chars": 2184, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/memory-fabric-foreman/kinds/*"}]
- recall leg A (project-traceable recorded work, read through the lane's own memories): kinds {"None": 1, "completed": 3, "lesson": 54, "prd": 1}; traceable rows [{"kind": "prd", "board_id": null, "matched": ["README.md", "docs/acceptance-battery.md", "docs/deploy-parity.md"]}, {"kind": "completed", "board_id": "MFH-006", "matched": ["MFH-006"]}, {"kind": "completed", "board_id": "MFH-010", "matched": ["MFH-010"]}] (board ids checked against this project's own board, 76 rows seen)
- recall leg B (keyword query): `MFP-044` over `/api/search?namespace=memory-fabric-foreman` → status 200, hits 1, key `/fabric/scoped/rec_6f16eef3d7afed7e209756ed`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:222a41cc995c408d…, update:338b9a7c924e0df1…, forget:7a36acf7eb7353db…
- cross-project write into `code-factory-pm`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- zero-wire leg (local fail-closed): status refused, reason UNDECLARED_NAMESPACE, client wire calls during the attempt = 0
- budget (fabric_budget, visibility leg): visible=True, kinds=['completed', 'concept', 'config', 'event', 'lesson', 'message', 'person', 'prd', 'raw_note'], kinds_with_cap=[], ttl_classes={"durable": null, "ephemeral": 7, "working": 90}, max_revisions_per_key=5
- isolation: 2586 bytes inspected (prefetch blob = mounted content), foreign marks []
- hygiene findings: []

### code-factory — `code-factory-pm`

- session: `mfp047-pilot-code-factory-20261206T130617Z-60c88e88` — spawned 2026-12-06T13:06:31+00:00 by this battery
  (a real fabric session with declared tags against the live daemon; the lane's own
  scheduler tick timestamps are listed in the AC1 note below),
- tags: project=`code-factory-pm`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1859, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/code-factory-pm/kinds/*"}, {"content_chars": 2146, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/code-factory-pm/kinds/*"}]
- recall leg A (project-traceable recorded work, read through the lane's own memories): kinds {"completed": 3, "lesson": 51, "prd": 1}; traceable rows [{"kind": "prd", "board_id": null, "matched": ["README.md", "docs/00-INDEX.md", "docs/ACCEPTANCE-PLAN.md"]}, {"kind": "completed", "board_id": "CF-263", "matched": ["CF-263"]}, {"kind": "completed", "board_id": "CF-282", "matched": ["CF-282"]}] (board ids checked against this project's own board, 678 rows seen)
- recall leg B (keyword query): `INT-CI-20261205-02` over `/api/search?namespace=code-factory-pm` → status 200, hits 1, key `/fabric/scoped/rec_0f7f8dba464771bb8c80b7ac`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:3bcc36ccdbc3fa62…, update:02de97ec62f6d904…, forget:b09ed31f497bdb44…
- cross-project write into `chd-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- zero-wire leg (local fail-closed): status refused, reason UNDECLARED_NAMESPACE, client wire calls during the attempt = 0
- budget (fabric_budget, visibility leg): visible=True, kinds=['completed', 'concept', 'config', 'event', 'lesson', 'message', 'person', 'prd', 'raw_note'], kinds_with_cap=[], ttl_classes={"durable": null, "ephemeral": 7, "working": 90}, max_revisions_per_key=5
- isolation: 2574 bytes inspected (prefetch blob = mounted content), foreign marks []
- hygiene findings: []

### chd — `chd-foreman`

- session: `mfp047-pilot-chd-20261206T130627Z-7a5bda94` — spawned 2026-12-06T13:06:31+00:00 by this battery
  (a real fabric session with declared tags against the live daemon; the lane's own
  scheduler tick timestamps are listed in the AC1 note below),
- tags: project=`chd-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1639, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/chd-foreman/kinds/*"}, {"content_chars": 1074, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1074, "status": "applied", "uri": "duckbrain://ns/chd-foreman/kinds/*"}]
- recall leg A (project-traceable recorded work, read through the lane's own memories): kinds {"completed": 3, "lesson": 51, "prd": 1}; traceable rows [{"kind": "prd", "board_id": null, "matched": ["README.md", "docs/BUILD-SPEC.md"]}, {"kind": "completed", "board_id": "CHD-030", "matched": ["CHD-030"]}, {"kind": "completed", "board_id": "CHD-033", "matched": ["CHD-033"]}] (board ids checked against this project's own board, 36 rows seen)
- recall leg B (keyword query): `CHD-028` over `/api/search?namespace=chd-foreman` → status 200, hits 1, key `/fabric/scoped/rec_e9fabcd9f3402f574ab06293`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:ef09a4e41fd3541e…, update:e52194c0583351fe…, forget:8876acc79f577317…
- cross-project write into `eduos-dexdat-com-co-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- zero-wire leg (local fail-closed): status refused, reason UNDECLARED_NAMESPACE, client wire calls during the attempt = 0
- budget (fabric_budget, visibility leg): visible=True, kinds=['completed', 'concept', 'config', 'event', 'lesson', 'message', 'person', 'prd', 'raw_note'], kinds_with_cap=[], ttl_classes={"durable": null, "ephemeral": 7, "working": 90}, max_revisions_per_key=5
- isolation: 2440 bytes inspected (prefetch blob = mounted content), foreign marks []
- hygiene findings: []

### eduos — `eduos-dexdat-com-co-foreman`

- session: `mfp047-pilot-eduos-20261206T130628Z-5810cc0e` — spawned 2026-12-06T13:06:31+00:00 by this battery
  (a real fabric session with declared tags against the live daemon; the lane's own
  scheduler tick timestamps are listed in the AC1 note below),
- tags: project=`eduos-dexdat-com-co-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1839, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/eduos-dexdat-com-co-foreman/kinds/*"}, {"content_chars": 2285, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/eduos-dexdat-com-co-foreman/kinds/*"}]
- recall leg A (project-traceable recorded work, read through the lane's own memories): kinds {"completed": 3, "lesson": 51, "prd": 1}; traceable rows [{"kind": "prd", "board_id": null, "matched": ["README.md", "docs/README.md", "docs/alpha-device-performance.md"]}, {"kind": "completed", "board_id": "EDU-GAP-039", "matched": ["EDU-GAP-039"]}, {"kind": "completed", "board_id": "INT-CI-001", "matched": ["INT-CI-001"]}] (board ids checked against this project's own board, 170 rows seen)
- recall leg B (keyword query): `INT-CI-002` over `/api/search?namespace=eduos-dexdat-com-co-foreman` → status 200, hits 1, key `/fabric/scoped/rec_fad57d7354945c6bceb3ab61`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:f82d5868a87e709b…, update:cf716796cf186357…, forget:41158e1afd523003…
- cross-project write into `auger-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- zero-wire leg (local fail-closed): status refused, reason UNDECLARED_NAMESPACE, client wire calls during the attempt = 0
- budget (fabric_budget, visibility leg): visible=True, kinds=['completed', 'concept', 'config', 'event', 'lesson', 'message', 'person', 'prd', 'raw_note'], kinds_with_cap=[], ttl_classes={"durable": null, "ephemeral": 7, "working": 90}, max_revisions_per_key=5
- isolation: 2598 bytes inspected (prefetch blob = mounted content), foreign marks []
- hygiene findings: []

### auger — `auger-foreman`

- session: `mfp047-pilot-auger-20261206T130630Z-6dc80058` — spawned 2026-12-06T13:06:31+00:00 by this battery
  (a real fabric session with declared tags against the live daemon; the lane's own
  scheduler tick timestamps are listed in the AC1 note below),
- tags: project=`auger-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1699, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/auger-foreman/kinds/*"}, {"content_chars": 2145, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/auger-foreman/kinds/*"}]
- recall leg A (project-traceable recorded work, read through the lane's own memories): kinds {"completed": 3, "lesson": 52, "prd": 1}; traceable rows [{"kind": "prd", "board_id": null, "matched": ["README.md", "docs/DESIGN.md", "docs/ENGINE.md"]}, {"kind": "completed", "board_id": "AUG-163", "matched": ["AUG-163"]}, {"kind": "completed", "board_id": "AUG-212", "matched": ["AUG-212"]}] (board ids checked against this project's own board, 339 rows seen)
- recall leg B (keyword query): `AUG-116` over `/api/search?namespace=auger-foreman` → status 200, hits 1, key `/fabric/scoped/rec_ccc6dc49293b482432cf409b`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:6f7f755b1dd86c5b…, update:3b635a52c92b241f…, forget:58c3e2f99b3a906f…
- cross-project write into `memory-fabric-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- zero-wire leg (local fail-closed): status refused, reason UNDECLARED_NAMESPACE, client wire calls during the attempt = 0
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
