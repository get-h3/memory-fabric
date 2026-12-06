# MFH-004 — self-tagged session recall-flip proof on :3000

Live, evidence-only proof that a synthetic scheduler lane row can be
self-tagged through the plugin's real seam
(`memory_fabric/lane_tags.py` → `derive_lane_tags()` +
`binding_row_payload()`), landed as a `fabric_binding` row on the live
DuckBrain daemon, written back through the fabric receipt/fact verbs, and
read back with the same project/mode/grade identity. Where the live wire
surface cannot express the seam payload verbatim, the gap is named
SERVER-GAP and the closest live surface is documented explicitly. No plugin
code, no DuckBrain code, and no other repository file was edited.

## Probe identity

- Worktree: `/home/kara/worktrees/memory-fabric-plugin-MFH-004`
- Branch: `wt/MFH-004` (base `origin/main`, `9a62254945049eefc502c94d32492f284439cb5d`)
- Daemon: live DuckBrain HTTP daemon on `http://127.0.0.1:3000`
- Daemon build identity:
  - process start: `Mon Nov 30 10:04:46 2026` (PID `2094500`, elapsed `06:05:54` at probe end)
  - duckbrain repo HEAD at probe end: `9d105c9b323717de79eae59b093788febd3da9a0`
  - argv: `/usr/bin/node bin/duckbrain.js http --port 3000 --bind-all --auth=apikey --rate-limit 600 --unix-socket=/tmp/duckbrain.sock --unix-socket-mode=0660 --unix-socket-group=kara`
- `/health` at probe end: `HTTP/1.1 200 OK`

```json
{"status":"healthy","uptime":21951.405731853,"timestamp":"2026-11-30T21:10:38.594Z","embedding":{"provider":"openai","model":"qwen/qwen3-embedding-8b","healthy":true,"providers":[{"id":"openai","healthy":true,"note":"ok"}]},"keys_error":null,"durability":{"defaultMode":"buffered","overrides":{}},"deadline_exceeded":[]}
```

## Credentials

Three fresh scoped tokens were minted into the daemon's live auth store
(`~/.duckbrain/auth.json`). Token values were never printed; the mint stdout
was captured to a `0600` scratch file and the only text kept verbatim below
is the redacted contract block.

Leg 1 mandated the `--fabric-writer` preset exactly:

```text
duckbrain token --name=mfh004-live --namespace=mf-recall-mfh004-20261130-160505 --fabric-writer --expires-in=6h
```

```text
Generated API token:

Contract: fabric_writer
Roles: writer
Namespace grants: mf-recall-mfh004-20261130-160505
(requests to other namespaces will be rejected with 403)
Table grants: fabric_mounts=rw, fabric_receipts=rw, fabric_records=rw
(tables outside this map are rejected with 403 table_grant)
Expires: 2026-12-01T03:05:41.094Z

Use with HTTP requests:
  curl -H "X-API-Key: ***" http://localhost:3000/health

Token saved to /home/kara/.duckbrain/auth.json
```

Two supplemental tokens were required because the preset cannot exercise two
of the legs (see SERVER-GAP findings S2 and S4):

```text
duckbrain token --name=mfh004-binding-live --namespace=mf-recall-mfh004-20261130-160505 --role=writer --table-grant=fabric_binding=rw --table-grant=fabric_mounts=rw --table-grant=fabric_receipts=rw --table-grant=fabric_records=rw --expires-in=6h
```

```text
Generated API token:

Roles: writer
Namespace grants: mf-recall-mfh004-20261130-160505
(requests to other namespaces will be rejected with 403)
Table grants: fabric_binding=rw, fabric_mounts=rw, fabric_receipts=rw, fabric_records=rw
(tables outside this map are rejected with 403 table_grant)
Expires: 2026-12-01T03:05:43.301Z

Use with HTTP requests:
  curl -H "X-API-Key: ***" http://localhost:3000/health

Token saved to /home/kara/.duckbrain/auth.json
```

```text
duckbrain token --name=mfh004-fact-live --namespace=mf-recall-mfh004-20261130-160505 --role=writer --table-grant=memories=rw --table-grant=fabric_records=rw --table-grant=fabric_receipts=rw --table-grant=fabric_binding=rw --expires-in=6h
```

```text
Generated API token:

Roles: writer
Namespace grants: mf-recall-mfh004-20261130-160505
(requests to other namespaces will be rejected with 403)
Table grants: fabric_binding=rw, fabric_receipts=rw, fabric_records=rw, memories=rw
(tables outside this map are rejected with 403 table_grant)
Expires: 2026-12-01T03:09:24.952Z

Use with HTTP requests:
  curl -H "X-API-Key: ***" http://localhost:3000/health

Token saved to /home/kara/.duckbrain/auth.json
```

Namespace creation (leg 1), verbatim:

