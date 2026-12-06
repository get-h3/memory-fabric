# MFP-047 — five-lane live fleet rollout

Battery: `scripts/pilot_rollout.py` (raw wire, exact HTTP status codes).
Report: `docs/evidence/MFP-047/pilot-report.json` sha256 `f2f5844f357bb60a9add4621d4a5f47779e30c77ca66da871f44cb40db0c2557`.
Generated: 2026-12-06T12:23:04+00:00.
Overall: **PASS** — 5/5 pilots green.

Seeding: `scripts/preload_projects.py --apply` per lane, one least-privilege token per
lane (`--fabric-writer` for the scoped-records writes; role-writer no-map token for the
memories read path, because the fabric-writer preset deliberately excludes the `memories`
grant — duckbrain SERVER-GAP S4). Namespaces `auger-foreman` and
`eduos-dexdat-com-co-foreman` did not exist and were created; `fabric_mounts` was declared
in all five from the `fabric-pilot` reference schema.

| lane | namespace | session id | scoped | mounts | mount bytes | recall | CRUD | cross-refusal | budget | isolation | hygiene |
|---|---|---|---|---|---|---|---|---|---|---|---|
| memory-fabric | memory-fabric-foreman | `mfp047-pilot-memory-fabric-20261206T122258Z-63aa76ab` | True | 2 | 4123 | True | True | True | True | True | True |
| code-factory | code-factory-pm | `mfp047-pilot-code-factory-20261206T122259Z-5d4bfd3e` | True | 2 | 4005 | True | True | True | True | True | True |
| chd | chd-foreman | `mfp047-pilot-chd-20261206T122300Z-6ab8ef2b` | True | 2 | 2713 | True | True | True | True | True | True |
| eduos | eduos-dexdat-com-co-foreman | `mfp047-pilot-eduos-20261206T122302Z-bbc43173` | True | 2 | 4124 | True | True | True | True | True | True |
| auger | auger-foreman | `mfp047-pilot-auger-20261206T122303Z-f65da840` | True | 2 | 3844 | True | True | True | True | True | True |

## Per-lane detail

### memory-fabric — `memory-fabric-foreman`

- session: `mfp047-pilot-memory-fabric-20261206T122258Z-63aa76ab` (spawned 2026-12-06T12:23:04+00:00 by the foreman battery;
  the scheduler lanes for these projects are owner-disabled, so this is a real fabric
  session with declared tags rather than a scheduler-spawned one — see the AC1 note).
- tags: project=`memory-fabric-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1939, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/memory-fabric-foreman/kinds/*"}, {"content_chars": 2184, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/memory-fabric-foreman/kinds/*"}]
- recall: query `MFP-044` over `/api/search?namespace=memory-fabric-foreman` → status 200, hits 1, key `/fabric/scoped/rec_6f16eef3d7afed7e209756ed`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:19c2016cf261ff4a…, update:06d0e227fd879e99…, forget:17f52ffe7c8231b1…
- cross-project write into `code-factory-pm`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- budget (fabric_budget): enforced=True
- isolation marks in mount text: []
- hygiene findings: []

### code-factory — `code-factory-pm`

- session: `mfp047-pilot-code-factory-20261206T122259Z-5d4bfd3e` (spawned 2026-12-06T12:23:04+00:00 by the foreman battery;
  the scheduler lanes for these projects are owner-disabled, so this is a real fabric
  session with declared tags rather than a scheduler-spawned one — see the AC1 note).
- tags: project=`code-factory-pm`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1859, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/code-factory-pm/kinds/*"}, {"content_chars": 2146, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/code-factory-pm/kinds/*"}]
- recall: query `INT-CI-20261205-02` over `/api/search?namespace=code-factory-pm` → status 200, hits 1, key `/fabric/scoped/rec_0f7f8dba464771bb8c80b7ac`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:c2db1c78ff017ecf…, update:049fe000713e0d72…, forget:8eebcae86970ecec…
- cross-project write into `chd-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- budget (fabric_budget): enforced=True
- isolation marks in mount text: []
- hygiene findings: []

