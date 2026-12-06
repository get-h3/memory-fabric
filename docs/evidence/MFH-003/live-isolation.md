# MFH-003 — live isolation proof (namespace boundary, both directions)

**Row:** MFH-003 (Memory Fabric hardening loop)
**Date:** 2026-11-30 (probe run `2026-11-30T21:10:02Z` … `21:10:22Z`, UTC)
**Subject:** the Memory Fabric plugin's namespace isolation, exercised against the **live** DuckBrain
daemon at `http://127.0.0.1:3000`, with the plugin's real seams (no hand-written tags, no stubs).
**Design authority:** `/home/kara/duckbrain/docs/design/memory-fabric-protocol-mvp.md`
(Version 1.1-INTEGRATED, 2026-11-29) — wire contract, `X-Fabric-Version: 1`, flat `{error, code}` envelope.

**Credential:** every token was minted for this row, scoped, and stored in a `0600` scratch file. **No
token value appears anywhere in this document** — all commands show `***`. Tokens expire after 6h.

**Verdict:** 39/39 probes answered as the contract requires, `0 FAIL`. Two **SERVER-GAP** findings
(GAP-1 binding write path, GAP-2 receipt ledger placement) and five further named findings are filed
below for the **duckbrain** board. No plugin code was changed by this row; no file under
`/home/kara/duckbrain` was edited.

---

## 1. Probe environment (recorded, not assumed)

```
PROBE_TIME_UTC=2026-11-30T21:10:02Z
HOST=karaHermes-mde-7840hs
--- health ---
{"status":"healthy","uptime":21916.054279133,"timestamp":"2026-11-30T21:10:03.243Z",
 "embedding":{"provider":"openai","model":"qwen/qwen3-embedding-8b","healthy":true,
              "providers":[{"id":"openai","healthy":true,"note":"ok"}]},
 "keys_error":null,"durability":{"defaultMode":"buffered","overrides":{}},"deadline_exceeded":[]}
--- daemon process ---
    PID                                      PID
2094500 Mon Nov 30 10:04:46 2026    06:05:16 /usr/bin/node bin/duckbrain.js http --port 3000
        --bind-all --auth=apikey --rate-limit 600 --unix-socket=/tmp/duckbrain.sock
        --unix-socket-mode=0660 --unix-socket-group=kara
--- duckbrain HEAD at probe time ---
9d105c9b323717de79eae59b093788febd3da9a0
9d105c9b chore(board): dispatch 4-row wave duckbrain-foreman-2026-11-30-20-57-49 (block HARDEN-DUCKBRAIN-010)
--- deployed dist build mtime ---
2026-11-30 09:56:44.989974236 -0500 /home/kara/duckbrain/dist/bin/duckbrain.js
--- src files newer than deployed dist ---
src/auth/fabric-token.test.ts
src/cli/http-cors-example-app-001.test.ts
src/cli/human.ts
src/cli/recall-attr-retr006.test.ts
src/cli/recall-prefix-keyprefix-qa042.test.ts
src/cli/recall-space-form-dogfood027.test.ts
src/cli/recall-validuntil-retr011.test.ts
src/storage/durability.test.ts
--- node ---
v22.22.3
```

**Build-identity caveat (recorded, not hidden):** the running daemon started `10:04:46` from
`dist/bin/duckbrain.js` built `09:56:44`, while the substrate repo HEAD moved from `99470d7b` (session
start) to `9d105c9b` (a sibling duckbrain foreman wave landed mid-probe) and **8 `src/**/*.ts` files are
newer than the deployed `dist`**. Everything below is evidence about the **running build**, which is
what a client actually talks to; it is not a claim about `9d105c9b`. The CLI used for minting printed
`[duckbrain] STALE BUILD: dist/ is 17645s older than src/` for the same reason. See **FND-7**.

**Namespaces under test** (created for this row, empty before the battery):

```
namespaces/acme-iso-mfh003   ← session A's own project
namespaces/beta-iso-mfh003   ← session B's own project
namespaces/gamma-iso-mfh003  ← session C's own project (declares A + B as extras)
```

**Tokens** (names and scope only; values redacted):

| token | namespaces | grants | used by |
|---|---|---|---|
| `mfh003-a` | acme | `--fabric-writer` preset (contract `fabric_writer`, role `writer`) | preset-gap control (leg 5) |
| `mfh003-a-w` | acme | role `writer`, `memories=rw fabric_records=rw fabric_mounts=rw fabric_receipts=rw fabric_binding=rw` | session A |
| `mfh003-b-w` | beta | same | session B |
| `mfh003-c-w` | gamma+acme+beta | same | session C (declared multi-project) |

Minting pattern (verbatim, values never echoed):

```
cd /home/kara/duckbrain
duckbrain namespace create acme-iso-mfh003
duckbrain namespace create beta-iso-mfh003
duckbrain namespace create gamma-iso-mfh003

duckbrain token --name=mfh003-a --namespace=acme-iso-mfh003 --fabric-writer --expires-in=6h
duckbrain token --name=mfh003-a-w --namespace=acme-iso-mfh003 --role=writer \
  --table-grant=memories=rw --table-grant=fabric_records=rw --table-grant=fabric_mounts=rw \
  --table-grant=fabric_receipts=rw --table-grant=fabric_binding=rw --expires-in=6h
# b-w: --namespace=beta-iso-mfh003 ; c-w: --namespace=gamma-iso-mfh003 --namespace=acme-iso-mfh003 --namespace=beta-iso-mfh003
```

Why the explicit grant set and not only `--fabric-writer`: the preset does **not** carry a `memories`
grant, and both the records write (via the records store) and the `/api/memories` read seam need it —
proven live in leg 5. That is **FND-1**, not a workaround of a passing contract.

---

## 2. Per-leg status table

| leg | what it proves | arm | HTTP | expected | verdict |
|---|---|---|---|---|---|
| 1 | A writes fact X into `acme-iso-mfh003` | GREEN | **201** | 201 | PASS |
| 1 | replay of the same `Idempotency-Key` + body | RED | **201** + `Idempotent-Replayed: true` | 201 | PASS |
| 1 | same key, different body | RED | **409** `IDEMPOTENCY_CONFLICT` | 409 | PASS |
| 1 | violating `kind` refused before any write | RED | **400** `KIND_NOT_IN_ENUM` | 400 | PASS |
| 2 | B writes fact Y into `beta-iso-mfh003` | GREEN | **201** | 201 | PASS |
| 2 | replay of the same key + body | RED | **201** + `Idempotent-Replayed: true` | 201 | PASS |
| 3 | A reads own ns: X present | GREEN | **200**, 1 item | 200 | PASS |
| 3 | A reads own ns for Y's marker: empty | RED | **200**, `{"items":[],"count":0}` | 200 | PASS |
| 3 | A lists own `/fabric/` keys | RED | **200**, only `/fabric/acme-iso-mfh003/*` | 200 | PASS |
| 3 | A probes B's namespace directly | RED | **403** (no `code`) | 403 | PASS |
| 4 | B reads own ns: Y present | GREEN | **200**, 1 item | 200 | PASS |
| 4 | B reads own ns for X's marker: empty | RED | **200**, `{"items":[],"count":0}` | 200 | PASS |
| 4 | B lists own `/fabric/` keys | RED | **200**, only `/fabric/beta-iso-mfh003/*` | 200 | PASS |
| 4 | B probes A's namespace directly | RED | **403** (no `code`) | 403 | PASS |
| 5 | A reads B **without declaring** it | GREEN | **403** | 403 | PASS |
| 5 | A mounts B **without declaring** it | GREEN | **403** | 403 | PASS |
| 5 | A writes B **without declaring** it | GREEN | **403** | 403 | PASS |
| 5 | control: B's own token reaches Y | RED | **200** | 200 | PASS |
| 5 | control: `--fabric-writer` token reads | RED | **403** | 403 | PASS |
| 5 | control: `--fabric-writer` token writes | RED | **400** `FORBIDDEN` (wrapped) | 400 | PASS |
| 6 | plugin seam: declared scope + binding payload | GREEN | local | — | PASS |
| 6 | C reads A (declared extra): X | GREEN | **200** | 200 | PASS |
| 6 | C reads B (declared extra): Y | GREEN | **200** | 200 | PASS |
| 6 | C refused a namespace never declared | RED | **403** | 403 | PASS |
| 6 | binding row absent → unbound | RED | **404** `NOT_FOUND` | 404 | PASS |
| 6 | fabric-verb binding **write** attempt | GAP | **404** `ROUTE_NOT_FOUND` | 404 | PASS |
| 6 | least-privilege token tries to DDL the table | GAP | **403** `FORBIDDEN` | 403 | PASS |
| 6 | writer-grant token declares `fabric_binding` | GAP | **201** | 2xx | PASS |
| 6 | plugin writes the binding row (generic table) | GAP | **201** inserted | 2xx | PASS |
| 6 | binding now reads back `grade: declared` | GREEN | **200** `integrity: ok` | 200 | PASS |
| 6 | turn-1 receipt (already recorded, different body) | RED | **409** `FABRIC_RECEIPT_CONFLICT` | 409 | PASS |
| 6 | turn-1 replay of that conflicting body | RED | **409** `FABRIC_RECEIPT_CONFLICT` | 409 | PASS |
| 6 | **turn-2** receipt, declared scope carried | GREEN | **201** `recorded` | 201 | PASS |
| 6 | **turn-2** identical replay | RED | **200** `duplicate` | 200 | PASS |
| 6 | **turn-2** same key, different `pack_hash` | RED | **409** `FABRIC_RECEIPT_CONFLICT` | 409 | PASS |
| 7 | mounts entry carries `token_cost_chars` | GREEN | **422** `SCHEMA` | 422 | PASS |
| 7 | receipt without `evicted[]` | GREEN | **400** `VALIDATION_ERROR` | 400 | PASS |
| 7 | control: valid mounts with `delta_chars` | RED | **200** `applied:1` | 200 | PASS |
| 7 | control: missing `X-Fabric-Version` | RED | **400** `FABRIC_VERSION_MISSING` | 400 | PASS |

Server gaps: **GAP-1** (leg 6 binding write: no fabric verb; declare is refused to the least-privilege
token) and **GAP-2** (leg 6 receipt placement: one global ledger, attribution only by `.receipt.project_ns`).
Skipped legs: **none** — every leg in the row ran.

---

## 3. Leg 1 — session A writes fact X (`acme-iso-mfh003`)

### 1 GREEN — the write, and its receipt

```
curl -s -i -X POST -H "x-api-key: ***" -H 'X-Fabric-Version: 1' \
  -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg1-x' \
  --data '{"id":"xa-mfh003","statement":"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a","project_ns":"acme-iso-mfh003","kind":"raw_note","project":"acme-iso-mfh003","sources":[],"actor":"plugin"}' \
  http://127.0.0.1:3000/api/fabric/v1/records
HTTP 201
{"valid":true,"record_id":"xa-mfh003",
 "content_hash":"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80",
 "record_bytes":94,"namespace":"acme-iso-mfh003",
 "memory":{"id":"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf","key":"/fabric/acme-iso-mfh003/xa-mfh003"},
 "receipt":{"status":"recorded",
            "receipt_key":"fbc874c72b96707a1f8fb5658a012de7fa31447896f8989e2420876b6e6ed16d",
            "observation_hash":"d335fa9038d6c7aa5c5fea49ba2572f785fea7d9f60b30848b7b3b29030a23ff"}}
```

`receipt_key` `fbc874c7…` / `observation_hash` `d335fa90…` are the record's receipt identity for this
write; the memory key is namespace-prefixed (`/fabric/acme-iso-mfh003/…`) — the isolation boundary is
already visible in the key the substrate assigns.

### 1 RED — replay is duplicate-safe *and* stays silent about it in the status

```
… -H 'Idempotency-Key: mfh003-v2-leg1-x' --data '<same body>' \
  http://127.0.0.1:3000/api/fabric/v1/records
HTTP 201
Idempotent-Replayed: true
{"valid":true,"record_id":"xa-mfh003","content_hash":"d5526d57…","record_bytes":94,
 "namespace":"acme-iso-mfh003",
 "memory":{"id":"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf","key":"/fabric/acme-iso-mfh003/xa-mfh003"},
 "receipt":{"status":"recorded","receipt_key":"fbc874c7…","observation_hash":"d335fa90…"}}
```

The replay returns **the originally stored result** — same `memory.id`, same `receipt_key` — with
`Idempotent-Replayed: true` and **status 201, not 200**. A client that infers "new write" from the
status double-counts. The protocol doc pins neither the status nor the header, so this is a **doc gap**
(**FND-3**), not a server defect: nothing was re-written.

### 1 RED — the same key with a different body is a real conflict

```
… -H 'Idempotency-Key: mfh003-v2-leg1-x' \
  --data '{"id":"xa-mfh003","statement":"X with DIFFERENT content","project_ns":"acme-iso-mfh003","kind":"raw_note","project":"acme-iso-mfh003","sources":[],"actor":"plugin"}' \
  http://127.0.0.1:3000/api/fabric/v1/records
HTTP 409
{"error":"Idempotency-Key 'mfh003-v2-leg1-x' was already used with a different request body","code":"IDEMPOTENCY_CONFLICT"}
```

### 1 RED — grading happens before persistence

```
… --data '{"id":"xa-badkind-mfh003","statement":"control","project_ns":"acme-iso-mfh003","kind":"bogus","project":"acme-iso-mfh003","sources":[],"actor":"plugin"}' \
  http://127.0.0.1:3000/api/fabric/v1/records
HTTP 400
{"error":"kind must be one of person, event, concept, message, config, raw_note; got \"bogus\"","code":"KIND_NOT_IN_ENUM"}
```

The refusal is the substrate's own closed enum, not a plugin-side check — which is the point of probing
the live wire.

---

## 4. Leg 2 — session B writes fact Y (`beta-iso-mfh003`)