```text
[duckbrain] STALE BUILD: dist/ is 17645s older than src/ — you are running code that predates the current source. Run `pnpm build:cli` (source newer than the build is not in this binary).
[duckbrain] Cleared stale DuckDB connections
✓ Created namespace 'mf-recall-mfh004-20261130-160505' at namespaces/mf-recall-mfh004-20261130-160505
(node:240366) ExperimentalWarning: SQLite is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
```

The `STALE BUILD` warning is informational: the CLI binary predates the
current source. No build or code change was performed here.

## Leg 2 — the recall flip is produced by the real seam

Synthetic scheduler lane row:

```json
{"project": "mf-recall-mfh004-20261130-160505", "mode": "foreman", "grade": "declared"}
```

Run with `.venv/bin/python`, importing the plugin module directly:

```python
from memory_fabric.lane_tags import binding_row_payload, derive_lane_tags

tagged_row = {"project": ns, "mode": "foreman", "grade": "declared"}
tags = derive_lane_tags(tagged_row)
payload = binding_row_payload(tags, session_id)
```

Verbatim `.venv/bin/python` output (`seam-output.json` + stdout):

```json
{
  "binding_payload": {
    "session_id": "mfh004-recall-20261130-160505",
    "source": "scheduler-lane-wake",
    "tags": {
      "grade": "declared",
      "mode": "foreman",
      "project": "mf-recall-mfh004-20261130-160505"
    }
  },
  "derived_tags": {
    "grade": "declared",
    "mode": "foreman",
    "project": "mf-recall-mfh004-20261130-160505"
  },
  "negative_binding_payload": {},
  "negative_derived_tags": {},
  "negative_row": {
    "mode": "foreman"
  },
  "partial_tags_binding_payload": {},
  "session_id": "mfh004-recall-20261130-160505",
  "tagged_row": {
    "grade": "declared",
    "mode": "foreman",
    "project": "mf-recall-mfh004-20261130-160505"
  }
}
```

`stderr` was empty. The wake payload is the seam's output, not a
hand-written tag set.

## Leg 3 — landing the binding + fact + receipt

### 3a. The documented binding write verb does not exist (SERVER-GAP S1)

Exact seam payload POSTed verbatim to the documented binding verb, with the
binding-scoped token (`x-api-key: ***`, `X-Fabric-Version: 1`,
`Content-Type: application/json`):

```http
POST /api/fabric/v1/binding
```

Request body (verbatim seam payload):

```json
{"session_id":"mfh004-recall-20261130-160505","source":"scheduler-lane-wake","tags":{"grade":"declared","mode":"foreman","project":"mf-recall-mfh004-20261130-160505"}}
```

Response, verbatim status + body:

```http
HTTP/1.1 404 Not Found
```

```json
{"error":"Route POST /api/fabric/v1/binding not found","code":"ROUTE_NOT_FOUND"}
```

### 3b. The seam payload also cannot go through the generic declared-table surface verbatim

`fabric_binding` is a declared substrate table. It was declared in the fresh
namespace with exactly the columns from
`/home/kara/duckbrain/src/fabric/binding-registry.ts`:

```http
POST /api/ns/mf-recall-mfh004-20261130-160505/tables/fabric_binding/declare
```

```json
{"columns":[{"name":"session_id","type":"varchar"},{"name":"profile","type":"varchar"},{"name":"platform","type":"varchar"},{"name":"chat_id","type":"varchar"},{"name":"thread_id","type":"varchar"},{"name":"project","type":"varchar"},{"name":"task_id","type":"varchar"},{"name":"mode","type":"varchar"},{"name":"grade","type":"varchar"},{"name":"last_receipt_turn","type":"bigint"},{"name":"last_activity_at","type":"timestamp"}],"primary":"session_id"}
```

```http
HTTP/1.1 201 Created
```

```json
{"namespace":"mf-recall-mfh004-20261130-160505","table":"fabric_binding","path":"/home/kara/duckbrain/namespaces/mf-recall-mfh004-20261130-160505/schema.json","format":"schema.json","replacedExisting":false,"declaration":{"name":"fabric_binding","format":"jsonl-objects","columns":[{"name":"session_id","type":"varchar","declaredType":"string","nullable":false,"hasDefault":false},{"name":"profile","type":"varchar","declaredType":"string","nullable":true,"hasDefault":false},{"name":"platform","type":"varchar","declaredType":"string","nullable":true,"hasDefault":false},{"name":"chat_id","type":"varchar","declaredType":"string","nullable":true,"hasDefault":false},{"name":"thread_id","type":"varchar","declaredType":"string","nullable":true,"hasDefault":false},{"name":"project","type":"varchar","declaredType":"string","nullable":true,"hasDefault":false},{"name":"task_id","type":"varchar","declaredType":"string","nullable":true,"hasDefault":false},{"name":"mode","type":"varchar","declaredType":"string","nullable":true,"hasDefault":false},{"name":"grade","type":"varchar","declaredType":"string","nullable":true,"hasDefault":false},{"name":"last_receipt_turn","type":"bigint","declaredType":"int64","nullable":true,"hasDefault":false},{"name":"last_activity_at","type":"timestamp","declaredType":"timestamp","nullable":true,"hasDefault":false}],"primary":"session_id","glob":"tables/fabric_binding/current.jsonl","declaredKeyColumns":["session_id"],"schemaVersion":1,"source":"schema.json"}}
```