### chd — `chd-foreman`

- session: `mfp047-pilot-chd-20261206T122300Z-6ab8ef2b` (spawned 2026-12-06T12:23:04+00:00 by the foreman battery;
  the scheduler lanes for these projects are owner-disabled, so this is a real fabric
  session with declared tags rather than a scheduler-spawned one — see the AC1 note).
- tags: project=`chd-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1639, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/chd-foreman/kinds/*"}, {"content_chars": 1074, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1074, "status": "applied", "uri": "duckbrain://ns/chd-foreman/kinds/*"}]
- recall: query `CHD-028` over `/api/search?namespace=chd-foreman` → status 200, hits 1, key `/fabric/scoped/rec_e9fabcd9f3402f574ab06293`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:d6685861ea9a0686…, update:a58c25becbba96c2…, forget:a273c5174091b7df…
- cross-project write into `eduos-dexdat-com-co-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- budget (fabric_budget): enforced=True
- isolation marks in mount text: []
- hygiene findings: []

### eduos — `eduos-dexdat-com-co-foreman`

- session: `mfp047-pilot-eduos-20261206T122302Z-bbc43173` (spawned 2026-12-06T12:23:04+00:00 by the foreman battery;
  the scheduler lanes for these projects are owner-disabled, so this is a real fabric
  session with declared tags rather than a scheduler-spawned one — see the AC1 note).
- tags: project=`eduos-dexdat-com-co-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1839, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/eduos-dexdat-com-co-foreman/kinds/*"}, {"content_chars": 2285, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/eduos-dexdat-com-co-foreman/kinds/*"}]
- recall: query `INT-CI-002` over `/api/search?namespace=eduos-dexdat-com-co-foreman` → status 200, hits 1, key `/fabric/scoped/rec_fad57d7354945c6bceb3ab61`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:001e74eb3992c7f1…, update:a02acc35a09defb0…, forget:6281865dfaa97b04…
- cross-project write into `auger-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- budget (fabric_budget): enforced=True
- isolation marks in mount text: []
- hygiene findings: []

### auger — `auger-foreman`

- session: `mfp047-pilot-auger-20261206T122303Z-f65da840` (spawned 2026-12-06T12:23:04+00:00 by the foreman battery;
  the scheduler lanes for these projects are owner-disabled, so this is a real fabric
  session with declared tags rather than a scheduler-spawned one — see the AC1 note).
- tags: project=`auger-foreman`, grade=`declared`, task_id=MFP-047, mode=verification
- mounts: [{"content_chars": 1699, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/auger-foreman/kinds/*"}, {"content_chars": 2145, "detail": "duckbrain read ok: GET /api/memories (1 record(s), 1 content line(s), limit=50)", "served_chars": 1200, "status": "applied", "uri": "duckbrain://ns/auger-foreman/kinds/*"}]
- recall: query `AUG-116` over `/api/search?namespace=auger-foreman` → status 200, hits 1, key `/fabric/scoped/rec_ccc6dc49293b482432cf409b`
- CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 → read-after-forget=410
- receipts: create:34b7d2cb8930f34f…, update:056a0f2321ff241d…, forget:691cdbdf242ecb96…
- cross-project write into `memory-fabric-foreman`: status 403 code=FORBIDDEN reason=namespace_scope; residue read 404
- budget (fabric_budget): enforced=True
- isolation marks in mount text: []
- hygiene findings: []

## Notes and disclosed deltas

- AC1: lane ids, canonical namespaces and session ids are recorded above. The *scheduler*
  spawn time is NOT available for these five families: `memory-fabric-foreman`,
  `code-factory-pm`, `chd-foreman`, `eduos.dexdat.com.co-foreman` and `auger-foreman` are
  `enabled = false` in `/home/kara/.hermes/fleet.toml`, and enabling scheduler lanes is
  owner-gated (DRIVER rule 11). The sessions above are real fabric sessions with declared
  tags, spawned by this battery — not scheduler spawns. Recorded as a delta, not as green.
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
