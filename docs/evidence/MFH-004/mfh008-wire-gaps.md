## S2 + S4 re-measurement at the deployed daemon (MFH-008, 2026-12-06T11:30Z)

The two wire-surface gaps this row was filed for were both re-measured against
the running daemon (pid 3184570, started 2026-12-06T06:41:03Z) with the
least-privilege token `mfh-reprobe-20261206-093523` (role `writer`, namespace
`mfh-reprobe-20261206-093523` only; `tableGrants` = `fabric_mounts`,
`fabric_receipts`, `fabric_records`, `fabric_binding`, all `rw`). Token values
are read from a file and are never printed here.

### S2 — the binding row carries `source` (column exists, round-trip proven)

```http
POST /api/fabric/v1/binding?project_ns=mfh-reprobe-20261206-093523
{"session_id":"mfh008-1796556506-s2b","project":"mfh-reprobe-20261206-093523","grade":"verified","mode":"live","chat_id":"mfh008-1796556506-s2b-chat","thread_id":"mfh008-1796556506-s2b-thread","source":"scheduler-lane-wake"}
HTTP 201
{"session_id":"mfh008-1796556506-s2b","namespace":"mfh-reprobe-20261206-093523","profile":null,"platform":null,"chat_id":"mfh008-1796556506-s2b-chat","thread_id":"mfh008-1796556506-s2b-thread","project":"mfh-reprobe-20261206-093523","task_id":null,"mode":"live","grade":"unknown","source":"scheduler-lane-wake","last_receipt_turn":"0","last_activity_at":null,"integrity":"inconsistent","issues":["last_activity_at_unusable"],"outcome":"inserted","previous_last_receipt_turn":null}

GET /api/fabric/v1/binding?project_ns=mfh-reprobe-20261206-093523&session_id=mfh008-1796556506-s2b
HTTP 200
{"session_id":"mfh008-1796556506-s2b","namespace":"mfh-reprobe-20261206-093523","profile":null,"platform":null,"chat_id":"mfh008-1796556506-s2b-chat","thread_id":"mfh008-1796556506-s2b-thread","project":"mfh-reprobe-20261206-093523","task_id":null,"mode":"live","grade":"unknown","source":"scheduler-lane-wake","last_receipt_turn":"0","last_activity_at":null,"integrity":"inconsistent","issues":["last_activity_at_unusable"]}
```

`source` is stored (`"source":"scheduler-lane-wake"` on the write response) and
round-trips on the readback, so the S2 half of this row is closed: the drop was
a *deployment* gap, not a schema gap. Two facts a reader must not mistake:

- `grade` was posted as `"verified"` and came back `"unknown"`. That downgrade
  is the pre-existing derivation residual (`last_activity_at_unusable`); this
  leg proves `source` round-trips, nothing about grade derivation.
- Omitting `thread_id` while keeping `chat_id` produced `HTTP 422` on the same
  body and path; adding it produced `201`. That conditional admission is a
  separate observation, not part of this row's acceptance.

### S4 — the records verb works with the fabric-writer token (no `memories` grant)

```http
POST /api/fabric/v1/records
{"project_ns":"mfh-reprobe-20261206-093523","project":"mfh-reprobe-20261206-093523","kind":"raw_note","content":"MFH-008 S4 measurement record mfh008-1796556429-record","key":"mfh008-1796556429-record"}
HTTP 201
{"record_id":"rec_0d5d2358a68c23a615619129","content_hash":"0d5d2358a68c23a6156191298098abd4b50f7dad2121727cd474e520b6687eab","receipt":{"status":"recorded","receipt_key":"112c9111480116c926c5185856a90e2b5f0c04d8d41a9cdaa51c58633d306117","observation_hash":"ccdbd0df81e13b846e96085fdcd91b09a4bfe9c5191dd325e14b6e612df41d01"}}

POST /api/fabric/v1/records   (identical body, replay)
HTTP 200
{"record_id":"rec_0d5d2358a68c23a615619129","receipt":{"status":"duplicate","receipt_key":"112c9111480116c926c5185856a90e2b5f0c04d8d41a9cdaa51c58633d306117","observation_hash":"ccdbd0df81e13b846e96085fdcd91b09a4bfe9c5191dd325e14b6e612df41d01"}}

POST /api/fabric/v1/records   (project_ns=other-ns, negative control)
HTTP 403
{"error":"Forbidden: token 'mfh-reprobe-20261206-093523' has no grant for namespace 'other-ns'","code":"FORBIDDEN","reason":"namespace_scope"}
```

The token carries `fabric_records: rw` and no `memories` grant, so the S4 gap
(records verb requiring a memories write grant) is closed on the deployed
daemon: write succeeds, replay is idempotent by content hash, and a
cross-namespace write is refused with `namespace_scope`.

Residual carried forward: the write-once namespace accumulates rows (this row
adds two more), and the daemon's `grade` derivation still reports `unknown` for
rows whose `last_activity_at` is unusable — both are duckbrain-lane residuals
(DF-2026-43 family), not plugin defects.