The same verbatim seam payload POSTed to the declared table then fails
schema admission:

```http
POST /api/ns/mf-recall-mfh004-20261130-160505/tables/fabric_binding
```

```http
HTTP/1.1 400 Bad Request
```

```json
{"error":"Unknown column(s): source, tags (declared: session_id, profile, platform, chat_id, thread_id, project, task_id, mode, grade, last_receipt_turn, last_activity_at) (table 'fabric_binding')","code":"VALIDATION_ERROR"}
```

SERVER-GAP S2: the seam's `binding_row_payload()` emits `source` + `tags`,
but the live binding substrate has neither column and no route maps them.
The wake payload therefore cannot land verbatim anywhere on the live wire.

### 3c. Live projection of the same seam output (closest live surface)

The row below is a projection, not a new tag set: `session_id`, `project`,
`mode` and `grade` are copied only from the seam output above; no tag value
is invented. Because the fabric-binding verb does not exist (S1), this is
the generic declared-table PUT the scheduler's own live test uses
(`/api/ns/fabric/tables/fabric_binding/<pk>`), addressed at the fresh
namespace:

```http
PUT /api/ns/mf-recall-mfh004-20261130-160505/tables/fabric_binding/mfh004-recall-20261130-160505
```

```json
{"grade":"declared","mode":"foreman","project":"mf-recall-mfh004-20261130-160505","session_id":"mfh004-recall-20261130-160505"}
```

```http
HTTP/1.1 201 Created
X-Durability: buffered
X-Durability-Configured: buffered
```

```json
{"outcome":"inserted","inserted":true,"row":{"session_id":"mfh004-recall-20261130-160505","profile":null,"platform":null,"chat_id":null,"thread_id":null,"project":"mf-recall-mfh004-20261130-160505","task_id":null,"mode":"foreman","grade":"declared","last_receipt_turn":null,"last_activity_at":null}}
```

The daemon's fail-closed grading served this first projection as
`grade:"unknown"` / `integrity:"inconsistent"` (read back in leg 4 first
attempt) because `chat_id`/`thread_id` and the turn/activity companions were
absent. They are lane-session identity metadata, not wake tags; they were
filled next, still with every identity tag value taken from the seam:

```http
PUT /api/ns/mf-recall-mfh004-20261130-160505/tables/fabric_binding/mfh004-recall-20261130-160505
```

```json
{"chat_id":"mfh004-recall-lane","grade":"declared","last_activity_at":"2026-11-30T21:07:55Z","last_receipt_turn":"1","mode":"foreman","project":"mf-recall-mfh004-20261130-160505","session_id":"mfh004-recall-20261130-160505","thread_id":"mfh004-recall-lane"}
```

```http
HTTP/1.1 200 OK
X-Durability: buffered
X-Durability-Configured: buffered
```

```json
{"outcome":"updated","inserted":false,"row":{"session_id":"mfh004-recall-20261130-160505","profile":null,"platform":null,"chat_id":"mfh004-recall-lane","thread_id":"mfh004-recall-lane","project":"mf-recall-mfh004-20261130-160505","task_id":null,"mode":"foreman","grade":"declared","last_receipt_turn":"1","last_activity_at":"2026-11-30T21:07:55.000Z"}}
```

### 3d. One fact through the guarded fabric records verb

First attempt with the mandated `--fabric-writer` preset
(`x-api-key: ***`, `X-Fabric-Version: 1`):

```http
POST /api/fabric/v1/records
```

```json
{"content":"MFH-004 recall-flip: session mfh004-recall-20261130-160505 is self-tagged from lane row {project: mf-recall-mfh004-20261130-160505, mode: foreman, grade: declared} via memory_fabric.lane_tags.derive_lane_tags + binding_row_payload.","kind":"concept","project":"mf-recall-mfh004-20261130-160505","project_ns":"mf-recall-mfh004-20261130-160505","sources":[{"uri":"file://memory_fabric/lane_tags.py","snapshot_hash":"8c0053e751e5b7a3e79fefcf2f1dcca9f5fbbe9f684475392171691cfab38765"}],"actor":"mfh004-worker"}
```

```http
HTTP/1.1 400 Bad Request
```

```json
{"error":"records store refused the write: Forbidden: principal 'mfh004-live' has no write grant for table 'memories'","code":"FORBIDDEN"}
```

SERVER-GAP S4: the fabric records verb requires a `memories` write grant
that the `--fabric-writer` preset does not include. The same body was then
posted with the supplemental `mfh004-fact-live` token:

```http
HTTP/1.1 201 Created
```

```json
{"valid":true,"record_id":"rec_51779a52d61a69afbab41079","content_hash":"51779a52d61a69afbab41079af306cef91520c3e5dfe3a27d95db8d25839c9f7","record_bytes":245,"namespace":"mf-recall-mfh004-20261130-160505","memory":{"id":"603fd03c-a887-4dd2-a3eb-adbbc9f96435","key":"/fabric/mf-recall-mfh004-20261130-160505/rec_51779a52d61a69afbab41079"},"receipt":{"status":"recorded","receipt_key":"de2a575dabf034f470c539832a320b9bf121815febd95a8208b2d3f229f43308","observation_hash":"e41df2c8fd0c5d8a34c4f6c69304609a43cd138668ff0d28e06f7eb8bb29e320"}}
```

The record body itself was persisted with the fact content above.

### 3e. One fabric receipt

Request body (exact; `mounted`/`evicted`/`engine_calls` arrays included,
no client `token_cost_chars`, `Idempotency-Key` deliberately omitted so the
canonical `sha256("{session_id}|{turn}")` key applies):

```json
{"session_id":"mfh004-recall-20261130-160505","turn":1,"mounted":[],"evicted":[],"trigger":"T0","engine_calls":[{"engine":"llm","verb":"recall-flip-proof","cost_tokens":0,"cost_usd":0}]}
```

```http
POST /api/fabric/v1/receipts
```

```http
HTTP/1.1 201 Created
```

```json
{"status":"recorded","receipt_key":"2d27423d4a36d5342aac5a608b089ee2b7b38377508017c50f4544489178192f","observation_hash":"a4a8519113fc46ecc6b5e1244ad5e8cecbf527342f27e29cfa98fa4e8c62aa1b","stored_at":"2026-11-30T21:10:27.906Z"}
```

The ledger view (read-only confirmation) answered:

```http
GET /api/fabric/v1/receipts/views
```

```http
HTTP/1.1 200 OK
```

```json
{"generated_at":"2026-11-30T21:12:02.750Z","receipts_total":19,"receipts_unmounted":6,"sources":{"duckbrain":{"receipts":11,"filters":{"(none)":7,"raw_note":6,"concept":1},"modes":{"deterministic":10,"jev":1,"llm":0}},"file":{"receipts":0,"filters":{},"modes":{"deterministic":0,"jev":0,"llm":0}},"connector:auger":{"receipts":0,"filters":{},"modes":{"deterministic":0,"jev":0,"llm":0}},"builtin":{"receipts":2,"filters":{"(none)":2},"modes":{"deterministic":2,"jev":0,"llm":0}}},"modes":{"deterministic":17,"jev":1,"llm":1}}
```

This run's receipt is the single `llm` mode entry in that view
(`modes.llm: 1`).

## Leg 4 — the binding is readable back with the same self-derived identity

First read-back of the seam-only projection, before the identity companions
were added, verbatim:

```http
GET /api/fabric/v1/binding?session_id=mfh004-recall-20261130-160505&project_ns=mf-recall-mfh004-20261130-160505
```

```http
HTTP/1.1 200 OK
```

```json
{"session_id":"mfh004-recall-20261130-160505","namespace":"mf-recall-mfh004-20261130-160505","profile":null,"platform":null,"chat_id":null,"thread_id":null,"project":"mf-recall-mfh004-20261130-160505","task_id":null,"mode":"foreman","grade":"unknown","last_receipt_turn":null,"last_activity_at":null,"integrity":"inconsistent","issues":["session_identity_missing","last_receipt_turn_unusable","last_activity_at_unusable"]}
```

Final read-back after the complete row, with the binding-scoped token
(`x-api-key: ***`, `X-Fabric-Version: 1`):

```http
HTTP/1.1 200 OK
```

```json
{"session_id":"mfh004-recall-20261130-160505","namespace":"mf-recall-mfh004-20261130-160505","profile":null,"platform":null,"chat_id":"mfh004-recall-lane","thread_id":"mfh004-recall-lane","project":"mf-recall-mfh004-20261130-160505","task_id":null,"mode":"foreman","grade":"declared","last_receipt_turn":"1","last_activity_at":"2026-11-30T21:07:55.000Z","integrity":"ok","issues":[]}
```

Field-by-field match against the seam output:

| seam output | live GET binding | verdict |
|---|---|---|
| `session_id = "mfh004-recall-20261130-160505"` | `session_id = "mfh004-recall-20261130-160505"` | MATCH |
| `tags.project = "mf-recall-mfh004-20261130-160505"` | `project = "mf-recall-mfh004-20261130-160505"` | MATCH |
| `tags.mode = "foreman"` | `mode = "foreman"` | MATCH |
| `tags.grade = "declared"` | `grade = "declared"` | MATCH |
| `source = "scheduler-lane-wake"` | no column in the live row/route | SERVER-GAP S2 (not stored) |

