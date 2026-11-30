# MFH-002 — live server contract probe (schema drift hardening, 2026-11-30)

Evidence-first measurement of the DuckBrain daemon's real `/api/fabric/v1` schema
enforcement, before any plugin alignment. All probes ran against the LIVE daemon.

## Probe environment

- Host: kara (daemon localhost:3000, mirror 100.99.183.108:3000).
- Build identity: daemon `ps -o lstart=` → `Mon Nov 30 14:25:46 2026`; duckbrain
  repo HEAD at probe time: `cd1febb8 chore(board): close DF-2026-36 guarded
  fabric write — landed 2cd45274 (2026-11-30)`.
- Credential: minted fresh, scoped, NOT shown anywhere in this file:

  ```
  duckbrain token --name=mfh002-probe --namespace=mf-h002-probe-1130 \
      --fabric-writer --expires-in=6h     # value written to a 0600 scratch file
  ```

  The `--fabric-writer` preset (DF-2026-29) grants role writer +
  `fabric_mounts`/`fabric_receipts`/`fabric_records` rw for the namespace
  `mf-h002-probe-1130` (created with `duckbrain namespace create` for the probe).
- Headers on every probe below (shown once; `$MFHB_TOKEN` = token value, redacted):
  `x-api-key: $MFHB_TOKEN`, `X-Fabric-Version: 1`, `Content-Type: application/json`,
  plus `Idempotency-Key` per request.

## Raw probe evidence

Verbatim curl (token and `-w` status line included; the bearer value redacted) and
the raw response bodies, unedited.

### (A) receipts: `evicted[]` missing → 400 with a NAMED error code

```console
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-r-noevict' \
    --data '{"session_id":"mfh-002-probe-a","turn":1,"trigger":"T0","mounted":[],"engine_calls":[],"hold_ms":0}' \
    http://127.0.0.1:3000/api/fabric/v1/receipts
{"error":"evicted: Invalid input: expected array, received undefined","code":"VALIDATION_ERROR"}
HTTP=400
```

### (B) receipts: `engine_calls[]` missing → 400 with a NAMED error code

```console
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-r-nocalls' \
    --data '{"session_id":"mfh-002-probe-a","turn":2,"trigger":"T0","mounted":[],"evicted":[],"hold_ms":0}' \
    http://127.0.0.1:3000/api/fabric/v1/receipts
{"error":"engine_calls: Invalid input: expected array, received undefined","code":"VALIDATION_ERROR"}
HTTP=400
```

### (C) receipts: further named 400 refusals (schema shape, quoted verbatim)

```console
$ # trigger outside the closed enum T0|T1|T2|T3|T5|T7
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-r-badtrig' \
    --data '{"session_id":"mfh-002-probe-b","turn":5,"trigger":"reslice","mounted":[],"evicted":[],"engine_calls":[],"hold_ms":0}' \
    http://127.0.0.1:3000/api/fabric/v1/receipts
{"error":"trigger: Invalid option: expected one of \"T0\"|\"T1\"|\"T2\"|\"T3\"|\"T5\"|\"T7\"","code":"VALIDATION_ERROR"}
HTTP=400

$ # engine_calls[0].engine outside the closed enum jev|llm
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-r-badeng' \
    --data '{"session_id":"mfh-002-probe-b","turn":7,"trigger":"T2","mounted":[],"evicted":[],"engine_calls":[{"engine":"bogus","verb":"x","cost_tokens":0,"cost_usd":0.0,"verdict_ref":"r"}],"hold_ms":0}' \
    http://127.0.0.1:3000/api/fabric/v1/receipts
{"error":"engine_calls.0.engine: Invalid option: expected one of \"jev\"|\"llm\"","code":"VALIDATION_ERROR"}
HTTP=400

$ # session_id empty string
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-r-emptysess' \
    --data '{"session_id":"","turn":6,"trigger":"T0","mounted":[],"evicted":[],"engine_calls":[],"hold_ms":0}' \
    http://127.0.0.1:3000/api/fabric/v1/receipts
{"error":"session_id: Too small: expected string to have >=1 characters","code":"VALIDATION_ERROR"}
HTTP=400

$ # turn negative
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-r-negturn' \
    --data '{"session_id":"mfh-002-probe-b","turn":-1,"trigger":"T0","mounted":[],"evicted":[],"engine_calls":[],"hold_ms":0}' \
    http://127.0.0.1:3000/api/fabric/v1/receipts
{"error":"turn: Too small: expected number to be >=0","code":"VALIDATION_ERROR"}
HTTP=400
```