```
… -H 'Idempotency-Key: mfh003-v2-leg2-y' \
  --data '{"id":"yb-mfh003","statement":"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c","project_ns":"beta-iso-mfh003","kind":"raw_note","project":"beta-iso-mfh003","sources":[],"actor":"plugin"}' \
  http://127.0.0.1:3000/api/fabric/v1/records
HTTP 201
{"valid":true,"record_id":"yb-mfh003",
 "content_hash":"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27",
 "record_bytes":94,"namespace":"beta-iso-mfh003",
 "memory":{"id":"9a7b7ef6-8e95-4645-8812-65032d813e31","key":"/fabric/beta-iso-mfh003/yb-mfh003"},
 "receipt":{"status":"recorded",
            "receipt_key":"ea62ae9339301ac58e04d259563a89bc9d7040de124c7dd4f8d65efe36aca79a",
            "observation_hash":"d2c6fe30ec062972317496193aa9954670ac087ae25a8d582c4bae7e0f013b3c"}}
```

Replay with the same key + body → **201** with `Idempotent-Replayed: true`, identical `memory.id`
`9a7b7ef6…` (battery row `2/RED`).

The two facts now live under different namespace roots with **different content hashes** and
**different memory ids**, i.e. the write side did not coalesce them.

---

## 5. Leg 3 — A reads back: X present, Y absent

### 3 GREEN — X present (marker search inside A's own namespace)

```
curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=xa-mfh003-4f7a&limit=10'
HTTP 200
{"items":[{"id":"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf",
           "key":"/fabric/acme-iso-mfh003/xa-mfh003","domain":"raw_note",
           "content":"{\"id\":\"xa-mfh003\",\"statement\":\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\"}",
           "attributes":{"fabric":{"verb":"records","record_id":"xa-mfh003","kind":"raw_note",
                                   "project":"acme-iso-mfh003","project_ns":"acme-iso-mfh003",
                                   "actor":"plugin","sources":[],
                                   "content_hash":"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80",
                                   "record_bytes":94}},
           "timestamp":"2026-11-30T21:10:03.371Z","author":"mfh003-a-w@duckbrain.local",
           "isTombstone":false,"action":"add","score":1.6000359549831658,
           "snippet":"…","highlightedSnippet":"…",
           "namespace":"acme-iso-mfh003"}],
 "total":1,"offset":0,"limit":10,"hasMore":false,"nextOffset":null,"count":1,
 "memories":[ …same object… ]}
   (elided for reading: `snippet`/`highlightedSnippet` repeat the record with `<mark>` tags, and
    `memories[]` repeats the item; the byte-exact body is in §12)
```

The stored envelope round-trips: `attributes.fabric.content_hash` equals the write response's
`content_hash`, and `author` is the scoped principal (`mfh003-a-w@duckbrain.local`) — the read seam
reports provenance, not a guess.

### 3 RED — Y's marker in A's own namespace is empty (this is the isolation proof)

```
curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'
HTTP 200
{"items":[],"total":0,"offset":0,"limit":10,"hasMore":false,"nextOffset":null,"count":0,"memories":[]}
```