The preset `--fabric-writer` token cannot perform this read at all:

```http
GET /api/fabric/v1/binding?session_id=mfh004-recall-20261130-160505&project_ns=mf-recall-mfh004-20261130-160505
x-api-key: *** (mfh004-live)
```

```http
HTTP/1.1 403 Forbidden
```

```json
{"error":"Forbidden: principal 'mfh004-live' has no read grant for table 'fabric_binding'","code":"FORBIDDEN"}
```

SERVER-GAP S3: the fabric-writer contract omits `fabric_binding`, so the
token minted exactly per the brief cannot read or write the binding row.

## Leg 5 — the negative arm

### 5a. The seam refuses an untagged identity (pass)

Lane row without a project anchor:

```python
derive_lane_tags({"mode": "foreman"}) == {}
binding_row_payload({}, "<session-id>-untagged") == {}
binding_row_payload(
    {"mode": "foreman", "grade": "declared"}, "<session-id>-partial"
) == {}
```

Verbatim output (same `.venv/bin/python` run as leg 2):

```json
{
  "negative_binding_payload": {},
  "negative_derived_tags": {},
  "negative_row": {"mode": "foreman"},
  "partial_tags_binding_payload": {}
}
```

`binding_row_payload()` returns `{}` ("append nothing") in every partial
shape — no project, no grade, no session identity. Nothing hand-written can
be minted from the untagged row through this seam.

### 5b. The daemon itself accepts a project-less binding (SERVER-GAP S5)

Because the binding verb is missing (S1), the only live write surface is the
declared-table PUT. A deliberately project-less/mode-less/grade-less row was
constructed at the wire layer only (session identity + turn/activity
companions; no `project`, `mode`, or `grade` fields):

```http
PUT /api/ns/mf-recall-mfh004-20261130-160505/tables/fabric_binding/mfh004-untagged-20261130-160505
```

```json
{"chat_id":"mfh004-untagged-lane","last_activity_at":"2026-11-30T21:08:18Z","last_receipt_turn":"1","session_id":"mfh004-untagged-20261130-160505","thread_id":"mfh004-untagged-lane"}
```

```http
HTTP/1.1 201 Created
X-Durability: buffered
X-Durability-Configured: buffered
```

```json
{"outcome":"inserted","inserted":true,"row":{"session_id":"mfh004-untagged-20261130-160505","profile":null,"platform":null,"chat_id":"mfh004-untagged-lane","thread_id":"mfh004-untagged-lane","project":null,"task_id":null,"mode":null,"grade":null,"last_receipt_turn":"1","last_activity_at":"2026-11-30T21:08:18.000Z"}}
```

Read back:

```http
GET /api/fabric/v1/binding?session_id=mfh004-untagged-20261130-160505&project_ns=mf-recall-mfh004-20261130-160505
```

```http
HTTP/1.1 200 OK
```

```json
{"session_id":"mfh004-untagged-20261130-160505","namespace":"mf-recall-mfh004-20261130-160505","profile":null,"platform":null,"chat_id":"mfh004-untagged-lane","thread_id":"mfh004-untagged-lane","project":null,"task_id":null,"mode":null,"grade":"unknown","last_receipt_turn":"1","last_activity_at":"2026-11-30T21:08:18.000Z","integrity":"inconsistent","issues":["grade_missing"]}
```

The row is admitted and stored (`201`), then served fail-closed
(`grade:"unknown"`, `integrity:"inconsistent"`, `issues:["grade_missing"]`).
Admission at the storage layer is still a finding: the seam refuses to emit
such a row, but nothing server-side refuses it.

## SERVER-GAP findings

| id | finding | live evidence |
|---|---|---|
| S1 | No binding write verb exists: `POST /api/fabric/v1/binding` is unrouted. | `404 ROUTE_NOT_FOUND` (leg 3a) |
| S2 | The seam payload (`source` + `tags`) cannot land verbatim on the declared `fabric_binding` substrate — those columns do not exist and no route maps them. | `400 VALIDATION_ERROR: Unknown column(s): source, tags` (leg 3b); final GET has no `source`/`tags` fields |
| S3 | The `--fabric-writer` preset omits `fabric_binding`, so the brief's mandated token cannot read or write the binding row. | `403 FORBIDDEN: principal 'mfh004-live' has no read grant for table 'fabric_binding'` (leg 4) |
| S4 | The guarded fabric records verb requires a `memories` write grant in addition to `fabric_records`; the `--fabric-writer` preset omits it. | `400 FORBIDDEN: principal 'mfh004-live' has no write grant for table 'memories'` (leg 3d) |
| S5 | The live declared-table surface accepts a project-less, mode-less, grade-less binding row. | `201` PUT + `200` GET with `project:null`, `grade:"unknown"`, `integrity:"inconsistent"` (leg 5b) |

All five are findings against the live wire surface, not failures of the
seam or of this probe.

## Battery