### (D) mounts: client-supplied `token_cost_chars` → 422 SCHEMA (delta chars server-owned)

```console
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-m-abs' \
    --data '{"session_id":"mfh-002-probe-a","turn":1,"project_ns":"mf-h002-probe-1130","mounts":[{"uri":"duckbrain://ns/mf-h002-probe-1130/kinds/*","slice":"head","pinned":false,"source_rule":"recent-5","token_cost_chars":120}],"unmounts":[],"reslices":[]}' \
    http://127.0.0.1:3000/api/fabric/v1/mounts
{"error":"mounts[0].token_cost_chars is server-owned: send delta_chars (the server applies the arithmetic)","code":"SCHEMA"}
HTTP=422
```

### (E) receipts: a `token_cost_chars` field on the RECEIPT body is NOT refused

```console
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-r-tcc' \
    --data '{"session_id":"mfh-002-probe-b","turn":1,"trigger":"T1","mounted":[],"evicted":[],"engine_calls":[],"hold_ms":0,"token_cost_chars":500}' \
    http://127.0.0.1:3000/api/fabric/v1/receipts
{"status":"recorded","receipt_key":"6b597bf6e3182308b917c07ccb28a9858cbdc3a5186b13a3c4bdec0b3e8ab34e","observation_hash":"7344c4f2008f755cfcb76a96eedf3948a06e718df601b252af81bd257e948be6","stored_at":"2026-11-30T19:39:22.461Z"}
HTTP=201
```

    Read (E) carefully: the 422 SCHEMA lives on the MOUNTS body (each
    `mounts[]` entry), not on the receipt envelope. A receipt carrying an
    extra scalar field is still recorded (201) — the receipt schema is
    additive-tolerant where the mount entry is strict.

    The MFH-002 row phrased the drift as "a receipt/body with token_cost_chars
    mismatches rejects with 422 SCHEMA"; the live wire rejects it ONLY when the
    field rides a `mounts[]` entry. The plugin law (never send the absolute) is
    unchanged; the probe surface just lives one call earlier.

### (F) mounts: accepted shape (delta_chars, negative delta → per-row BUDGET_FLOOR rejection)

```console
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-m-delta2' \
    --data '{"session_id":"mfh-002-probe-a","turn":2,"project_ns":"mf-h002-probe-1130","mounts":[{"uri":"duckbrain://ns/mf-h002-probe-1130/kinds/*","slice":"head","pinned":false,"source_rule":"recent-5","delta_chars":0}],"unmounts":[],"reslices":[]}' \
    http://127.0.0.1:3000/api/fabric/v1/mounts
{"applied":1,"rejected":[],"table_version":1,"project_ns":"mf-h002-probe-1130","table":"fabric_mounts","unmounted":0,"resliced":0,"durability":"buffered"}
HTTP=200

$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-m-nodelta' \
    --data '{"session_id":"mfh-002-probe-a","turn":4,"project_ns":"mf-h002-probe-1130","mounts":[{"uri":"duckbrain://ns/mf-h002-probe-1130/kinds/*","slice":"head","pinned":false,"source_rule":"recent-5"}],"unmounts":[],"reslices":[]}' \
    http://127.0.0.1:3000/api/fabric/v1/mounts
{"applied":1,"rejected":[],"table_version":1,"project_ns":"mf-h002-probe-1130","table":"fabric_mounts","unmounted":0,"resliced":0,"durability":"buffered"}
HTTP=200

$ # delta_chars=-42 with current budget 0: the ROW is rejected in-band, not the call
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-m-neg' \
    --data '{"session_id":"mfh-002-probe-a","turn":3,"project_ns":"mf-h002-probe-1130","mounts":[{"uri":"duckbrain://ns/mf-h002-probe-1130/kinds/*","slice":"head","pinned":false,"source_rule":"recent-5","delta_chars":-42}],"unmounts":[],"reslices":[]}' \
    http://127.0.0.1:3000/api/fabric/v1/mounts
{"applied":0,"rejected":[{"uri":"duckbrain://ns/mf-h002-probe-1130/kinds/*","reason":"BUDGET_FLOOR","detail":"delta_chars -42 would drive slice 'head' below zero (current 0)"}],"table_version":1,"project_ns":"mf-h002-probe-1130","table":"fabric_mounts","unmounted":0,"resliced":0,"durability":"none"}
HTTP=200
```