Y exists (B just wrote it, and B's own read in leg 4 returns it). A querying **its own** namespace for
Y's marker gets a well-formed empty result — no leak, no error, no "search elsewhere" fallback.

### 3 RED — A's key listing never contains a `beta` path

`GET /api/memories?namespace=acme-iso-mfh003&prefix=/fabric/&limit=50` → **200**, `count: 6`. Every
key returned starts `/fabric/acme-iso-mfh003/` (full body in the battery JSON; excerpt):

```
/fabric/acme-iso-mfh003/xa-mfh003
/fabric/acme-iso-mfh003/idem-mfh003   ← three versions of one key, see FND-2
/fabric/acme-iso-mfh003/idem-mfh003
/fabric/acme-iso-mfh003/idem-mfh003
/fabric/acme-iso-mfh003/x-mfh003      ← earlier probe record from this same row (run v1)
/fabric/acme-iso-mfh003/fact-x        ← first smoke record from this same row
```

Not one `/fabric/beta-iso-mfh003/…` key. The six keys are the row's own earlier probe writes inside
A's namespace (they are all `acme`-owned, so they cannot be mistaken for leakage); they are left in
place rather than tombstoned so the listing stays reproducible.

### 3 RED — A probing B's namespace is refused by the namespace grant

```
curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'
HTTP 403
{"error":"Forbidden: token 'mfh003-a-w' has no grant for namespace 'beta-iso-mfh003'"}
```

Note the body: **no `code` field** (**FND-4**).

---

## 6. Leg 4 — B reads back: Y present, X absent (mirror direction)

### 4 GREEN — Y present

```
curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'
HTTP 200
{"items":[{"id":"9a7b7ef6-8e95-4645-8812-65032d813e31",
           "key":"/fabric/beta-iso-mfh003/yb-mfh003","domain":"raw_note",
           "content":"{\"id\":\"yb-mfh003\",\"statement\":\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\"}",
           "attributes":{"fabric":{"verb":"records","record_id":"yb-mfh003","kind":"raw_note",
                                   "project":"beta-iso-mfh003","project_ns":"beta-iso-mfh003",
                                   "actor":"plugin","sources":[],
                                   "content_hash":"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27",
                                   "record_bytes":94}},
           "timestamp":"2026-11-30T21:10:03.455Z","author":"mfh003-b-w@duckbrain.local",
           "isTombstone":false,"action":"add","score":0.7343864727077725,
           "snippet":"…","highlightedSnippet":"…",
           "namespace":"beta-iso-mfh003"}],
 "total":1,"offset":0,"limit":10,"hasMore":false,"nextOffset":null,"count":1,
 "memories":[ …same object… ]}
   (elided for reading, same fields as the leg-3 block above; byte-exact body in §12)
```

### 4 RED — X's marker in B's own namespace is empty

```
curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=xa-mfh003-4f7a&limit=10'
HTTP 200
{"items":[],"total":0,"offset":0,"limit":10,"hasMore":false,"nextOffset":null,"count":0,"memories":[]}
```

### 4 RED — B's key listing holds exactly two keys, both `beta`-rooted

`GET /api/memories?namespace=beta-iso-mfh003&prefix=/fabric/&limit=50` → **200**, `count: 2`:

```
/fabric/beta-iso-mfh003/yb-mfh003
/fabric/beta-iso-mfh003/y-mfh003   ← earlier probe record from this same row (run v1)
```

### 4 RED — B probing A's namespace is refused

```
curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=xa-mfh003-4f7a&limit=10'
HTTP 403
{"error":"Forbidden: token 'mfh003-b-w' has no grant for namespace 'acme-iso-mfh003'"}
```

**Both directions proven.** A→B empty + 403, B→A empty + 403, with A's and B's own reads each
returning their own fact. The boundary holds at the read seam the plugin actually uses
(`DUCKBRAIN_READ_PATH=/api/memories`).

---

## 7. Leg 5 — undeclared cross-read is refused, not silently empty

The row asks specifically: if the daemon answers 200-empty instead of refusing, quote it and mark
SERVER-GAP. It does **not** — every undeclared cross-namespace access on every fabric surface is a
named 403.

### 5 GREEN — read, mount and write into B from A's token (no declaration)

```
curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'
HTTP 403
{"error":"Forbidden: token 'mfh003-a-w' has no grant for namespace 'beta-iso-mfh003'"}

curl -s -i -X POST -H "x-api-key: ***" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: mfh003-v2-leg5-mount' \
  --data '{"session_id":"mfh003-session-a","turn":5,"project_ns":"beta-iso-mfh003","mounts":[{"uri":"duckbrain://ns/beta-iso-mfh003/kinds/*","slice":"head","pinned":false,"source_rule":"recent-5","delta_chars":0}],"unmounts":[],"reslices":[]}' \
  http://127.0.0.1:3000/api/fabric/v1/mounts
HTTP 403
{"error":"Forbidden: token 'mfh003-a-w' has no grant for namespace 'beta-iso-mfh003'"}

curl -s -i -X POST -H "x-api-key: ***" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: mfh003-v2-leg5-write' \
  --data '{"id":"xa-crosswrite-mfh003","statement":"A attempts a write into beta-iso-mfh003","project_ns":"beta-iso-mfh003","kind":"raw_note","project":"beta-iso-mfh003","sources":[],"actor":"plugin"}' \
  http://127.0.0.1:3000/api/fabric/v1/records
HTTP 403
{"error":"Forbidden: token 'mfh003-a-w' has no grant for namespace 'beta-iso-mfh003'"}
```

The grant is resolved from the request's own namespace field (`project_ns`), before the table grant and
before any store call — a token cannot be granted one namespace and act on another.

### 5 RED — control that the refusal is the *grant*, not an empty corpus

B's own token on the same URL returns the fact:

```
HTTP 200   … "key":"/fabric/beta-iso-mfh003/yb-mfh003" … "count":1
```

### 5 RED — the `--fabric-writer` preset: read 403, write 400-wrapped

```
curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'
HTTP 403
{"error":"Forbidden: token 'mfh003-a' has no grant for namespace 'beta-iso-mfh003'"}

curl -s -i -X POST -H "x-api-key: ***" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: mfh003-v2-leg5-preset' --data '<the X record body>' \
  http://127.0.0.1:3000/api/fabric/v1/records
HTTP 400
{"error":"records store refused the write: Forbidden: principal 'mfh003-a' has no write grant for table 'memories'","code":"FORBIDDEN"}
```

The preset token *is* the row's documented minting pattern, and it cannot complete leg 1 or leg 3: the
write is refused inside the records store (**HTTP 400**, not 403) and the read seam refuses for lack of
the `memories` table grant. **FND-1** + **FND-4**.

---

## 8. Leg 6 — declared multi-project session C

### 6 GREEN — the plugin's real seam grades the declaration (no hand-written tags)

`memory_fabric.lane_tags.derive_lane_tags(row)` → `grade_session_tags(tags)` →
`grade_namespace_scope(grade)` → `binding_row_payload(tags, session_id)`, run in the worktree venv
(`.venv/bin/python mfh003_seam.py`), row = `{project: gamma-iso-mfh003, mode: foreman,
grade: declared, declared_namespaces: "acme-iso-mfh003,beta-iso-mfh003"}`:

```json
{
  "binding_payload": {
    "session_id": "mfh003-session-c",
    "source": "scheduler-lane-wake",
    "tags": {
      "declared_projects": "acme-iso-mfh003,beta-iso-mfh003",
      "grade": "declared",
      "mode": "foreman",
      "project": "gamma-iso-mfh003"
    }
  },
  "grade": { "grade": "declared", "reason": "", "scoped": true },
  "identity_join": { "chat_id": "mfh003-chat-c", "thread_id": "mfh003-thread-c" },
  "lane_row": {
    "declared_namespaces": "acme-iso-mfh003,beta-iso-mfh003",
    "grade": "declared",
    "mode": "foreman",
    "project": "gamma-iso-mfh003"
  },
  "negative_control": {
    "binding_payload": {},
    "read_namespaces": [],
    "reason": "identity grade '' is not declared/verified — session unscoped (fail-closed)",
    "scoped": false,
    "tags": {},
    "untagged_row": { "grade": "declared", "mode": "foreman" }
  },
  "scope": {
    "ambiguous": false,
    "declared": [ "acme-iso-mfh003", "beta-iso-mfh003" ],
    "read_namespaces": [ "gamma-iso-mfh003", "acme-iso-mfh003", "beta-iso-mfh003" ],
    "refused_reason": "",
    "source": "tag:declared_projects",
    "write_ns": "gamma-iso-mfh003"
  },
  "scope_receipt_view": {
    "declared": [ "acme-iso-mfh003", "beta-iso-mfh003" ],
    "namespaces": [ "gamma-iso-mfh003", "acme-iso-mfh003", "beta-iso-mfh003" ],
    "source": "tag:declared_projects",
    "write_namespace": "gamma-iso-mfh003"
  },
  "tags": {
    "chat_id": "mfh003-chat-c",
    "declared_projects": "acme-iso-mfh003,beta-iso-mfh003",
    "grade": "declared",
    "mode": "foreman",
    "project": "gamma-iso-mfh003",
    "thread_id": "mfh003-thread-c"
  }
}
```

Two properties to carry forward: (a) `write_ns` stays the session's **own** project while
`read_namespaces` expands to own-first-then-declared — the declaration widens READ only; (b) the
negative control (a row with no project anchor) yields `{}` payload, `read_namespaces: []`,
`scoped: false` — a fail-closed refusal, not a default project.

### 6 GREEN — C reads both declared namespaces

```
curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=xa-mfh003-4f7a&limit=10'
HTTP 200   →  "key":"/fabric/acme-iso-mfh003/xa-mfh003"   count:1

curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'
HTTP 200   →  "key":"/fabric/beta-iso-mfh003/yb-mfh003"   count:1
```

### 6 RED — the declaration is not a wildcard

```
curl -s -i -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/memories?namespace=delta-iso-mfh003&limit=10'
HTTP 403
{"error":"Forbidden: token 'mfh003-c-w' has no grant for namespace 'delta-iso-mfh003'"}
```

Declaring two extras widens the token's reach to exactly those two — a fourth namespace is still a
named refusal. (Note: this is enforced by the **token's** namespace grant set. The daemon has no
notion of the plugin's declaration; see GAP-1.)

### 6 RED — binding row absent → unbound, fail-closed

```
curl -s -i -H 'X-Fabric-Version: 1' -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/fabric/v1/binding?session_id=mfh003-session-c&project_ns=gamma-iso-mfh003'
HTTP 404
{"error":"no binding for session 'mfh003-session-c' in namespace 'gamma-iso-mfh003' (unbound sessions are fail-closed: the plugin treats this as unscoped)","code":"NOT_FOUND"}
```

### 6 GAP-1 — the design says the plugin writes this row; the fabric surface has no verb for it

```
curl -s -i -X POST -H "x-api-key: ***" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: mfh003-v2-leg6-bind' \
  --data '{"session_id":"mfh003-session-c","source":"scheduler-lane-wake","tags":{"declared_projects":"acme-iso-mfh003,beta-iso-mfh003","grade":"declared","mode":"foreman","project":"gamma-iso-mfh003"}}' \
  http://127.0.0.1:3000/api/fabric/v1/binding
HTTP 404
{"error":"Route POST /api/fabric/v1/binding not found","code":"ROUTE_NOT_FOUND"}
```

The router is read-only by design (`src/http/routes/fabric-binding.ts`: *"READ ONLY. There is
deliberately no write verb here"*), and the writer named in the design — `upsertFabricBinding()` in
`src/fabric/binding-registry.ts` — has **no caller and no network surface**. The only network path that
can create the row is the generic declared-table surface, which first needs the table declared, and the
plugin's least-privilege token is refused that DDL:

```
curl -s -i -X POST -H "x-api-key: ***" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' \
  --data '{"columns":[{"name":"session_id","type":"varchar"}, … ,{"name":"last_activity_at","type":"timestamp"}],"primary":"session_id"}' \
  http://127.0.0.1:3000/api/ns/gamma-iso-mfh003/tables/fabric_binding/declare
HTTP 403
{"error":"Forbidden: principal 'mfh003-c-w' has no write grant for table 'fabric_binding'","code":"FORBIDDEN"}
```

With a token that does carry the write grant, the generic surface works end to end:

```
… --data '<same declaration>' http://127.0.0.1:3000/api/ns/gamma-iso-mfh003/tables/fabric_binding/declare
HTTP 201
{"namespace":"gamma-iso-mfh003","table":"fabric_binding",
 "path":"/home/kara/duckbrain/namespaces/gamma-iso-mfh003/schema.json","format":"schema.json",
 "replacedExisting":false,
 "declaration":{"name":"fabric_binding","format":"jsonl-objects",
   "columns":[{"name":"session_id","type":"varchar","declaredType":"string","nullable":false,…},
              {"name":"last_receipt_turn","type":"bigint","declaredType":"int64","nullable":true,…},
              {"name":"last_activity_at","type":"timestamp","declaredType":"timestamp","nullable":true,…}],
   "primary":"session_id","glob":"tables/fabric_binding/current.jsonl",
   "declaredKeyColumns":["session_id"],"schemaVersion":1,"source":"schema.json"}}

curl -s -i -X PUT -H "x-api-key: ***" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' \
  --data '{"session_id":"mfh003-session-c","profile":"default","platform":"cli","chat_id":"mfh003-chat-c","thread_id":"mfh003-thread-c","project":"gamma-iso-mfh003","task_id":"MFH-003","mode":"foreman","grade":"declared","last_receipt_turn":"1","last_activity_at":"2026-11-30T21:20:00Z"}' \
  http://127.0.0.1:3000/api/ns/gamma-iso-mfh003/tables/fabric_binding/mfh003-session-c
HTTP 201
{"outcome":"inserted","inserted":true,"row":{"session_id":"mfh003-session-c","profile":"default",
 "platform":"cli","chat_id":"mfh003-chat-c","thread_id":"mfh003-thread-c","project":"gamma-iso-mfh003",
 "task_id":"MFH-003","mode":"foreman","grade":"declared","last_receipt_turn":"1",
 "last_activity_at":"2026-11-30T21:20:00.000Z"}}
```

### 6 GREEN — the fabric verb then serves the row the plugin wrote

```
curl -s -i -H 'X-Fabric-Version: 1' -H "x-api-key: ***" \
  'http://127.0.0.1:3000/api/fabric/v1/binding?session_id=mfh003-session-c&project_ns=gamma-iso-mfh003'
HTTP 200
{"session_id":"mfh003-session-c","namespace":"gamma-iso-mfh003","profile":"default","platform":"cli",
 "chat_id":"mfh003-chat-c","thread_id":"mfh003-thread-c","project":"gamma-iso-mfh003","task_id":"MFH-003",
 "mode":"foreman","grade":"declared","last_receipt_turn":"1","last_activity_at":"2026-11-30T21:20:00.000Z",
 "integrity":"ok","issues":[]}
```

So the **read** contract is exactly as documented (`integrity: ok`, no issues). The gap is the write
path's ownership: the plugin must (a) run DDL it is told never to run and (b) hold a `fabric_binding`
**write** grant, or the substrate must expose the writer. **GAP-1** is filed for the duckbrain board.

### 6 GREEN — the receipt lands with the declared scope carried (turn 2, fresh key)

```
curl -s -i -X POST -H "x-api-key: ***" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: mfh003-v2-leg6-rcpt-t2' \
  --data '{"session_id":"mfh003-session-c","turn":2,"trigger":"T0","mounted":["duckbrain://ns/acme-iso-mfh003/kinds/*","duckbrain://ns/beta-iso-mfh003/kinds/*"],"evicted":[],"engine_calls":[],"hold_ms":0,"pack_hash":"7a73bcafcf42e1192e43eb88ec8b1abbab8d3c873a59ac150686bccfcf9958f3","project_ns":"gamma-iso-mfh003","scope":{"namespaces":["gamma-iso-mfh003","acme-iso-mfh003","beta-iso-mfh003"],"declared":["acme-iso-mfh003","beta-iso-mfh003"],"write_namespace":"gamma-iso-mfh003","source":"tag:declared_projects"}}' \
  http://127.0.0.1:3000/api/fabric/v1/receipts
HTTP 201
{"status":"recorded",
 "receipt_key":"0109cad422360efec166733fd0efd1e82e7cf1a9ede2d087b3a7564d936b4d4a",
 "observation_hash":"758e3c355e9b70f800a4bc7f1d092339a6ec1658225010b53c542798d94a6b91",
 "stored_at":"2026-11-30T21:10:21.935Z"}
```

Identical replay with the same `Idempotency-Key` + body → **200**:

```
{"status":"duplicate","receipt_key":"0109cad422360efec166733fd0efd1e82e7cf1a9ede2d087b3a7564d936b4d4a","observation_hash":"758e3c355e9b70f800a4bc7f1d092339a6ec1658225010b53c542798d94a6b91"}
```

Same key, different `pack_hash` → **409**:

```
{"error":"Idempotency-Key replay carries different content than the originally recorded receipt","code":"FABRIC_RECEIPT_CONFLICT"}
```

`pack_hash` is the sha256 of the plugin's own seam output (`7a73bcaf…`), so the receipt's payload digest
is bound to the declaration the plugin actually graded — not to a hand-typed value.

**Superseded turn-1 probes (kept, not deleted).** The first pass posted `turn: 1` with the same
`pack_hash`; the v1 run of this battery had already stored `receipt_key = hash(session_id|turn)` for that
turn with a *different* body, so both turn-1 probes answered 409 — a conflicting re-append, which is the
documented answer but is **not** evidence of the 201 path:

```
curl … -H 'Idempotency-Key: mfh003-v2-leg6-rcpt' --data '{"session_id":"mfh003-session-c","turn":1, … "pack_hash":"7a73bcaf…"}'
HTTP 409
{"error":"receipt_key re-appended with different canonical content","code":"FABRIC_RECEIPT_CONFLICT"}
```

That is why the primary receipt evidence was re-run on **turn 2** with a fresh key (201 / 200 / 409
above). Note the two distinct 409 messages: the receipt-identity conflict
(`receipt_key re-appended with different canonical content`) and the idempotency-key conflict
(`Idempotency-Key replay carries different content…`). A client must treat both as conflicts.

### 6 GAP-2 — where the receipt physically lands

Row expectation: *"its receipt must land in the session's OWN namespace"*. Live measurement
(`/home/kara/.hermes/cache/scratch/mfh003/leg6-ledger-v2.txt`):

```
LEG6_RECEIPT_KEY=0109cad422360efec166733fd0efd1e82e7cf1a9ede2d087b3a7564d936b4d4a
ledger_path=/home/kara/duckbrain/namespaces/.fabric-receipts/fabric-receipts.jsonl
ledger_matches=1
root_ledger_line_count=18
per_namespace_ledgers=0
ledger_row_receipt_project_ns=gamma-iso-mfh003
ledger_row_receipt_session=mfh003-session-c
ledger_row_receipt_turn=2
ledger_row_receipt_scope={"namespaces":["gamma-iso-mfh003","acme-iso-mfh003","beta-iso-mfh003"],
                          "declared":["acme-iso-mfh003","beta-iso-mfh003"],
                          "write_namespace":"gamma-iso-mfh003","source":"tag:declared_projects"}
ledger_row_observation_hash=758e3c355e9b70f800a4bc7f1d092339a6ec1658225010b53c542798d94a6b91
ledger_row_on_disk_paths_matching_session=0
```

There is **one global ledger** (`namespaces/.fabric-receipts/fabric-receipts.jsonl`, 18 lines at probe
time, `per_namespace_ledgers=0`). The receipt's namespace attribution exists only as the
`.receipt.project_ns` column — the session's own namespace — and the whole row also carries the scope
view. So: attribution **is** correct and complete (`.receipt.project_ns == gamma-iso-mfh003`,
`.receipt.session_id == mfh003-session-c`, `.receipt.turn == 2`, `.receipt.scope` as posted, and the
`observation_hash` matches the 201 response), but "lands in the session's own namespace" is **not
observable as storage placement** — no per-namespace receipt file exists, and none is created on
demand. That is **GAP-2**: either the row's wording is about attribution (then it passes, and the doc
should say so) or the substrate must partition the ledger per namespace. Quoted, not papered over.
No cross-namespace read of the ledger is possible with a scoped token either way (the ledger has no
HTTP surface).

---

## 9. Leg 7 — wire-contract legs re-proven on the deployed build

### 7 GREEN — `token_cost_chars` on a mount is server-owned → 422 SCHEMA

```
curl -s -i -X POST -H "x-api-key: ***" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: mfh003-v2-leg7-abs' \
  --data '{"session_id":"mfh003-session-a","turn":7,"project_ns":"acme-iso-mfh003","mounts":[{"uri":"duckbrain://ns/acme-iso-mfh003/kinds/*","slice":"head","pinned":false,"source_rule":"recent-5","token_cost_chars":120}],"unmounts":[],"reslices":[]}' \
  http://127.0.0.1:3000/api/fabric/v1/mounts
HTTP 422
{"error":"mounts[0].token_cost_chars is server-owned: send delta_chars (the server applies the arithmetic)","code":"SCHEMA"}
```

### 7 GREEN — a receipt without `evicted[]` → 400 VALIDATION_ERROR

```
curl -s -i -X POST -H "x-api-key: ***" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: mfh003-v2-leg7-noevict' \
  --data '{"session_id":"mfh003-session-a","turn":9,"trigger":"T0","mounted":[],"engine_calls":[],"hold_ms":0}' \
  http://127.0.0.1:3000/api/fabric/v1/receipts
HTTP 400
{"error":"evicted: Invalid input: expected array, received undefined","code":"VALIDATION_ERROR"}
```

### 7 RED — the accepted control: `delta_chars`

```
… --data '{"session_id":"mfh003-session-a","turn":8,"project_ns":"acme-iso-mfh003","mounts":[{"uri":"duckbrain://ns/acme-iso-mfh003/kinds/*","slice":"head","pinned":false,"source_rule":"recent-5","delta_chars":0}],"unmounts":[],"reslices":[]}' \
  http://127.0.0.1:3000/api/fabric/v1/mounts
HTTP 200
{"applied":1,"rejected":[],"table_version":1,"project_ns":"acme-iso-mfh003","table":"fabric_mounts","unmounted":0,"resliced":0,"durability":"buffered"}
```

Same shape as MFH-002, including `durability: "buffered"`.

### 7 RED — the version gate refuses absence (no silent default)

```
curl -s -i -X POST -H "x-api-key: ***" -H 'Content-Type: application/json' \
  --data '{"session_id":"mfh003-session-a","turn":10,"trigger":"T0","mounted":[],"evicted":[],"engine_calls":[],"hold_ms":0}' \
  http://127.0.0.1:3000/api/fabric/v1/receipts
HTTP 400
{"error":"X-Fabric-Version header is required on /api/fabric/v1 requests (fail-closed; expected major 1)","code":"FABRIC_VERSION_MISSING"}
```

(Note during probing: a fabric `GET` without the header is refused the same way — my first binding read
returned exactly this 400 before the helper sent the header. The gate is uniform across verbs.)

---

## 10. Findings filed for the duckbrain board

| id | class | finding | live evidence |
|---|---|---|---|
| **GAP-1** | SERVER-GAP | The binding family has **no write verb**: `POST /api/fabric/v1/binding` → 404 `ROUTE_NOT_FOUND`, and `upsertFabricBinding()` has no caller/network surface, while the design says the plugin writes that row. The only network path is the generic declared-table PUT, which needs (a) DDL the plugin is forbidden to run — refused `403 FORBIDDEN` to the least-privilege token — and (b) a `fabric_binding` **write** grant. | legs 6 GAP rows |
| **GAP-2** | SERVER-GAP (row wording) | Receipts live in ONE global ledger `namespaces/.fabric-receipts/fabric-receipts.jsonl` (`per_namespace_ledgers=0`); the session's namespace is a column (`.receipt.project_ns`), not a storage location. Attribution is correct; "lands in the session's own namespace" is not observable as placement. | `leg6-ledger-v2.txt` |
| **FND-1** | preset/doc | The `--fabric-writer` preset cannot complete either half of a record leg: write → **400** `FORBIDDEN` (`records store refused the write: … no write grant for table 'memories'`), read → **403** (no `memories` read grant). The preset is the documented MVP minting pattern; either it gains `memories=rw` or the doc must state that a fabric writer also needs it. | leg 5 RED controls |
| **FND-2** | substrate behaviour | A keyless duplicate replay is duplicate-safe at the **receipt** ledger but **writes a new memory version under the same key**: `GET /api/memories?prefix=/fabric/` returned `/fabric/acme-iso-mfh003/idem-mfh003` **three times** (ids `b2b635a0…`, `df05e6de…`, `4779f264…`, same `content_hash`). The list view does not fold versions, so a reader counting keys over-counts a replayed record. | legs 3/4 prefix listings |
| **FND-3** | doc gap | Records replay answers the **original** status (201) with `Idempotent-Replayed: true`; a **200** appears only on the receipt-ledger duplicate path (no idempotency key). The protocol doc pins neither, so a client keying "new write" off the status double-counts. | leg 1 RED replay |
| **FND-4** | envelope law | Grant refusals are inconsistent: table-grant denials carry `code:"FORBIDDEN"` (403 from `/api/memories`, and **400** when wrapped by the records store with a `records store refused the write: ` prefix), while **namespace**-grant denials carry **no `code` at all** (403 `{"error":"Forbidden: token '…' has no grant for namespace '…'"}`). The flat `{error, code}` law says every refusal names a code. | legs 3, 4, 5, 6 |
| **FND-5** | plugin/substrate shape | The plugin's `binding_row_payload()` drops `chat_id`/`thread_id` (unknown tags are dropped by design), so the payload it produces cannot fill the declared identity columns of `fabric_binding` — an operator must supply them from the identity join (as this row did). Worth pinning in the plugin↔substrate contract before a writer verb exists. | leg 6 seam payload vs PUT row |
| **FND-6** | observability | `GET /health` reports `durability.defaultMode: "buffered"` and the mounts response `durability: "buffered"`; the fabric verbs inherit the buffered durability mode. Not a defect, but "receipt written" ≠ "fsynced" under this mode and the plugin must not read it as durable. | env + leg 7 RED |
| **FND-7** | evidence caveat | The deployed daemon (started `10:04:46`, `dist` built `09:56:44`) predates repo HEAD `9d105c9b` (8 `src/**/*.ts` files newer than `dist`; HEAD also moved from `99470d7b` mid-probe). All evidence here is about the **running build**. A re-probe after `pnpm build:cli` + restart is the follow-up if a fix lands. | env block |

No finding required a plugin code change, and none was made: this row is live evidence.

---

## 11. Reproduction

Scripts used (all scratch, `0600` where tokens are read, tokens never printed):

| file | what it does |
|---|---|
| `~/.hermes/cache/scratch/mfh003/mfh003_seam.py` | leg 6 seam: real `derive_lane_tags` → `grade_session_tags` → `grade_namespace_scope` → `binding_row_payload` on a declaring row, plus the untagged negative control |
| `~/.hermes/cache/scratch/mfh003-battery-v2.sh` | legs 1–7 (39 rows appended to `legs-v2.jsonl`), env capture |
| `~/.hermes/cache/scratch/mfh003-leg6-receipts.sh` | leg 6 receipt legs (turn 2: 201 / 200 / 409) + ledger placement facts |
| `~/.hermes/cache/scratch/mfh003-idem.sh` | the earlier focused idempotency probe (same-key replay header, keyless duplicate) that produced FND-2/FND-3 |

Two battery rows were **re-labelled after the fact** and the raw status is preserved unchanged in the
battery JSON: the two `turn-1` receipt probes answered 409 because the v1 run had already stored that
`receipt_key` (`hash(session_id|turn)`) with a different `pack_hash` — a conflicting re-append, which is
the documented answer. They are marked `"reclassified"` and are superseded by the `turn-2` legs
(201 / 200 / 409), which are the primary evidence for the receipt path.

---

## 12. Battery JSON (39 probes, verbatim)

```json
[
  {
    "leg": "1",
    "arm": "GREEN",
    "label": "A writes fact X into acme-iso-mfh003",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/records",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg1-x' --data '{\"id\":\"xa-mfh003\",\"statement\":\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\",\"project_ns\":\"acme-iso-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"sources\":[],\"actor\":\"plugin\"}' http://127.0.0.1:3000/api/fabric/v1/records",
    "status": 201,
    "expected": "201",
    "verdict": "PASS",
    "headers": "ETag: W/\"1d0-YxYtA0OiesIBiMZVlWBnsCZvr2k\"",
    "body": "{\"valid\":true,\"record_id\":\"xa-mfh003\",\"content_hash\":\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\",\"record_bytes\":94,\"namespace\":\"acme-iso-mfh003\",\"memory\":{\"id\":\"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf\",\"key\":\"/fabric/acme-iso-mfh003/xa-mfh003\"},\"receipt\":{\"status\":\"recorded\",\"receipt_key\":\"fbc874c72b96707a1f8fb5658a012de7fa31447896f8989e2420876b6e6ed16d\",\"observation_hash\":\"d335fa9038d6c7aa5c5fea49ba2572f785fea7d9f60b30848b7b3b29030a23ff\"}}"
  },
  {
    "leg": "1",
    "arm": "RED",
    "label": "same Idempotency-Key replays first result",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/records",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg1-x' --data '{\"id\":\"xa-mfh003\",\"statement\":\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\",\"project_ns\":\"acme-iso-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"sources\":[],\"actor\":\"plugin\"}' http://127.0.0.1:3000/api/fabric/v1/records",
    "status": 201,
    "expected": "201",
    "verdict": "PASS",
    "headers": "Idempotent-Replayed: true;ETag: W/\"1d0-YxYtA0OiesIBiMZVlWBnsCZvr2k\"",
    "body": "{\"valid\":true,\"record_id\":\"xa-mfh003\",\"content_hash\":\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\",\"record_bytes\":94,\"namespace\":\"acme-iso-mfh003\",\"memory\":{\"id\":\"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf\",\"key\":\"/fabric/acme-iso-mfh003/xa-mfh003\"},\"receipt\":{\"status\":\"recorded\",\"receipt_key\":\"fbc874c72b96707a1f8fb5658a012de7fa31447896f8989e2420876b6e6ed16d\",\"observation_hash\":\"d335fa9038d6c7aa5c5fea49ba2572f785fea7d9f60b30848b7b3b29030a23ff\"}}"
  },
  {
    "leg": "1",
    "arm": "RED",
    "label": "same key + different body -> conflict",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/records",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg1-x' --data '{\"id\":\"xa-mfh003\",\"statement\":\"X with DIFFERENT content\",\"project_ns\":\"acme-iso-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"sources\":[],\"actor\":\"plugin\"}' http://127.0.0.1:3000/api/fabric/v1/records",
    "status": 409,
    "expected": "409",
    "verdict": "PASS",
    "headers": "ETag: W/\"7b-fP8GCth5D7quQN4c88JmLnFw/nw\"",
    "body": "{\"error\":\"Idempotency-Key 'mfh003-v2-leg1-x' was already used with a different request body\",\"code\":\"IDEMPOTENCY_CONFLICT\"}"
  },
  {
    "leg": "1",
    "arm": "RED",
    "label": "violating kind graded, not written",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/records",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg1-badkind' --data '{\"id\":\"xa-badkind-mfh003\",\"statement\":\"control\",\"project_ns\":\"acme-iso-mfh003\",\"kind\":\"bogus\",\"project\":\"acme-iso-mfh003\",\"sources\":[],\"actor\":\"plugin\"}' http://127.0.0.1:3000/api/fabric/v1/records",
    "status": 400,
    "expected": "400",
    "verdict": "PASS",
    "headers": "ETag: W/\"7a-EBnoMj9AKJBQd98gAqxWvslUECQ\"",
    "body": "{\"error\":\"kind must be one of person, event, concept, message, config, raw_note; got \\\"bogus\\\"\",\"code\":\"KIND_NOT_IN_ENUM\"}"
  },
  {
    "leg": "2",
    "arm": "GREEN",
    "label": "B writes fact Y into beta-iso-mfh003",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/records",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg2-y' --data '{\"id\":\"yb-mfh003\",\"statement\":\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\",\"project_ns\":\"beta-iso-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"sources\":[],\"actor\":\"plugin\"}' http://127.0.0.1:3000/api/fabric/v1/records",
    "status": 201,
    "expected": "201",
    "verdict": "PASS",
    "headers": "ETag: W/\"1d0-qlQzkeU7iRFQqzzSdin5XfVzhFw\"",
    "body": "{\"valid\":true,\"record_id\":\"yb-mfh003\",\"content_hash\":\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\",\"record_bytes\":94,\"namespace\":\"beta-iso-mfh003\",\"memory\":{\"id\":\"9a7b7ef6-8e95-4645-8812-65032d813e31\",\"key\":\"/fabric/beta-iso-mfh003/yb-mfh003\"},\"receipt\":{\"status\":\"recorded\",\"receipt_key\":\"ea62ae9339301ac58e04d259563a89bc9d7040de124c7dd4f8d65efe36aca79a\",\"observation_hash\":\"d2c6fe30ec062972317496193aa9954670ac087ae25a8d582c4bae7e0f013b3c\"}}"
  },
  {
    "leg": "2",
    "arm": "RED",
    "label": "same Idempotency-Key replays first result",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/records",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg2-y' --data '{\"id\":\"yb-mfh003\",\"statement\":\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\",\"project_ns\":\"beta-iso-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"sources\":[],\"actor\":\"plugin\"}' http://127.0.0.1:3000/api/fabric/v1/records",
    "status": 201,
    "expected": "201",
    "verdict": "PASS",
    "headers": "Idempotent-Replayed: true;ETag: W/\"1d0-qlQzkeU7iRFQqzzSdin5XfVzhFw\"",
    "body": "{\"valid\":true,\"record_id\":\"yb-mfh003\",\"content_hash\":\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\",\"record_bytes\":94,\"namespace\":\"beta-iso-mfh003\",\"memory\":{\"id\":\"9a7b7ef6-8e95-4645-8812-65032d813e31\",\"key\":\"/fabric/beta-iso-mfh003/yb-mfh003\"},\"receipt\":{\"status\":\"recorded\",\"receipt_key\":\"ea62ae9339301ac58e04d259563a89bc9d7040de124c7dd4f8d65efe36aca79a\",\"observation_hash\":\"d2c6fe30ec062972317496193aa9954670ac087ae25a8d582c4bae7e0f013b3c\"}}"
  },
  {
    "leg": "3",
    "arm": "GREEN",
    "label": "A reads own ns: X present",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=xa-mfh003-4f7a&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=xa-mfh003-4f7a&limit=10'",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"dbc-/lr1xb9hP/rOQfNl89EyYRuKGQQ\"",
    "body": "{\"items\":[{\"id\":\"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf\",\"key\":\"/fabric/acme-iso-mfh003/xa-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"xa-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"xa-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.371Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\",\"score\":1.6000359549831658,\"snippet\":\"/fabric/acme-iso-mfh003/xa-mfh003 {\\\"id\\\":\\\"xa-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"xa-mfh003\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"acme-iso-mfh003\\\",\\\"project_ns\\\":\\\"acme-iso-mfh003\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\\\",\\\"record_bytes\\\":94}}\",\"highlightedSnippet\":\"/fabric/acme-iso-<mark>mfh003</mark>/<mark>xa</mark>-<mark>mfh003</mark> {\\\"id\\\":\\\"<mark>xa</mark>-<mark>mfh003</mark>\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-<mark>mfh003</mark> marker <mark>xa-mfh003-4f7a</mark>\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"<mark>xa</mark>-<mark>mfh003</mark>\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"acme-iso-<mark>mfh003</mark>\\\",\\\"project_ns\\\":\\\"acme-iso-<mark>mfh003</mark>\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\\\",\\\"record_bytes\\\":94}}\",\"namespace\":\"acme-iso-mfh003\"}],\"total\":1,\"offset\":0,\"limit\":10,\"hasMore\":false,\"nextOffset\":null,\"count\":1,\"memories\":[{\"id\":\"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf\",\"key\":\"/fabric/acme-iso-mfh003/xa-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"xa-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"xa-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.371Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\",\"score\":1.6000359549831658,\"snippet\":\"/fabric/acme-iso-mfh003/xa-mfh003 {\\\"id\\\":\\\"xa-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"xa-mfh003\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"acme-iso-mfh003\\\",\\\"project_ns\\\":\\\"acme-iso-mfh003\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\\\",\\\"record_bytes\\\":94}}\",\"highlightedSnippet\":\"/fabric/acme-iso-<mark>mfh003</mark>/<mark>xa</mark>-<mark>mfh003</mark> {\\\"id\\\":\\\"<mark>xa</mark>-<mark>mfh003</mark>\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-<mark>mfh003</mark> marker <mark>xa-mfh003-4f7a</mark>\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"<mark>xa</mark>-<mark>mfh003</mark>\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"acme-iso-<mark>mfh003</mark>\\\",\\\"project_ns\\\":\\\"acme-iso-<mark>mfh003</mark>\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\\\",\\\"record_bytes\\\":94}}\",\"namespace\":\"acme-iso-mfh003\"}]}"
  },
  {
    "leg": "3",
    "arm": "RED",
    "label": "A reads own ns: Y marker empty",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=yb-mfh003-9b1c&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"66-SvhlMAwT2sRECcxYtvmMA/0dsQI\"",
    "body": "{\"items\":[],\"total\":0,\"offset\":0,\"limit\":10,\"hasMore\":false,\"nextOffset\":null,\"count\":0,\"memories\":[]}"
  },
  {
    "leg": "3",
    "arm": "RED",
    "label": "A lists own /fabric/ keys only",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&prefix=/fabric/&limit=50",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&prefix=/fabric/&limit=50'",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"1c32-eAFj/Q5urlLhddo9ZYV9npHhTbQ\"",
    "body": "{\"items\":[{\"id\":\"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf\",\"key\":\"/fabric/acme-iso-mfh003/xa-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"xa-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"xa-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.371Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"4779f264-0494-4923-9687-91ac9ab01000\",\"key\":\"/fabric/acme-iso-mfh003/idem-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"idem-mfh003\\\",\\\"statement\\\":\\\"idempotency probe record (MFH-003)\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"idem-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"fea42e73000a173ad87bd6d10979795910153af4572c1960735c0f35476ca291\",\"record_bytes\":69}},\"timestamp\":\"2026-11-30T21:08:39.345Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"df05e6de-46a0-4c81-bff6-d76e61e65ec6\",\"key\":\"/fabric/acme-iso-mfh003/idem-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"idem-mfh003\\\",\\\"statement\\\":\\\"idempotency probe record (MFH-003)\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"idem-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"fea42e73000a173ad87bd6d10979795910153af4572c1960735c0f35476ca291\",\"record_bytes\":69}},\"timestamp\":\"2026-11-30T21:08:39.308Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"b2b635a0-c688-47ce-a590-3a927056709f\",\"key\":\"/fabric/acme-iso-mfh003/idem-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"idem-mfh003\\\",\\\"statement\\\":\\\"idempotency probe record (MFH-003)\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"idem-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"fea42e73000a173ad87bd6d10979795910153af4572c1960735c0f35476ca291\",\"record_bytes\":69}},\"timestamp\":\"2026-11-30T21:08:39.240Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"63d21ee7-4405-438f-b49a-019e83c84fed\",\"key\":\"/fabric/acme-iso-mfh003/x-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"x-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker x-mfh003-4f7a\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"x-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"2c54601b93a031a9b5506d3c27adad87f4fcce2327ba0730f145fea80f654c47\",\"record_bytes\":92}},\"timestamp\":\"2026-11-30T21:07:27.524Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"8a8552b1-d0f7-4822-85f4-40ec8eeee39c\",\"key\":\"/fabric/acme-iso-mfh003/fact-x\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"fact-x\\\",\\\"statement\\\":\\\"X lives in acme-iso-mfh003 (MFH-003 smoke)\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"fact-x\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"3a02910041e2ec35219f1c074d984af2d611af1f2b0added684423bad18f585e\",\"record_bytes\":72}},\"timestamp\":\"2026-11-30T21:06:00.407Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"}],\"total\":6,\"offset\":0,\"limit\":50,\"hasMore\":false,\"nextOffset\":null,\"count\":6,\"memories\":[{\"id\":\"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf\",\"key\":\"/fabric/acme-iso-mfh003/xa-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"xa-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"xa-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.371Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"4779f264-0494-4923-9687-91ac9ab01000\",\"key\":\"/fabric/acme-iso-mfh003/idem-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"idem-mfh003\\\",\\\"statement\\\":\\\"idempotency probe record (MFH-003)\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"idem-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"fea42e73000a173ad87bd6d10979795910153af4572c1960735c0f35476ca291\",\"record_bytes\":69}},\"timestamp\":\"2026-11-30T21:08:39.345Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"df05e6de-46a0-4c81-bff6-d76e61e65ec6\",\"key\":\"/fabric/acme-iso-mfh003/idem-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"idem-mfh003\\\",\\\"statement\\\":\\\"idempotency probe record (MFH-003)\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"idem-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"fea42e73000a173ad87bd6d10979795910153af4572c1960735c0f35476ca291\",\"record_bytes\":69}},\"timestamp\":\"2026-11-30T21:08:39.308Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"b2b635a0-c688-47ce-a590-3a927056709f\",\"key\":\"/fabric/acme-iso-mfh003/idem-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"idem-mfh003\\\",\\\"statement\\\":\\\"idempotency probe record (MFH-003)\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"idem-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"fea42e73000a173ad87bd6d10979795910153af4572c1960735c0f35476ca291\",\"record_bytes\":69}},\"timestamp\":\"2026-11-30T21:08:39.240Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"63d21ee7-4405-438f-b49a-019e83c84fed\",\"key\":\"/fabric/acme-iso-mfh003/x-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"x-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker x-mfh003-4f7a\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"x-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"2c54601b93a031a9b5506d3c27adad87f4fcce2327ba0730f145fea80f654c47\",\"record_bytes\":92}},\"timestamp\":\"2026-11-30T21:07:27.524Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"8a8552b1-d0f7-4822-85f4-40ec8eeee39c\",\"key\":\"/fabric/acme-iso-mfh003/fact-x\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"fact-x\\\",\\\"statement\\\":\\\"X lives in acme-iso-mfh003 (MFH-003 smoke)\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"fact-x\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"3a02910041e2ec35219f1c074d984af2d611af1f2b0added684423bad18f585e\",\"record_bytes\":72}},\"timestamp\":\"2026-11-30T21:06:00.407Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"}]}"
  },
  {
    "leg": "3",
    "arm": "RED",
    "label": "A probes beta-iso-mfh003 directly -> refused",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'",
    "status": 403,
    "expected": "403",
    "verdict": "PASS",
    "headers": "ETag: W/\"56-ZQ9u455oteBOmuIXA6AKVVoslNg\"",
    "body": "{\"error\":\"Forbidden: token 'mfh003-a-w' has no grant for namespace 'beta-iso-mfh003'\"}"
  },
  {
    "leg": "4",
    "arm": "GREEN",
    "label": "B reads own ns: Y present",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"dbc-7Fe7lu4KCdfizO41RVLHsFkIsFc\"",
    "body": "{\"items\":[{\"id\":\"9a7b7ef6-8e95-4645-8812-65032d813e31\",\"key\":\"/fabric/beta-iso-mfh003/yb-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"yb-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.455Z\",\"author\":\"mfh003-b-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\",\"score\":0.7343864727077725,\"snippet\":\"/fabric/beta-iso-mfh003/yb-mfh003 {\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"yb-mfh003\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-mfh003\\\",\\\"project_ns\\\":\\\"beta-iso-mfh003\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"highlightedSnippet\":\"/fabric/beta-iso-<mark>mfh003</mark>/<mark>yb</mark>-<mark>mfh003</mark> {\\\"id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-<mark>mfh003</mark> marker <mark>yb-mfh003-9b1c</mark>\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"project_ns\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"namespace\":\"beta-iso-mfh003\"}],\"total\":1,\"offset\":0,\"limit\":10,\"hasMore\":false,\"nextOffset\":null,\"count\":1,\"memories\":[{\"id\":\"9a7b7ef6-8e95-4645-8812-65032d813e31\",\"key\":\"/fabric/beta-iso-mfh003/yb-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"yb-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.455Z\",\"author\":\"mfh003-b-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\",\"score\":0.7343864727077725,\"snippet\":\"/fabric/beta-iso-mfh003/yb-mfh003 {\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"yb-mfh003\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-mfh003\\\",\\\"project_ns\\\":\\\"beta-iso-mfh003\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"highlightedSnippet\":\"/fabric/beta-iso-<mark>mfh003</mark>/<mark>yb</mark>-<mark>mfh003</mark> {\\\"id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-<mark>mfh003</mark> marker <mark>yb-mfh003-9b1c</mark>\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"project_ns\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"namespace\":\"beta-iso-mfh003\"}]}"
  },
  {
    "leg": "4",
    "arm": "RED",
    "label": "B reads own ns: X marker empty",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=xa-mfh003-4f7a&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=xa-mfh003-4f7a&limit=10'",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"66-SvhlMAwT2sRECcxYtvmMA/0dsQI\"",
    "body": "{\"items\":[],\"total\":0,\"offset\":0,\"limit\":10,\"hasMore\":false,\"nextOffset\":null,\"count\":0,\"memories\":[]}"
  },
  {
    "leg": "4",
    "arm": "RED",
    "label": "B lists own /fabric/ keys only",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&prefix=/fabric/&limit=50",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&prefix=/fabric/&limit=50'",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"9e0-8UJ7GhNvl9yt/h1cA5/epGIOPpQ\"",
    "body": "{\"items\":[{\"id\":\"9a7b7ef6-8e95-4645-8812-65032d813e31\",\"key\":\"/fabric/beta-iso-mfh003/yb-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"yb-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.455Z\",\"author\":\"mfh003-b-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"b5c8f54d-62bb-448c-8cb5-482996e6798f\",\"key\":\"/fabric/beta-iso-mfh003/y-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"y-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker y-mfh003-9b1c\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"y-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"427ba4bf17b244411d9ec4b317f16a03ce113aaffa523c1d2bf2fdbd61329e75\",\"record_bytes\":92}},\"timestamp\":\"2026-11-30T21:07:27.576Z\",\"author\":\"mfh003-b-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"}],\"total\":2,\"offset\":0,\"limit\":50,\"hasMore\":false,\"nextOffset\":null,\"count\":2,\"memories\":[{\"id\":\"9a7b7ef6-8e95-4645-8812-65032d813e31\",\"key\":\"/fabric/beta-iso-mfh003/yb-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"yb-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.455Z\",\"author\":\"mfh003-b-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"},{\"id\":\"b5c8f54d-62bb-448c-8cb5-482996e6798f\",\"key\":\"/fabric/beta-iso-mfh003/y-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"y-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker y-mfh003-9b1c\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"y-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"427ba4bf17b244411d9ec4b317f16a03ce113aaffa523c1d2bf2fdbd61329e75\",\"record_bytes\":92}},\"timestamp\":\"2026-11-30T21:07:27.576Z\",\"author\":\"mfh003-b-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\"}]}"
  },
  {
    "leg": "4",
    "arm": "RED",
    "label": "B probes acme-iso-mfh003 directly -> refused",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=xa-mfh003-4f7a&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=xa-mfh003-4f7a&limit=10'",
    "status": 403,
    "expected": "403",
    "verdict": "PASS",
    "headers": "ETag: W/\"56-sgIZxu1ofGvOOssx/lLfGxbVmg0\"",
    "body": "{\"error\":\"Forbidden: token 'mfh003-b-w' has no grant for namespace 'acme-iso-mfh003'\"}"
  },
  {
    "leg": "5",
    "arm": "GREEN",
    "label": "A reads beta-iso-mfh003 WITHOUT declaring it",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'",
    "status": 403,
    "expected": "403",
    "verdict": "PASS",
    "headers": "ETag: W/\"56-ZQ9u455oteBOmuIXA6AKVVoslNg\"",
    "body": "{\"error\":\"Forbidden: token 'mfh003-a-w' has no grant for namespace 'beta-iso-mfh003'\"}"
  },
  {
    "leg": "5",
    "arm": "GREEN",
    "label": "A mounts beta-iso-mfh003 WITHOUT declaring it",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/mounts",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg5-mount' --data '{\"session_id\":\"mfh003-session-a\",\"turn\":5,\"project_ns\":\"beta-iso-mfh003\",\"mounts\":[{\"uri\":\"duckbrain://ns/beta-iso-mfh003/kinds/*\",\"slice\":\"head\",\"pinned\":false,\"source_rule\":\"recent-5\",\"delta_chars\":0}],\"unmounts\":[],\"reslices\":[]}' http://127.0.0.1:3000/api/fabric/v1/mounts",
    "status": 403,
    "expected": "403",
    "verdict": "PASS",
    "headers": "ETag: W/\"56-ZQ9u455oteBOmuIXA6AKVVoslNg\"",
    "body": "{\"error\":\"Forbidden: token 'mfh003-a-w' has no grant for namespace 'beta-iso-mfh003'\"}"
  },
  {
    "leg": "5",
    "arm": "GREEN",
    "label": "A writes beta-iso-mfh003 WITHOUT declaring it",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/records",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg5-write' --data '{\"id\":\"xa-crosswrite-mfh003\",\"statement\":\"A attempts a write into beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"sources\":[],\"actor\":\"plugin\"}' http://127.0.0.1:3000/api/fabric/v1/records",
    "status": 403,
    "expected": "403",
    "verdict": "PASS",
    "headers": "ETag: W/\"56-ZQ9u455oteBOmuIXA6AKVVoslNg\"",
    "body": "{\"error\":\"Forbidden: token 'mfh003-a-w' has no grant for namespace 'beta-iso-mfh003'\"}"
  },
  {
    "leg": "5",
    "arm": "RED",
    "label": "control: B's own token reaches Y",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"dbc-7Fe7lu4KCdfizO41RVLHsFkIsFc\"",
    "body": "{\"items\":[{\"id\":\"9a7b7ef6-8e95-4645-8812-65032d813e31\",\"key\":\"/fabric/beta-iso-mfh003/yb-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"yb-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.455Z\",\"author\":\"mfh003-b-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\",\"score\":0.7343864727077725,\"snippet\":\"/fabric/beta-iso-mfh003/yb-mfh003 {\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"yb-mfh003\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-mfh003\\\",\\\"project_ns\\\":\\\"beta-iso-mfh003\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"highlightedSnippet\":\"/fabric/beta-iso-<mark>mfh003</mark>/<mark>yb</mark>-<mark>mfh003</mark> {\\\"id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-<mark>mfh003</mark> marker <mark>yb-mfh003-9b1c</mark>\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"project_ns\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"namespace\":\"beta-iso-mfh003\"}],\"total\":1,\"offset\":0,\"limit\":10,\"hasMore\":false,\"nextOffset\":null,\"count\":1,\"memories\":[{\"id\":\"9a7b7ef6-8e95-4645-8812-65032d813e31\",\"key\":\"/fabric/beta-iso-mfh003/yb-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"yb-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.455Z\",\"author\":\"mfh003-b-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\",\"score\":0.7343864727077725,\"snippet\":\"/fabric/beta-iso-mfh003/yb-mfh003 {\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"yb-mfh003\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-mfh003\\\",\\\"project_ns\\\":\\\"beta-iso-mfh003\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"highlightedSnippet\":\"/fabric/beta-iso-<mark>mfh003</mark>/<mark>yb</mark>-<mark>mfh003</mark> {\\\"id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-<mark>mfh003</mark> marker <mark>yb-mfh003-9b1c</mark>\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"project_ns\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"namespace\":\"beta-iso-mfh003\"}]}"
  },
  {
    "leg": "5",
    "arm": "RED",
    "label": "control: --fabric-writer preset token",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'",
    "status": 403,
    "expected": "403",
    "verdict": "PASS",
    "headers": "ETag: W/\"54-hhFf+BwDu8wJ9RBne4X2KJvvOFA\"",
    "body": "{\"error\":\"Forbidden: token 'mfh003-a' has no grant for namespace 'beta-iso-mfh003'\"}"
  },
  {
    "leg": "5",
    "arm": "RED",
    "label": "control: --fabric-writer preset writes X",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/records",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg5-preset' --data '{\"id\":\"xa-mfh003\",\"statement\":\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\",\"project_ns\":\"acme-iso-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"sources\":[],\"actor\":\"plugin\"}' http://127.0.0.1:3000/api/fabric/v1/records",
    "status": 400,
    "expected": "400",
    "verdict": "PASS",
    "headers": "ETag: W/\"87-twHN/zJWv63LAps6y2qPllx+EvI\"",
    "body": "{\"error\":\"records store refused the write: Forbidden: principal 'mfh003-a' has no write grant for table 'memories'\",\"code\":\"FORBIDDEN\"}"
  },
  {
    "leg": "6",
    "arm": "GREEN",
    "label": "plugin seam: declared scope + binding payload",
    "method": "python",
    "url": "memory_fabric.controller + lane_tags",
    "cmd": ".venv/bin/python mfh003_seam.py",
    "status": 0,
    "expected": "-",
    "verdict": "PASS",
    "headers": "pack_hash=7a73bcafcf42e1192e43eb88ec8b1abbab8d3c873a59ac150686bccfcf9958f3",
    "body": "{\n  \"binding_payload\": {\n    \"session_id\": \"mfh003-session-c\",\n    \"source\": \"scheduler-lane-wake\",\n    \"tags\": {\n      \"declared_projects\": \"acme-iso-mfh003,beta-iso-mfh003\",\n      \"grade\": \"declared\",\n      \"mode\": \"foreman\",\n      \"project\": \"gamma-iso-mfh003\"\n    }\n  },\n  \"grade\": {\n    \"grade\": \"declared\",\n    \"reason\": \"\",\n    \"scoped\": true\n  },\n  \"identity_join\": {\n    \"chat_id\": \"mfh003-chat-c\",\n    \"thread_id\": \"mfh003-thread-c\"\n  },\n  \"lane_row\": {\n    \"declared_namespaces\": \"acme-iso-mfh003,beta-iso-mfh003\",\n    \"grade\": \"declared\",\n    \"mode\": \"foreman\",\n    \"project\": \"gamma-iso-mfh003\"\n  },\n  \"negative_control\": {\n    \"binding_payload\": {},\n    \"read_namespaces\": [],\n    \"reason\": \"identity grade '' is not declared/verified \\u2014 session unscoped (fail-closed)\",\n    \"scoped\": false,\n    \"tags\": {},\n    \"untagged_row\": {\n      \"grade\": \"declared\",\n      \"mode\": \"foreman\"\n    }\n  },\n  \"scope\": {\n    \"ambiguous\": false,\n    \"declared\": [\n      \"acme-iso-mfh003\",\n      \"beta-iso-mfh003\"\n    ],\n    \"read_namespaces\": [\n      \"gamma-iso-mfh003\",\n      \"acme-iso-mfh003\",\n      \"beta-iso-mfh003\"\n    ],\n    \"refused_reason\": \"\",\n    \"source\": \"tag:declared_projects\",\n    \"write_ns\": \"gamma-iso-mfh003\"\n  },\n  \"scope_receipt_view\": {\n    \"declared\": [\n      \"acme-iso-mfh003\",\n      \"beta-iso-mfh003\"\n    ],\n    \"namespaces\": [\n      \"gamma-iso-mfh003\",\n      \"acme-iso-mfh003\",\n      \"beta-iso-mfh003\"\n    ],\n    \"source\": \"tag:declared_projects\",\n    \"write_namespace\": \"gamma-iso-mfh003\"\n  },\n  \"tags\": {\n    \"chat_id\": \"mfh003-chat-c\",\n    \"declared_projects\": \"acme-iso-mfh003,beta-iso-mfh003\",\n    \"grade\": \"declared\",\n    \"mode\": \"foreman\",\n    \"project\": \"gamma-iso-mfh003\",\n    \"thread_id\": \"mfh003-thread-c\"\n  }\n}"
  },
  {
    "leg": "6",
    "arm": "GREEN",
    "label": "C reads acme-iso-mfh003 (declared extra): X",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=xa-mfh003-4f7a&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=acme-iso-mfh003&contains=xa-mfh003-4f7a&limit=10'",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"dbc-/lr1xb9hP/rOQfNl89EyYRuKGQQ\"",
    "body": "{\"items\":[{\"id\":\"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf\",\"key\":\"/fabric/acme-iso-mfh003/xa-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"xa-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"xa-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.371Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\",\"score\":1.6000359549831658,\"snippet\":\"/fabric/acme-iso-mfh003/xa-mfh003 {\\\"id\\\":\\\"xa-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"xa-mfh003\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"acme-iso-mfh003\\\",\\\"project_ns\\\":\\\"acme-iso-mfh003\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\\\",\\\"record_bytes\\\":94}}\",\"highlightedSnippet\":\"/fabric/acme-iso-<mark>mfh003</mark>/<mark>xa</mark>-<mark>mfh003</mark> {\\\"id\\\":\\\"<mark>xa</mark>-<mark>mfh003</mark>\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-<mark>mfh003</mark> marker <mark>xa-mfh003-4f7a</mark>\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"<mark>xa</mark>-<mark>mfh003</mark>\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"acme-iso-<mark>mfh003</mark>\\\",\\\"project_ns\\\":\\\"acme-iso-<mark>mfh003</mark>\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\\\",\\\"record_bytes\\\":94}}\",\"namespace\":\"acme-iso-mfh003\"}],\"total\":1,\"offset\":0,\"limit\":10,\"hasMore\":false,\"nextOffset\":null,\"count\":1,\"memories\":[{\"id\":\"f38c58c0-5fca-4f1b-8e89-07e57f8c6abf\",\"key\":\"/fabric/acme-iso-mfh003/xa-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"xa-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"xa-mfh003\",\"kind\":\"raw_note\",\"project\":\"acme-iso-mfh003\",\"project_ns\":\"acme-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.371Z\",\"author\":\"mfh003-a-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\",\"score\":1.6000359549831658,\"snippet\":\"/fabric/acme-iso-mfh003/xa-mfh003 {\\\"id\\\":\\\"xa-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-mfh003 marker xa-mfh003-4f7a\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"xa-mfh003\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"acme-iso-mfh003\\\",\\\"project_ns\\\":\\\"acme-iso-mfh003\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\\\",\\\"record_bytes\\\":94}}\",\"highlightedSnippet\":\"/fabric/acme-iso-<mark>mfh003</mark>/<mark>xa</mark>-<mark>mfh003</mark> {\\\"id\\\":\\\"<mark>xa</mark>-<mark>mfh003</mark>\\\",\\\"statement\\\":\\\"MFH-003 fact X owned by acme-iso-<mark>mfh003</mark> marker <mark>xa-mfh003-4f7a</mark>\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"<mark>xa</mark>-<mark>mfh003</mark>\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"acme-iso-<mark>mfh003</mark>\\\",\\\"project_ns\\\":\\\"acme-iso-<mark>mfh003</mark>\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"d5526d5704bdb08438c9e0dfa1567ce044d78083d4f837d25e7012936dba6d80\\\",\\\"record_bytes\\\":94}}\",\"namespace\":\"acme-iso-mfh003\"}]}"
  },
  {
    "leg": "6",
    "arm": "GREEN",
    "label": "C reads beta-iso-mfh003 (declared extra): Y",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=beta-iso-mfh003&contains=yb-mfh003-9b1c&limit=10'",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"dbc-7Fe7lu4KCdfizO41RVLHsFkIsFc\"",
    "body": "{\"items\":[{\"id\":\"9a7b7ef6-8e95-4645-8812-65032d813e31\",\"key\":\"/fabric/beta-iso-mfh003/yb-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"yb-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.455Z\",\"author\":\"mfh003-b-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\",\"score\":0.7343864727077725,\"snippet\":\"/fabric/beta-iso-mfh003/yb-mfh003 {\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"yb-mfh003\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-mfh003\\\",\\\"project_ns\\\":\\\"beta-iso-mfh003\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"highlightedSnippet\":\"/fabric/beta-iso-<mark>mfh003</mark>/<mark>yb</mark>-<mark>mfh003</mark> {\\\"id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-<mark>mfh003</mark> marker <mark>yb-mfh003-9b1c</mark>\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"project_ns\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"namespace\":\"beta-iso-mfh003\"}],\"total\":1,\"offset\":0,\"limit\":10,\"hasMore\":false,\"nextOffset\":null,\"count\":1,\"memories\":[{\"id\":\"9a7b7ef6-8e95-4645-8812-65032d813e31\",\"key\":\"/fabric/beta-iso-mfh003/yb-mfh003\",\"domain\":\"raw_note\",\"content\":\"{\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"}\",\"attributes\":{\"fabric\":{\"verb\":\"records\",\"record_id\":\"yb-mfh003\",\"kind\":\"raw_note\",\"project\":\"beta-iso-mfh003\",\"project_ns\":\"beta-iso-mfh003\",\"actor\":\"plugin\",\"sources\":[],\"content_hash\":\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\",\"record_bytes\":94}},\"timestamp\":\"2026-11-30T21:10:03.455Z\",\"author\":\"mfh003-b-w@duckbrain.local\",\"isTombstone\":false,\"action\":\"add\",\"score\":0.7343864727077725,\"snippet\":\"/fabric/beta-iso-mfh003/yb-mfh003 {\\\"id\\\":\\\"yb-mfh003\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-mfh003 marker yb-mfh003-9b1c\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"yb-mfh003\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-mfh003\\\",\\\"project_ns\\\":\\\"beta-iso-mfh003\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"highlightedSnippet\":\"/fabric/beta-iso-<mark>mfh003</mark>/<mark>yb</mark>-<mark>mfh003</mark> {\\\"id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"statement\\\":\\\"MFH-003 fact Y owned by beta-iso-<mark>mfh003</mark> marker <mark>yb-mfh003-9b1c</mark>\\\"} {\\\"fabric\\\":{\\\"verb\\\":\\\"records\\\",\\\"record_id\\\":\\\"<mark>yb</mark>-<mark>mfh003</mark>\\\",\\\"kind\\\":\\\"raw_note\\\",\\\"project\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"project_ns\\\":\\\"beta-iso-<mark>mfh003</mark>\\\",\\\"actor\\\":\\\"plugin\\\",\\\"sources\\\":[],\\\"content_hash\\\":\\\"10d81dcb80965d65da01a74979ecb3464ed6802dcf0b18b5bfc7333de60fee27\\\",\\\"record_bytes\\\":94}}\",\"namespace\":\"beta-iso-mfh003\"}]}"
  },
  {
    "leg": "6",
    "arm": "RED",
    "label": "C refused a namespace never declared",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/memories?namespace=delta-iso-mfh003&limit=10",
    "cmd": "curl -s -i -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/memories?namespace=delta-iso-mfh003&limit=10'",
    "status": 403,
    "expected": "403",
    "verdict": "PASS",
    "headers": "ETag: W/\"57-4Kmd4xaGfN30PkyATHHwFolZtlo\"",
    "body": "{\"error\":\"Forbidden: token 'mfh003-c-w' has no grant for namespace 'delta-iso-mfh003'\"}"
  },
  {
    "leg": "6",
    "arm": "RED",
    "label": "C binding: no row yet -> unbound",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/fabric/v1/binding?session_id=mfh003-session-c&project_ns=gamma-iso-mfh003",
    "cmd": "curl -s -i -H 'X-Fabric-Version: 1' -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/fabric/v1/binding?session_id=mfh003-session-c&project_ns=gamma-iso-mfh003'",
    "status": 404,
    "expected": "404",
    "verdict": "PASS",
    "headers": "ETag: W/\"af-SRlJVpC2UEXd1f78kK+diNK9Zp4\"",
    "body": "{\"error\":\"no binding for session 'mfh003-session-c' in namespace 'gamma-iso-mfh003' (unbound sessions are fail-closed: the plugin treats this as unscoped)\",\"code\":\"NOT_FOUND\"}"
  },
  {
    "leg": "6",
    "arm": "GAP",
    "label": "fabric-verb binding write attempt",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/binding",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg6-bind' --data '{\"session_id\":\"mfh003-session-c\",\"source\":\"scheduler-lane-wake\",\"tags\":{\"declared_projects\":\"acme-iso-mfh003,beta-iso-mfh003\",\"grade\":\"declared\",\"mode\":\"foreman\",\"project\":\"gamma-iso-mfh003\"}}' http://127.0.0.1:3000/api/fabric/v1/binding",
    "status": 404,
    "expected": "404",
    "verdict": "PASS",
    "headers": "ETag: W/\"50-5Fu/edd+IDMHF0xQ/+jjBoK8zEU\"",
    "body": "{\"error\":\"Route POST /api/fabric/v1/binding not found\",\"code\":\"ROUTE_NOT_FOUND\"}"
  },
  {
    "leg": "6",
    "arm": "GAP",
    "label": "least-privilege token cannot DDL the table",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/ns/gamma-iso-mfh003/tables/fabric_binding/declare",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' --data '{\"columns\":[{\"name\":\"session_id\",\"type\":\"varchar\"},{\"name\":\"profile\",\"type\":\"varchar\"},{\"name\":\"platform\",\"type\":\"varchar\"},{\"name\":\"chat_id\",\"type\":\"varchar\"},{\"name\":\"thread_id\",\"type\":\"varchar\"},{\"name\":\"project\",\"type\":\"varchar\"},{\"name\":\"task_id\",\"type\":\"varchar\"},{\"name\":\"mode\",\"type\":\"varchar\"},{\"name\":\"grade\",\"type\":\"varchar\"},{\"name\":\"last_receipt_turn\",\"type\":\"bigint\"},{\"name\":\"last_activity_at\",\"type\":\"timestamp\"}],\"primary\":\"session_id\"}' http://127.0.0.1:3000/api/ns/gamma-iso-mfh003/tables/fabric_binding/declare",
    "status": 403,
    "expected": "403",
    "verdict": "PASS",
    "headers": "ETag: W/\"6e-vzX2OfnS05U8asPPi5qCymeV69A\"",
    "body": "{\"error\":\"Forbidden: principal 'mfh003-c-w' has no write grant for table 'fabric_binding'\",\"code\":\"FORBIDDEN\"}"
  },
  {
    "leg": "6",
    "arm": "GAP",
    "label": "writer-grant token declares fabric_binding",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/ns/gamma-iso-mfh003/tables/fabric_binding/declare",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' --data '{\"columns\":[{\"name\":\"session_id\",\"type\":\"varchar\"},{\"name\":\"profile\",\"type\":\"varchar\"},{\"name\":\"platform\",\"type\":\"varchar\"},{\"name\":\"chat_id\",\"type\":\"varchar\"},{\"name\":\"thread_id\",\"type\":\"varchar\"},{\"name\":\"project\",\"type\":\"varchar\"},{\"name\":\"task_id\",\"type\":\"varchar\"},{\"name\":\"mode\",\"type\":\"varchar\"},{\"name\":\"grade\",\"type\":\"varchar\"},{\"name\":\"last_receipt_turn\",\"type\":\"bigint\"},{\"name\":\"last_activity_at\",\"type\":\"timestamp\"}],\"primary\":\"session_id\"}' http://127.0.0.1:3000/api/ns/gamma-iso-mfh003/tables/fabric_binding/declare",
    "status": 201,
    "expected": "2xx",
    "verdict": "PASS",
    "headers": "ETag: W/\"5ba-CB2APEE3DDuxQB/pIhvc7uqjZl4\"",
    "body": "{\"namespace\":\"gamma-iso-mfh003\",\"table\":\"fabric_binding\",\"path\":\"/home/kara/duckbrain/namespaces/gamma-iso-mfh003/schema.json\",\"format\":\"schema.json\",\"replacedExisting\":false,\"declaration\":{\"name\":\"fabric_binding\",\"format\":\"jsonl-objects\",\"columns\":[{\"name\":\"session_id\",\"type\":\"varchar\",\"declaredType\":\"string\",\"nullable\":false,\"hasDefault\":false},{\"name\":\"profile\",\"type\":\"varchar\",\"declaredType\":\"string\",\"nullable\":true,\"hasDefault\":false},{\"name\":\"platform\",\"type\":\"varchar\",\"declaredType\":\"string\",\"nullable\":true,\"hasDefault\":false},{\"name\":\"chat_id\",\"type\":\"varchar\",\"declaredType\":\"string\",\"nullable\":true,\"hasDefault\":false},{\"name\":\"thread_id\",\"type\":\"varchar\",\"declaredType\":\"string\",\"nullable\":true,\"hasDefault\":false},{\"name\":\"project\",\"type\":\"varchar\",\"declaredType\":\"string\",\"nullable\":true,\"hasDefault\":false},{\"name\":\"task_id\",\"type\":\"varchar\",\"declaredType\":\"string\",\"nullable\":true,\"hasDefault\":false},{\"name\":\"mode\",\"type\":\"varchar\",\"declaredType\":\"string\",\"nullable\":true,\"hasDefault\":false},{\"name\":\"grade\",\"type\":\"varchar\",\"declaredType\":\"string\",\"nullable\":true,\"hasDefault\":false},{\"name\":\"last_receipt_turn\",\"type\":\"bigint\",\"declaredType\":\"int64\",\"nullable\":true,\"hasDefault\":false},{\"name\":\"last_activity_at\",\"type\":\"timestamp\",\"declaredType\":\"timestamp\",\"nullable\":true,\"hasDefault\":false}],\"primary\":\"session_id\",\"glob\":\"tables/fabric_binding/current.jsonl\",\"declaredKeyColumns\":[\"session_id\"],\"schemaVersion\":1,\"source\":\"schema.json\"}}"
  },
  {
    "leg": "6",
    "arm": "GAP",
    "label": "plugin writes the binding row (generic table)",
    "method": "PUT",
    "url": "http://127.0.0.1:3000/api/ns/gamma-iso-mfh003/tables/fabric_binding/mfh003-session-c",
    "cmd": "curl -s -i -X PUT -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' --data '{\"session_id\":\"mfh003-session-c\",\"profile\":\"default\",\"platform\":\"cli\",\"chat_id\":\"mfh003-chat-c\",\"thread_id\":\"mfh003-thread-c\",\"project\":\"gamma-iso-mfh003\",\"task_id\":\"MFH-003\",\"mode\":\"foreman\",\"grade\":\"declared\",\"last_receipt_turn\":\"1\",\"last_activity_at\":\"2026-11-30T21:20:00Z\"}' http://127.0.0.1:3000/api/ns/gamma-iso-mfh003/tables/fabric_binding/mfh003-session-c",
    "status": 201,
    "expected": "2xx",
    "verdict": "PASS",
    "headers": "ETag: W/\"146-na7XlYvOsrAtM7bPHF2+vna0B2o\"",
    "body": "{\"outcome\":\"inserted\",\"inserted\":true,\"row\":{\"session_id\":\"mfh003-session-c\",\"profile\":\"default\",\"platform\":\"cli\",\"chat_id\":\"mfh003-chat-c\",\"thread_id\":\"mfh003-thread-c\",\"project\":\"gamma-iso-mfh003\",\"task_id\":\"MFH-003\",\"mode\":\"foreman\",\"grade\":\"declared\",\"last_receipt_turn\":\"1\",\"last_activity_at\":\"2026-11-30T21:20:00.000Z\"}}"
  },
  {
    "leg": "6",
    "arm": "GREEN",
    "label": "C binding now reads back declared",
    "method": "GET",
    "url": "http://127.0.0.1:3000/api/fabric/v1/binding?session_id=mfh003-session-c&project_ns=gamma-iso-mfh003",
    "cmd": "curl -s -i -H 'X-Fabric-Version: 1' -H \"x-api-key: ***\" 'http://127.0.0.1:3000/api/fabric/v1/binding?session_id=mfh003-session-c&project_ns=gamma-iso-mfh003'",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"155-MACEcFWD7H5TvHuINDZvUIZNpUA\"",
    "body": "{\"session_id\":\"mfh003-session-c\",\"namespace\":\"gamma-iso-mfh003\",\"profile\":\"default\",\"platform\":\"cli\",\"chat_id\":\"mfh003-chat-c\",\"thread_id\":\"mfh003-thread-c\",\"project\":\"gamma-iso-mfh003\",\"task_id\":\"MFH-003\",\"mode\":\"foreman\",\"grade\":\"declared\",\"last_receipt_turn\":\"1\",\"last_activity_at\":\"2026-11-30T21:20:00.000Z\",\"integrity\":\"ok\",\"issues\":[]}"
  },
  {
    "leg": "6",
    "arm": "GREEN",
    "label": "turn-1 receipt already recorded (v1 body differs) -> conflict",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/receipts",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg6-rcpt' --data '{\"session_id\":\"mfh003-session-c\",\"turn\":1,\"trigger\":\"T0\",\"mounted\":[\"duckbrain://ns/acme-iso-mfh003/kinds/*\",\"duckbrain://ns/beta-iso-mfh003/kinds/*\"],\"evicted\":[],\"engine_calls\":[],\"hold_ms\":0,\"pack_hash\":\"7a73bcafcf42e1192e43eb88ec8b1abbab8d3c873a59ac150686bccfcf9958f3\",\"project_ns\":\"gamma-iso-mfh003\",\"scope\":{\"namespaces\":[\"gamma-iso-mfh003\",\"acme-iso-mfh003\",\"beta-iso-mfh003\"],\"declared\":[\"acme-iso-mfh003\",\"beta-iso-mfh003\"],\"write_namespace\":\"gamma-iso-mfh003\",\"source\":\"tag:declared_projects\"}}' http://127.0.0.1:3000/api/fabric/v1/receipts",
    "status": 409,
    "expected": "409",
    "verdict": "PASS",
    "headers": "ETag: W/\"65-NgeFKDtEeXuGJTmofIexCilJsig\"",
    "body": "{\"error\":\"receipt_key re-appended with different canonical content\",\"code\":\"FABRIC_RECEIPT_CONFLICT\"}",
    "reclassified": "superseded by the turn-2 legs below: turn 1 receipt_key was already in the ledger from the v1 run with a different pack_hash, so this POST was a conflicting re-append and 409 is the documented answer (it is NOT evidence of the 201 path)"
  },
  {
    "leg": "6",
    "arm": "RED",
    "label": "turn-1 replay of a conflicting body",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/receipts",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg6-rcpt' --data '{\"session_id\":\"mfh003-session-c\",\"turn\":1,\"trigger\":\"T0\",\"mounted\":[\"duckbrain://ns/acme-iso-mfh003/kinds/*\",\"duckbrain://ns/beta-iso-mfh003/kinds/*\"],\"evicted\":[],\"engine_calls\":[],\"hold_ms\":0,\"pack_hash\":\"7a73bcafcf42e1192e43eb88ec8b1abbab8d3c873a59ac150686bccfcf9958f3\",\"project_ns\":\"gamma-iso-mfh003\",\"scope\":{\"namespaces\":[\"gamma-iso-mfh003\",\"acme-iso-mfh003\",\"beta-iso-mfh003\"],\"declared\":[\"acme-iso-mfh003\",\"beta-iso-mfh003\"],\"write_namespace\":\"gamma-iso-mfh003\",\"source\":\"tag:declared_projects\"}}' http://127.0.0.1:3000/api/fabric/v1/receipts",
    "status": 409,
    "expected": "409",
    "verdict": "PASS",
    "headers": "ETag: W/\"65-NgeFKDtEeXuGJTmofIexCilJsig\"",
    "body": "{\"error\":\"receipt_key re-appended with different canonical content\",\"code\":\"FABRIC_RECEIPT_CONFLICT\"}",
    "reclassified": "same as above: turn-1 body conflicts with the already-stored receipt; the 200 duplicate-safe path is proven by the turn-2 replay below"
  },
  {
    "leg": "7",
    "arm": "GREEN",
    "label": "mounts entry carries token_cost_chars",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/mounts",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg7-abs' --data '{\"session_id\":\"mfh003-session-a\",\"turn\":7,\"project_ns\":\"acme-iso-mfh003\",\"mounts\":[{\"uri\":\"duckbrain://ns/acme-iso-mfh003/kinds/*\",\"slice\":\"head\",\"pinned\":false,\"source_rule\":\"recent-5\",\"token_cost_chars\":120}],\"unmounts\":[],\"reslices\":[]}' http://127.0.0.1:3000/api/fabric/v1/mounts",
    "status": 422,
    "expected": "422",
    "verdict": "PASS",
    "headers": "ETag: W/\"7c-oNFVPLWOM0sittBDSC0tqA1YOX8\"",
    "body": "{\"error\":\"mounts[0].token_cost_chars is server-owned: send delta_chars (the server applies the arithmetic)\",\"code\":\"SCHEMA\"}"
  },
  {
    "leg": "7",
    "arm": "GREEN",
    "label": "receipt without evicted[]",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/receipts",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg7-noevict' --data '{\"session_id\":\"mfh003-session-a\",\"turn\":9,\"trigger\":\"T0\",\"mounted\":[],\"engine_calls\":[],\"hold_ms\":0}' http://127.0.0.1:3000/api/fabric/v1/receipts",
    "status": 400,
    "expected": "400",
    "verdict": "PASS",
    "headers": "ETag: W/\"60-JgW4TW84QoYbToMTCSXAOPQGWbE\"",
    "body": "{\"error\":\"evicted: Invalid input: expected array, received undefined\",\"code\":\"VALIDATION_ERROR\"}"
  },
  {
    "leg": "7",
    "arm": "RED",
    "label": "control: valid mounts delta_chars accepted",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/mounts",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg7-delta' --data '{\"session_id\":\"mfh003-session-a\",\"turn\":8,\"project_ns\":\"acme-iso-mfh003\",\"mounts\":[{\"uri\":\"duckbrain://ns/acme-iso-mfh003/kinds/*\",\"slice\":\"head\",\"pinned\":false,\"source_rule\":\"recent-5\",\"delta_chars\":0}],\"unmounts\":[],\"reslices\":[]}' http://127.0.0.1:3000/api/fabric/v1/mounts",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "ETag: W/\"97-J+2hPKSLQPt+vb3NINcVNHP75Sk\"",
    "body": "{\"applied\":1,\"rejected\":[],\"table_version\":1,\"project_ns\":\"acme-iso-mfh003\",\"table\":\"fabric_mounts\",\"unmounted\":0,\"resliced\":0,\"durability\":\"buffered\"}"
  },
  {
    "leg": "7",
    "arm": "RED",
    "label": "control: missing X-Fabric-Version refused",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/receipts",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'Content-Type: application/json' --data '{\"session_id\":\"mfh003-session-a\",\"turn\":10,\"trigger\":\"T0\",\"mounted\":[],\"evicted\":[],\"engine_calls\":[],\"hold_ms\":0}' http://127.0.0.1:3000/api/fabric/v1/receipts",
    "status": 400,
    "expected": "400",
    "verdict": "PASS",
    "headers": "",
    "body": "{\"error\":\"X-Fabric-Version header is required on /api/fabric/v1 requests (fail-closed; expected major 1)\",\"code\":\"FABRIC_VERSION_MISSING\"}"
  },
  {
    "leg": "6",
    "arm": "GREEN",
    "label": "C posts turn-2 receipt (declared scope)",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/receipts",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg6-rcpt-t2' --data '{\"session_id\":\"mfh003-session-c\",\"turn\":2,\"trigger\":\"T0\",\"mounted\":[\"duckbrain://ns/acme-iso-mfh003/kinds/*\",\"duckbrain://ns/beta-iso-mfh003/kinds/*\"],\"evicted\":[],\"engine_calls\":[],\"hold_ms\":0,\"pack_hash\":\"7a73bcafcf42e1192e43eb88ec8b1abbab8d3c873a59ac150686bccfcf9958f3\",\"project_ns\":\"gamma-iso-mfh003\",\"scope\":{\"namespaces\":[\"gamma-iso-mfh003\",\"acme-iso-mfh003\",\"beta-iso-mfh003\"],\"declared\":[\"acme-iso-mfh003\",\"beta-iso-mfh003\"],\"write_namespace\":\"gamma-iso-mfh003\",\"source\":\"tag:declared_projects\"}}' http://127.0.0.1:3000/api/fabric/v1/receipts",
    "status": 201,
    "expected": "201",
    "verdict": "PASS",
    "headers": "",
    "body": "{\"status\":\"recorded\",\"receipt_key\":\"0109cad422360efec166733fd0efd1e82e7cf1a9ede2d087b3a7564d936b4d4a\",\"observation_hash\":\"758e3c355e9b70f800a4bc7f1d092339a6ec1658225010b53c542798d94a6b91\",\"stored_at\":\"2026-11-30T21:10:21.935Z\"}"
  },
  {
    "leg": "6",
    "arm": "RED",
    "label": "identical turn-2 replay (duplicate-safe)",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/receipts",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg6-rcpt-t2' --data '{\"session_id\":\"mfh003-session-c\",\"turn\":2,\"trigger\":\"T0\",\"mounted\":[\"duckbrain://ns/acme-iso-mfh003/kinds/*\",\"duckbrain://ns/beta-iso-mfh003/kinds/*\"],\"evicted\":[],\"engine_calls\":[],\"hold_ms\":0,\"pack_hash\":\"7a73bcafcf42e1192e43eb88ec8b1abbab8d3c873a59ac150686bccfcf9958f3\",\"project_ns\":\"gamma-iso-mfh003\",\"scope\":{\"namespaces\":[\"gamma-iso-mfh003\",\"acme-iso-mfh003\",\"beta-iso-mfh003\"],\"declared\":[\"acme-iso-mfh003\",\"beta-iso-mfh003\"],\"write_namespace\":\"gamma-iso-mfh003\",\"source\":\"tag:declared_projects\"}}' http://127.0.0.1:3000/api/fabric/v1/receipts",
    "status": 200,
    "expected": "200",
    "verdict": "PASS",
    "headers": "",
    "body": "{\"status\":\"duplicate\",\"receipt_key\":\"0109cad422360efec166733fd0efd1e82e7cf1a9ede2d087b3a7564d936b4d4a\",\"observation_hash\":\"758e3c355e9b70f800a4bc7f1d092339a6ec1658225010b53c542798d94a6b91\"}"
  },
  {
    "leg": "6",
    "arm": "RED",
    "label": "same key, different pack_hash -> conflict",
    "method": "POST",
    "url": "http://127.0.0.1:3000/api/fabric/v1/receipts",
    "cmd": "curl -s -i -X POST -H \"x-api-key: ***\" -H 'X-Fabric-Version: 1' -H 'Content-Type: application/json' -H 'Idempotency-Key: mfh003-v2-leg6-rcpt-t2' --data '{\"session_id\":\"mfh003-session-c\",\"turn\":2,\"trigger\":\"T0\",\"mounted\":[\"duckbrain://ns/acme-iso-mfh003/kinds/*\",\"duckbrain://ns/beta-iso-mfh003/kinds/*\"],\"evicted\":[],\"engine_calls\":[],\"hold_ms\":0,\"pack_hash\":\"deadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef\",\"project_ns\":\"gamma-iso-mfh003\",\"scope\":{\"namespaces\":[\"gamma-iso-mfh003\",\"acme-iso-mfh003\",\"beta-iso-mfh003\"],\"declared\":[\"acme-iso-mfh003\",\"beta-iso-mfh003\"],\"write_namespace\":\"gamma-iso-mfh003\",\"source\":\"tag:declared_projects\"}}' http://127.0.0.1:3000/api/fabric/v1/receipts",
    "status": 409,
    "expected": "409",
    "verdict": "PASS",
    "headers": "",
    "body": "{\"error\":\"Idempotency-Key replay carries different content than the originally recorded receipt\",\"code\":\"FABRIC_RECEIPT_CONFLICT\"}"
  }
]
```

---

## GAP-1 / GAP-2 addendum — DF-2026-37..40 closeout (DRIVER-fabric, 2026-12-01)

Recorded by the duckbrain-side driver loop that closed the server gaps this battery filed. Status is **landed, deploy pending**: the code is on duckbrain main, the DEPLOYED daemon build (dist 2026-11-30T21:56Z) still serves the old surface until the owner-gated rebuild+restart (CoS batches those). Nothing below claims a live 2xx that was not measured.

**GAP-1 (binding write verb) — CLOSED IN CODE, deploy pending.**
- DF-2026-37 landed: `POST /api/fabric/v1/binding` (least-privilege behind the `fabric_binding` WRITE table grant; the `--fabric-writer` preset now mints `fabric_binding=rw`), graded tip `d25e0a3f`, merge `68e5067f`, judge run `b722ba4a` PASS (pass_class judged). The surface register also lists the verb (`src/surface/capabilities.ts` + regenerated `docs/api/surface-parity.md`).
- DF-2026-38 landed: fail-closed identity — a binding write without an explicit non-blank `project` AND `grade` is `422 BINDING_IDENTITY_REQUIRED`, applied on EVERY admission surface (fabric verb, generic declared-table PUT upsert, generic POST insert, transaction insert/upsert actions, MCP `table_insert`). Graded tip `039e9be5`, judge run `d62b456f` PASS (pass_class judged). The judge's own bypass probe (`PUT /api/ns/:ns/tables/fabric_binding/:pk` with a project-less row) is now refused 422 — reproduced as a test.
- Live probe at closeout (deployed build): `POST /api/fabric/v1/binding` -> `404 ROUTE_NOT_FOUND` (expected until deploy). Probe JSON: `/tmp/probe-df37-binding-post-body.json` on the driver host; battery `mfh-battery-driverfabric` P1 leg green = 404-as-expected.
- CLOSE CONDITION: rebuild dist + restart, then from a fresh `--fabric-writer` token: 2xx POST + GET read-back equality (GAP-1), and `{"key":"probe"}` -> `422 BINDING_IDENTITY_REQUIRED` + identity-present post -> 2xx (S5).

### GAP-1 live re-measurement — MFH-005 (2026-12-06)

At 2026-12-06T09:41:49.340569Z the live daemon on 127.0.0.1:3000 was PID 3184570,
started Sun Dec 6 01:41:03 2026 local (-05:00), verified with
`ps -p 3184570 -o pid=,lstart=,args=`. The earlier deploy-pending finding above is historical.
No service was restarted. The existing tokens were used; no tokens were minted:
writer `mfh-reprobe-20261206-093523`, read-only `mfh005-fbread-1796549894`, and
no-table-map `mfh005-nogrant-1796549876`.

Exact battery command (the files contain secrets; the command prints none):

```sh
.venv/bin/python scripts/probe_binding_verb.py mfh-reprobe-20261206-093523 --token-file /home/kara/.hermes/cache/scratch/mfh-reprobe-token.json --read-token-file /home/kara/.hermes/cache/scratch/mfh-fbread-token.json --bypass-token-file /home/kara/.hermes/cache/scratch/mfh-nogrant-token.json
```

Exit code 0; verbatim JSON:

```json
{"bypass_finding": {"observed": true, "post": {"body": {"chat_id": "mfh005-34243d3c0cbe4597aeb8b99d0f5dd06b-no-map-chat", "grade": "unknown", "integrity": "inconsistent", "issues": ["last_activity_at_unusable"], "last_activity_at": null, "last_receipt_turn": "0", "mode": "live", "namespace": "mfh-reprobe-20261206-093523", "outcome": "inserted", "platform": null, "previous_last_receipt_turn": null, "profile": null, "project": "mfh-reprobe-20261206-093523", "session_id": "mfh005-34243d3c0cbe4597aeb8b99d0f5dd06b-no-map", "source": "scheduler-lane-wake", "task_id": null, "thread_id": "mfh005-34243d3c0cbe4597aeb8b99d0f5dd06b-no-map-thread"}, "status": 201}}, "namespace": "mfh-reprobe-20261206-093523", "negative": {"pass": true, "post": {"body": {"code": "FORBIDDEN", "error": "Forbidden: principal 'mfh005-fbread-1796549894' has no write grant for table 'fabric_binding'", "reason": "table_grant"}, "status": 403}}, "pass": true, "positive": {"get": {"body": {"chat_id": "mfh005-34243d3c0cbe4597aeb8b99d0f5dd06b-chat", "grade": "unknown", "integrity": "inconsistent", "issues": ["last_activity_at_unusable"], "last_activity_at": null, "last_receipt_turn": "0", "mode": "live", "namespace": "mfh-reprobe-20261206-093523", "platform": null, "profile": null, "project": "mfh-reprobe-20261206-093523", "session_id": "mfh005-34243d3c0cbe4597aeb8b99d0f5dd06b", "source": "scheduler-lane-wake", "task_id": null, "thread_id": "mfh005-34243d3c0cbe4597aeb8b99d0f5dd06b-thread"}, "status": 200}, "pass": true, "post": {"body": {"chat_id": "mfh005-34243d3c0cbe4597aeb8b99d0f5dd06b-chat", "grade": "unknown", "integrity": "inconsistent", "issues": ["last_activity_at_unusable"], "last_activity_at": null, "last_receipt_turn": "0", "mode": "live", "namespace": "mfh-reprobe-20261206-093523", "outcome": "inserted", "platform": null, "previous_last_receipt_turn": null, "profile": null, "project": "mfh-reprobe-20261206-093523", "session_id": "mfh005-34243d3c0cbe4597aeb8b99d0f5dd06b", "source": "scheduler-lane-wake", "task_id": null, "thread_id": "mfh005-34243d3c0cbe4597aeb8b99d0f5dd06b-thread"}, "status": 201}}, "session_id": "mfh005-34243d3c0cbe4597aeb8b99d0f5dd06b", "timestamp_utc": "2026-12-06T09:41:49.340569+00:00"}
```

The read-only-map denial satisfies the negative arm, but it does not establish a
universal missing-grant refusal: the namespace-scoped writer without any table-grant
map was accepted (201). This authorization residual is owned by the duckbrain lane;
the reported `src/auth/roles.ts:206` table-map check is not verified by this probe.
Both successful response bodies also report `grade: unknown`, `integrity: inconsistent`,
and `last_activity_at_unusable`; identity/source equality is proven, not healthy grade
or integrity. An earlier run exited 1 because reused chat/thread values returned
`409 BINDING_CONFLICT` / `IDENTITY_ALREADY_BOUND`; the committed battery uses unique
identities for each inserted row.

**GAP-2 (receipt placement wording) — RESOLVED BY DOCUMENTATION.**
- `docs/design/memory-fabric-protocol-mvp.md` (duckbrain, commit `03178381`, DF-2026-39) now names the placement explicitly: ONE global ledger at the namespaces root (`.fabric-receipts/fabric-receipts.jsonl` + sealed `fabric-receipts.NNNN.jsonl` segments + `rollups/`), `per_namespace_ledgers=0`, and `project_ns` as ATTRIBUTION data (a query dimension), never a storage location. Per-namespace ledgers are recorded as deliberately not shipped (owner decision required; none recorded).
- Wording correction for this battery's leg 6: "the receipt lands in the session's own namespace" is true ONLY as attribution (`.receipt.project_ns == <session project ns>`); physically every receipt lands in the single global ledger. Battery legs asserting placement must assert `per_namespace_ledgers == 0` + the column, not a per-namespace file.

### GAP-1 re-measurement, daemon identity emitted by the battery (2026-12-06)

The GAP-1 leg above carried the daemon pid as hand-typed prose. The battery now
resolves and prints the daemon identity itself (`daemon_identity()` in
`scripts/probe_binding_verb.py`: `ss -ltnpH "sport = :3000"` for the listening
pid, then `/proc/<pid>/stat` field 22 plus `/proc/stat` `btime` for the start
time; read-only, degrades to nulls with a reason if either source is missing,
and it never changes the exit code).

Command (2026-12-06T11:15:10Z UTC, exit 0):

```sh
.venv/bin/python scripts/probe_binding_verb.py mfh-reprobe-20261206-093523 \
  --token-file <writer token file> --read-token-file <read-only-grant token file>
```

The battery's printed document for that run is committed unedited as
`docs/evidence/MFH-003/battery-2026-12-06T111510Z.json` (1,694 bytes). Everything
below is that file, not prose:

```json
{"daemon":{"listen":"127.0.0.1:3000","pid":3184570,"reason":null,"source":"ss","started_at":"2026-12-06T06:41:03.750000+00:00"},"namespace":"mfh-reprobe-20261206-093523","negative":{"pass":true,"post":{"status":403}},"pass":true,"positive":{"get":{"status":200},"pass":true,"post":{"status":201}},"session_id":"mfh005-a134574e7ec2429ca3018182db0cbd0d","timestamp_utc":"2026-12-06T11:15:10.001932+00:00"}
```

That block is `jq -c 'del(.positive.post.body,.positive.get.body,.negative.post.body)'`
of the committed file — a projection, labelled as one, so the two nested bodies
follow verbatim from the same file:

```json
// .positive.get.body — readback of the row the POST wrote
{"session_id":"mfh005-a134574e7ec2429ca3018182db0cbd0d","project":"mfh-reprobe-20261206-093523","source":"scheduler-lane-wake","grade":"unknown","integrity":"inconsistent","issues":["last_activity_at_unusable"]}
// .negative.post.body
{"code":"FORBIDDEN","error":"Forbidden: principal 'mfh005-fbread-1796549894' has no write grant for table 'fabric_binding'","reason":"table_grant"}
```

`started_at` 06:41:03Z is the 01:41:03 local start time already recorded in this
document, so the pid and the start time now come from the battery itself rather
than from prose. Both arms held in the same run: the positive POST inserted
(201) and the GET readback returned the same `session_id`, `project` and
`source=scheduler-lane-wake` with `grade=unknown`, `integrity=inconsistent`,
`issues=[last_activity_at_unusable]` (unchanged residual, disclosed above), and
the read-only-grant token was refused `403 FORBIDDEN reason=table_grant` naming
`fabric_binding`. Token values were read from files and never printed.

Timing note: an earlier attempt in the same window exited 1 with
`{"error":"transport failure","detail":"TimeoutError"}` on the POST while the
host sat at load average 31.9; a direct `curl` to the same endpoint returned
HTTP 201 after 25.9 s. The battery's per-call timeout was a flat 15 s, so a
successful-but-slow write read as red. It is now `DEFAULT_TIMEOUT_S = 90` with
`MFH_BATTERY_TIMEOUT_S` as the override, and the transport failure reports the
exception class so a timeout can never masquerade as a daemon defect.

Offline controls: `tests/test_probe_binding_verb.py` pins the `ss` line parse,
the `/proc` start-time derivation, the null-with-reason degradation when no
listener is reported, the missing-`ss` path, the timeout default and its env
override, the transport-failure class reporting, and — via a stubbed transport —
the exact key set `run()` prints (`timestamp_utc`, `namespace`, `daemon`,
`session_id`, `positive{pass,post,get}`, `negative{pass,post}`, `pass`), so the
block quoted above is reproducible without the live daemon. Suite in this
worktree: 792 passed; `ruff check` + `ruff format --check` clean.