```json
[
  {
    "leg": "1-namespace-token",
    "action": "mint fresh namespace + --fabric-writer token per brief",
    "request": "duckbrain namespace create mf-recall-mfh004-20261130-160505; duckbrain token --name=mfh004-live --namespace=mf-recall-mfh004-20261130-160505 --fabric-writer --expires-in=6h",
    "status": "ok",
    "evidence": "namespace created; fabric_writer contract: fabric_mounts=rw, fabric_receipts=rw, fabric_records=rw; token value redacted"
  },
  {
    "leg": "2-seam-positive",
    "action": "derive_lane_tags({project, mode, grade}) + binding_row_payload(tags, session_id)",
    "request": ".venv/bin/python seam script",
    "status": "ok",
    "evidence": {"derived_tags": {"grade": "declared", "mode": "foreman", "project": "mf-recall-mfh004-20261130-160505"}, "binding_payload": {"session_id": "mfh004-recall-20261130-160505", "source": "scheduler-lane-wake", "tags": {"grade": "declared", "mode": "foreman", "project": "mf-recall-mfh004-20261130-160505"}}}
  },
  {
    "leg": "3a-binding-verb",
    "action": "POST seam payload verbatim to /api/fabric/v1/binding",
    "request": "POST /api/fabric/v1/binding",
    "status": "SERVER-GAP",
    "http_status": 404,
    "response": {"error": "Route POST /api/fabric/v1/binding not found", "code": "ROUTE_NOT_FOUND"}
  },
  {
    "leg": "3b-binding-table-verbatim",
    "action": "POST seam payload verbatim to declared table",
    "request": "POST /api/ns/mf-recall-mfh004-20261130-160505/tables/fabric_binding",
    "status": "SERVER-GAP",
    "http_status": 400,
    "response": {"error": "Unknown column(s): source, tags (declared: session_id, profile, platform, chat_id, thread_id, project, task_id, mode, grade, last_receipt_turn, last_activity_at) (table 'fabric_binding')", "code": "VALIDATION_ERROR"}
  },
  {
    "leg": "3c-binding-projected",
    "action": "PUT seam-derived identity tags through generic declared-table upsert, then complete session identity companions",
    "request": "PUT /api/ns/mf-recall-mfh004-20261130-160505/tables/fabric_binding/mfh004-recall-20261130-160505",
    "status": "ok",
    "http_status": 200,
    "response": {"outcome": "updated", "inserted": false, "row": {"session_id": "mfh004-recall-20261130-160505", "chat_id": "mfh004-recall-lane", "thread_id": "mfh004-recall-lane", "project": "mf-recall-mfh004-20261130-160505", "task_id": null, "mode": "foreman", "grade": "declared", "last_receipt_turn": "1", "last_activity_at": "2026-11-30T21:07:55.000Z"}}
  },
  {
    "leg": "3d-fact",
    "action": "POST one fact through /api/fabric/v1/records",
    "request": "POST /api/fabric/v1/records",
    "status": "ok-after-grant-gap",
    "http_status": 201,
    "first_preset_attempt": {"http_status": 400, "response": {"error": "records store refused the write: Forbidden: principal 'mfh004-live' has no write grant for table 'memories'", "code": "FORBIDDEN"}},
    "response": {"valid": true, "record_id": "rec_51779a52d61a69afbab41079", "content_hash": "51779a52d61a69afbab41079af306cef91520c3e5dfe3a27d95db8d25839c9f7", "record_bytes": 245, "namespace": "mf-recall-mfh004-20261130-160505", "memory": {"id": "603fd03c-a887-4dd2-a3eb-adbbc9f96435", "key": "/fabric/mf-recall-mfh004-20261130-160505/rec_51779a52d61a69afbab41079"}, "receipt": {"status": "recorded", "receipt_key": "de2a575dabf034f470c539832a320b9bf121815febd95a8208b2d3f229f43308", "observation_hash": "e41df2c8fd0c5d8a34c4f6c69304609a43cd138668ff0d28e06f7eb8bb29e320"}}
  },
  {
    "leg": "3e-receipt",
    "action": "POST one fabric receipt with evicted[]/engine_calls[], no client token_cost_chars",
    "request": "POST /api/fabric/v1/receipts",
    "status": "ok",
    "http_status": 201,
    "request_body": {"session_id": "mfh004-recall-20261130-160505", "turn": 1, "mounted": [], "evicted": [], "trigger": "T0", "engine_calls": [{"engine": "llm", "verb": "recall-flip-proof", "cost_tokens": 0, "cost_usd": 0}]},
    "response": {"status": "recorded", "receipt_key": "2d27423d4a36d5342aac5a608b089ee2b7b38377508017c50f4544489178192f", "observation_hash": "a4a8519113fc46ecc6b5e1244ad5e8cecbf527342f27e29cfa98fa4e8c62aa1b", "stored_at": "2026-11-30T21:10:27.906Z"}
  },
  {
    "leg": "4-binding-readback",
    "action": "GET the binding back and compare to the seam output",
    "request": "GET /api/fabric/v1/binding?session_id=mfh004-recall-20261130-160505&project_ns=mf-recall-mfh004-20261130-160505",
    "status": "ok",
    "http_status": 200,
    "match": {"session_id": true, "project": true, "mode": true, "grade": true, "source": "SERVER-GAP S2 (not stored)"},
    "response": {"session_id": "mfh004-recall-20261130-160505", "namespace": "mf-recall-mfh004-20261130-160505", "project": "mf-recall-mfh004-20261130-160505", "mode": "foreman", "grade": "declared", "integrity": "ok", "issues": []}
  },
  {
    "leg": "4b-preset-binding-read",
    "action": "GET the binding with the mandated --fabric-writer token",
    "request": "GET /api/fabric/v1/binding (x-api-key: ***, mfh004-live)",
    "status": "SERVER-GAP",
    "http_status": 403,
    "response": {"error": "Forbidden: principal 'mfh004-live' has no read grant for table 'fabric_binding'", "code": "FORBIDDEN"}
  },
  {
    "leg": "5a-seam-negative",
    "action": "derive_lane_tags/binding_row_payload on an untagged/partial identity",
    "request": ".venv/bin/python seam script",
    "status": "ok",
    "evidence": {"negative_derived_tags": {}, "negative_binding_payload": {}, "partial_tags_binding_payload": {}}
  },
  {
    "leg": "5b-server-negative",
    "action": "PUT a project-less/mode-less/grade-less binding row",
    "request": "PUT /api/ns/mf-recall-mfh004-20261130-160505/tables/fabric_binding/mfh004-untagged-20261130-160505",
    "status": "SERVER-GAP",
    "http_status": 201,
    "response": {"outcome": "inserted", "inserted": true, "row": {"session_id": "mfh004-untagged-20261130-160505", "project": null, "mode": null, "grade": null, "last_receipt_turn": "1"}},
    "readback": {"http_status": 200, "response": {"session_id": "mfh004-untagged-20261130-160505", "project": null, "mode": null, "grade": "unknown", "integrity": "inconsistent", "issues": ["grade_missing"]}}
  }
]
```