Read (F) carefully: `mounts[]` entries carrying `"token_cost_chars":120` are
refused 422 SCHEMA outright, whereas `delta_chars` is the accepted (signed)
field; the delta itself defaults server-side when absent.

```console
$ # no project_ns: 403 grant denial (namespace '') — wire-contract law re-confirmed
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-m-nons' \
    --data '{"session_id":"mfh-002-probe-a","turn":1,"mounts":[{"uri":"duckbrain://ns/mf-h002-probe-1130/kinds/*","slice":"head","pinned":false,"source_rule":"recent-5","delta_chars":0}],"unmounts":[],"reslices":[]}' \
    http://127.0.0.1:3000/api/fabric/v1/mounts
{"error":"Forbidden: token 'mfh002-probe' has no grant for namespace ''"}
HTTP=403

$ # binding read with the --fabric-writer preset: 403 FORBIDDEN (no fabric_binding read grant)
$ curl -s -w '\nHTTP=%{http_code}\n' \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    'http://127.0.0.1:3000/api/fabric/v1/binding?session_id=mfh-002-probe-a&project_ns=mf-h002-probe-1130'
{"error":"Forbidden: principal 'mfh002-probe' has no read grant for table 'fabric_binding'","code":"FORBIDDEN"}
HTTP=403
```

### (G) receipts: accepted shapes (full + minimal), and identical replay

```console
$ # full body with pack_hash and a populated engine_calls entry
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-r-full' \
    --data '{"session_id":"mfh-002-probe-a","turn":3,"trigger":"T0","mounted":["duckbrain://ns/mf-h002-probe-1130/kinds/*"],"evicted":[],"engine_calls":[{"engine":"jev","verb":"grade_ambiguity","cost_tokens":0,"cost_usd":0.0,"verdict_ref":"deadbeef"}],"hold_ms":0,"pack_hash":"deadbeefcafebabe0123456789abcdef0123456789abcdef0123456789abcdef"}' \
    http://127.0.0.1:3000/api/fabric/v1/receipts
{"status":"recorded","receipt_key":"198176cb94318f3c1b8522a35c20b4600374bbeff7f4731b4a36efa28a82325a","observation_hash":"5fbbe84d910693e0e5755c8ae3f3be5d6883d93c228224f496312da2739044a6","stored_at":"2026-11-30T19:39:22.431Z"}
HTTP=201

$ # minimal: session_id/turn/trigger/mounted[]/evicted[]/engine_calls[]/hold_ms=0
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-r-min' \
    --data '{"session_id":"mfh-002-probe-b","turn":0,"trigger":"T0","mounted":[],"evicted":[],"engine_calls":[],"hold_ms":0}' \
    http://127.0.0.1:3000/api/fabric/v1/receipts
{"status":"recorded","receipt_key":"0c510a7b3270717fb5553cead400ea7e6d475424c06c7f1290da2e30b2ed8a6e","observation_hash":"0c989fb5f94bcc0551e6d49eb901f24d1c104a4b8da61c7c37fce734fe1a1a51","stored_at":"2026-11-30T19:39:22.441Z"}
HTTP=201

$ # identical body + identical Idempotency-Key replayed
$ curl -s -w '\nHTTP=%{http_code}\n' -X POST \
    -H "x-api-key: $MFHB_TOKEN" -H 'X-Fabric-Version: 1' \
    -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh002-r-full' \
    --data '{"session_id":"mfh-002-probe-a","turn":3,"trigger":"T0","mounted":["duckbrain://ns/mf-h002-probe-1130/kinds/*"],"evicted":[],"engine_calls":[{"engine":"jev","verb":"grade_ambiguity","cost_tokens":0,"cost_usd":0.0,"verdict_ref":"deadbeef"}],"hold_ms":0,"pack_hash":"deadbeefcafebabe0123456789abcdef0123456789abcdef0123456789abcdef"}' \
    http://127.0.0.1:3000/api/fabric/v1/receipts
{"status":"duplicate","receipt_key":"198176cb94318f3c1b8522a35c20b4600374bbeff7f4731b4a36efa28a82325a","observation_hash":"5fbbe84d910693e0e5755c8ae3f3be5d6883d93c228224f496312da2739044a6"}
HTTP=200
```