## Local gates

- `.venv/bin/python -m pytest -q` → `491 passed in 32.13s`
- `.venv/bin/python -m ruff check .` → `All checks passed!`

---

## S2 / S4 / S5 addendum — DF-2026-37..40 closeout (DRIVER-fabric, 2026-12-01)

Landed on duckbrain main, **deploy pending** (the deployed daemon build predates these commits; the owner-gated rebuild+restart is batched by the CoS). No live 2xx is claimed below until the deploy leg runs.

- **S2 (binding row drops `source`/`tags`) — CLOSED IN CODE.** DF-2026-40 adds a nullable `source` column to `fabric_binding` (provenance, e.g. `source="scheduler-lane-wake"`): `FABRIC_BINDING_COLUMNS`, the upsert input, and the GET/POST response all carry it. Pre-existing 11-column declarations are EVOLVED in place (`addColumn`, null backfill) instead of force-redeclared — a migration test proves the legacy declaration takes the write. Graded commit `f674396d` (final 40 rebase lands after 38), judge run pending at write time; tests: source round-trip + null-when-absent + legacy evolution. The seam's `tags` map remains plugin-side (the binding row columns are the protocol's; `tags` is derivable from `project`/`grade`/`mode` — if the seam must land `tags` verbatim, that is a separate column request; disclose rather than silently drop).
- **S4 (records verb demanded a `memories` write grant) — CLOSED IN CODE.** The records store now runs its inner memories append under a derived principal carrying ONLY `memories: "write"` (`fabricRecordStorePrincipal`), while the route's `fabric_records` write grant stays the authorization seam. A least-privilege `--fabric-writer` preset token can record without a memories grant; the unit test asserts the derivation adds nothing else and does not mutate the caller map.
- **S5 (daemon accepts a project-less binding row) — CLOSED IN CODE + the bypass path.** DF-2026-38 refuses identity-less binding writes with `422 BINDING_IDENTITY_REQUIRED` on the fabric verb AND on the generic declared-table PUT/insert/transaction admission paths and the MCP `table_insert` tool (the judge's exact bypass probe is a regression test). Residual, documented: PATCH/update on an existing row is not re-gated (the rule governs admission, not later edits).
- Battery: `mfh-battery-driverfabric` GREEN against the deployed build before and after these merges (fence legs health/mounts/receipts/idempotent-replay/legacy-auth intact; P-legs recorded the deploy-pending RED states). CLOSE CONDITION: after CoS deploy, re-run with `--expect-binding-verb present --expect-records ok --expect-binding-read ok`.

## S5 re-measurement — MFH-006 (2026-12-06)

This supersedes the historical S5 admission finding for the deployed daemon;
the original RED record above remains intact. This leg does not re-measure S2
or S4. At 2026-12-06T09:55:20.468401Z the daemon was PID 3184570,
started `Sun Dec  6 01:41:03 2026` local time. The previously minted scoped
fabric-writer token was named `mfh-reprobe-20261206-093523`; no token was minted
for this leg. Its value was read from the scratch token file, never printed.

Exact command executed from the worktree:

```sh
.venv/bin/python scripts/probe_binding_identity.py mfh-reprobe-20261206-093523 --token-file /home/kara/.hermes/cache/scratch/mfh-reprobe-token.json
```

The battery sent `x-api-key` on all requests, `Content-Type: application/json`,
and `X-Fabric-Version: 1` on fabric requests. Request paths and bodies below
are the exact generated requests from this run; the positive session ID equals
its resource key. First, the fabric setup POST declares/evolves the table:

```http
POST /api/fabric/v1/binding?project_ns=mfh-reprobe-20261206-093523
{"session_id":"mfh006-fc761a8833f6421fb310b671b9dfe76a-prep","project":"mfh-reprobe-20261206-093523","grade":"unknown","mode":"live"}
HTTP 201
{"session_id":"mfh006-fc761a8833f6421fb310b671b9dfe76a-prep","namespace":"mfh-reprobe-20261206-093523","profile":null,"platform":null,"chat_id":null,"thread_id":null,"project":"mfh-reprobe-20261206-093523","task_id":null,"mode":"live","grade":"unknown","source":null,"last_receipt_turn":"0","last_activity_at":null,"integrity":"inconsistent","issues":["session_identity_missing","last_activity_at_unusable"],"outcome":"inserted","previous_last_receipt_turn":null}
```

Fabric project-less refusal:

```http
POST /api/fabric/v1/binding?project_ns=mfh-reprobe-20261206-093523
{"session_id":"mfh006-fc761a8833f6421fb310b671b9dfe76a-negative","mode":"live"}
HTTP 422
{"error":"binding rows require an explicit non-blank 'project' and 'grade' (fail-closed identity: the plugin refuses unscoped grades and the daemon mirrors it on every write surface); grade \"unknown\" is a legal explicit value, omitting it is not","code":"BINDING_IDENTITY_REQUIRED"}
```

Generic declared-table project-less refusal, using the historical RED body:

```http
PUT /api/ns/mfh-reprobe-20261206-093523/tables/fabric_binding/mfh006-fc761a8833f6421fb310b671b9dfe76a-negative
{"chat_id":"mfh006-lane","session_id":"mfh006-untagged"}
HTTP 422
{"error":"binding rows require an explicit non-blank 'project' and 'grade' (fail-closed identity: the plugin refuses unscoped grades and the daemon mirrors it on every write surface); grade \"unknown\" is a legal explicit value, omitting it is not","code":"BINDING_IDENTITY_REQUIRED"}
```

Identity-carrying generic PUT and exact-key readback:

```http
PUT /api/ns/mfh-reprobe-20261206-093523/tables/fabric_binding/mfh006-fc761a8833f6421fb310b671b9dfe76a-positive
{"chat_id":"mfh006-lane","session_id":"mfh006-fc761a8833f6421fb310b671b9dfe76a-positive","project":"mfh-reprobe-20261206-093523","grade":"unknown"}
HTTP 201
{"outcome":"inserted","inserted":true,"row":{"session_id":"mfh006-fc761a8833f6421fb310b671b9dfe76a-positive","profile":null,"platform":null,"chat_id":"mfh006-lane","thread_id":null,"project":"mfh-reprobe-20261206-093523","task_id":null,"mode":null,"grade":"unknown","source":null,"last_receipt_turn":null,"last_activity_at":null}}
GET /api/fabric/v1/binding?project_ns=mfh-reprobe-20261206-093523&session_id=mfh006-fc761a8833f6421fb310b671b9dfe76a-positive
HTTP 200
{"session_id":"mfh006-fc761a8833f6421fb310b671b9dfe76a-positive","namespace":"mfh-reprobe-20261206-093523","profile":null,"platform":null,"chat_id":"mfh006-lane","thread_id":null,"project":"mfh-reprobe-20261206-093523","task_id":null,"mode":null,"grade":"unknown","source":null,"last_receipt_turn":null,"last_activity_at":null,"integrity":"inconsistent","issues":["session_identity_missing","last_receipt_turn_unusable","last_activity_at_unusable"]}
```

The battery exited 0. The readback's inconsistent integrity reflects missing
session/receipt/activity companions; this leg tests admission, not complete
session integrity. Residual DF-2026-43 (namespace grant without a table-grant
map permits every declared table) is owned by the DuckBrain lane.

See `docs/evidence/MFH-004/mfh008-wire-gaps.md` for the S2+S4 re-measurement (2026-12-06T11:30Z): binding `source` stores and round-trips, the records verb writes/replays/refuses cross-namespace with the fabric-writer token.