## Accepted live contract (what this probe pins)

Receipts — `POST /api/fabric/v1/receipts` (2xx = 201 recorded / 200 duplicate):

| field | type / constraint | refusal when violated |
|---|---|---|
| `session_id` | string ≥1 char | 400 `VALIDATION_ERROR` (`Too small: expected string to have >=1 characters`) |
| `turn` | int ≥0 | 400 `VALIDATION_ERROR` (`Too small: expected number to be >=0`) |
| `trigger` | enum `T0|T1|T2|T3|T5|T7` | 400 `VALIDATION_ERROR` (`Invalid option: expected one of "T0"|...)`) |
| `mounted` | array (required; entries strings or objects) | 400 `VALIDATION_ERROR` (`expected array, received undefined`) |
| `evicted` | array (required, MAY be `[]`) | 400 `VALIDATION_ERROR` (`expected array, received undefined`) |
| `engine_calls` | array (required, MAY be `[]`); item `engine` enum `jev|llm` | 400 `VALIDATION_ERROR` (`expected array, received undefined` / `Invalid option: expected one of "jev"|"llm"`) |
| `hold_ms` | number (0 accepted) | — |
| `pack_hash` | optional string (hex-ish; accepted) | — |
| unknown scalar (e.g. `token_cost_chars`) | additive-tolerant → recorded | none (nuance vs. the mounts entry rule) |

Mounts — `POST /api/fabric/v1/mounts` (2xx = 200 applied):

| rule | refusal |
|---|---|
| each `mounts[]` entry carries **`delta_chars`** (signed); `delta_chars` absent is accepted (server default) | — |
| a `mounts[]` entry carrying `token_cost_chars` (absolute, client-computed) | 422 `SCHEMA` — `"mounts[i].token_cost_chars is server-owned: send delta_chars (the server applies the arithmetic)"` |
| delta that would drive a slice below zero | 200 with `rejected[].reason == "BUDGET_FLOOR"` (in-band row rejection, call still applied: 0) |
| missing `project_ns` | 403 grant denial (namespace '' ) — the wire-contract known behavior, re-confirmed |

Plugin alignment obligations pinned by this evidence:

1. The plugin's receipt builder MUST always emit `evicted` and `engine_calls`
   as JSON arrays (empty lists included) — an omitted key is a 400
   `VALIDATION_ERROR` receipt gap, not a no-op.
2. The plugin MUST NEVER put `token_cost_chars` in a `mounts[]` entry — the
   server owns that column and refuses 422 `SCHEMA`; every mutating touch
   carries signed `delta_chars`.
3. Receipt bodies stay additive-minimal: no client-supplied budget fields on
   receipt envelopes either (sending one is tolerated by the live schema but
   meaningless at the server's arithmetic — the client never does it).

## Follow-up doc edits owed to the duckbrain board (NOT edited here)

The plugin repo may not edit `/home/kara/duckbrain`; these are named for the
duckbrain board to pick up:

1. `docs/design/memory-fabric-protocol-mvp.md` sec 1.1 (receipt body, ~line
   114): the field list is CORRECT (verified live), but it does not state that
   `evicted[]` and `engine_calls[]` are REQUIRED-arrays (may be `[]`) — the
   live 400 `VALIDATION_ERROR` "expected array, received undefined" for a
   missing key should be written down so the next consumer doesn't discover it
   in production.
2. Same doc, mounts verb (`delta_chars` paragraph): worth naming the exact
   422 `SCHEMA` message text and that it fires per `mounts[i]` entry — the
   error text ("send delta_chars") is the schema discovery channel the
   wire-contract reference relies on.
3. Same doc: receipts tolerate extra scalar fields (additive-tolerant) while
   `mounts[]` entries are strict about server-owned fields — one sentence in
   the additive-fields paragraph would prevent over-applying the strict rule
   to receipts.
4. `--fabric-writer` token scope: `GET /api/fabric/v1/binding` returned 403
   `FORBIDDEN` ("no read grant for table 'fabric_binding'") for the
   `--fabric-writer` preset (DF-2026-29) — either the preset needs the
   `fabric_binding` read grant or the wire-contract reference should say the
   binding read is outside the fabric-writer preset. (Raw probe captured in
   section (F) above; re-probe with the grant before filing.)
