# MFP-055 — the record-size refusal is proven, not reported

Row: **MFP-055** (source: `docs/evidence/MFP-048/independent-audit.md` finding 2).
Date: 2026-12-06. Worktree `wt/MFP-055`.

**Verdict: both layers enforce.** The live DuckBrain daemon refuses an over-cap
record with HTTP `400` / `SIZE_OVER_CAP`, and the plugin refuses the same write
before any wire I/O with the same code. Nothing was inferred from a successful
`fabric_budget` call — the evidence below is an attempted write and the answers
it got.

---

## 1. What the audit found (the defect)

`scripts/pilot_rollout.py` set the AC6 check from tool SUCCESS:

```python
"ac6_budget": bool(out["budget"].get("visible")),   # before
```

`budget["visible"]` was `bool(budget.get("ok")) and bool(per_kind or classes)` —
true whenever `fabric_budget` answered with a dict. No over-cap write was ever
attempted, so "budget enforced" was a claim about a code path nothing had
exercised. The same payload reported `usage_source: "none"`, `used_bytes: 0`
and a full-remaining cap, i.e. an unmeasured namespace rendered as an empty one.

## 2. The cap constant (both sides)

| side | anchor | value |
|---|---|---|
| plugin | `memory_fabric/record_contract.py:63` `RECORD_MAX_CANONICAL_BYTES = 64 * 1024` | 65 536 |
| store validation | `duckbrain/src/fabric/record-validation.ts:74` (same constant) | 65 536 |
| store write | `duckbrain/src/fabric/scoped-record-store.ts:81` `ScopedRecordError(400, 'SIZE_OVER_CAP', …)` | — |

Canonical bytes, not characters: the plugin measures the canonical JSON body
(`record_contract.canonical_byte_length`), the store measures its own
`Buffer.byteLength(serialized)`, so the two agree on the same number.

## 3. The attempted write and what answered

Attempted payload: `content = "x" * (cap + 4096)` = **69 632 characters**,
`kind: "lesson"`, namespace `memory-fabric-foreman`, against the
**already-running** daemon on `http://127.0.0.1:3000` (never restarted, stopped
or reconfigured for this row; `/health` was `healthy` throughout and its uptime
kept climbing — 30 417 s at the first probe, 31 003 s after the final battery
run, i.e. the same process).

Two layers, one attempt each, from the shipped helpers in the battery
(`prove_cap_refusal`, run per lane):

| lane namespace | plugin layer | server layer | canonical bytes the store reported |
|---|---|---|---|
| memory-fabric-foreman | `refused` / `SIZE_OVER_CAP`, `persisted: false`, **0 client calls** | HTTP **400** `SIZE_OVER_CAP` | 69 863 |
| code-factory-pm | same | HTTP **400** `SIZE_OVER_CAP` | 69 857 |
| chd-foreman | same | HTTP **400** `SIZE_OVER_CAP` | 69 853 |
| eduos-dexdat-com-co-foreman | same | HTTP **400** `SIZE_OVER_CAP` | 69 869 |
| auger-foreman | same | HTTP **400** `SIZE_OVER_CAP` | 69 855 |

Record ids (verbatim from the run artifact, `pilot-report.json`,
`generated_at: 2026-12-06T15:17:46+00:00`):

- memory-fabric server arm: `mfp055-overcap-wire-20261206t151737z-a7145a1c`
  (request body 69 816 bytes; store said
  `record is 69863 canonical bytes (cap 65536)`)
- memory-fabric plugin arm: `rec_22d44282571e681deed96b1e` — the id the
  refused create WOULD have targeted, derived by
  `record_contract.derive_record_id(ns, key, content)` rather than invented
  (the plugin arm never reaches the wire, so no store echoes the id back).

The per-lane canonical size differs by a few bytes because the payload embeds
a different namespace string; every one of them is over the cap by construction
and every one was refused.

### No residue

A refusal is only credible if nothing landed. `GET` on the attempted id, with a
positive control from the same run:

```
GET /api/fabric/v1/scoped-records/mfp055-overcap-wire-20261206t151737z-a7145a1c?namespace=memory-fabric-foreman
  -> HTTP 404  code=RECORD_NOT_FOUND                      (nothing written)

GET /api/fabric/v1/scoped-records/mfp047-crud-memory-fabric-20261206t151736z?namespace=memory-fabric-foreman
  -> HTTP 410  code=RECORD_DELETED revision=3 tombstone=True   (control: the read path works,
                                                                and this run's CRUD writes are real)
```

The control matters: without it a `404` on the over-cap id would be
indistinguishable from a broken read path.

## 4. `usage_source` — why it says "none", and what would change that

`grep`ped DuckBrain's non-test HTTP surface (`src/http/routes/*`, `src/http/*`,
`src/namespaces/census.ts`) for `used_bytes` / `usedBytes` / `total_bytes` /
`size_bytes` / `content_bytes`: **the fabric API serves no per-namespace byte
usage.** `mounts`, `records`, `receipts`, `binding` and `scoped-records` carry
records and a receipt ledger; `census` reports namespace names, not sizes;
`GET /api/memories` returns records. There is no counter for the plugin to
read, so a measured report cannot be wired from this side — and inventing a
zero would be exactly the defect this row exists for.

What `fabric_budget` reports now (`memory_fabric/retention.py:862`,
`USAGE_SOURCE_NONE_DETAIL` at `:822`):

```json
"usage_source": "none",
"usage_source_detail": "no usage counter is available: storage belongs to
  DuckBrain (two-system law) and its fabric API exposes no per-namespace byte
  usage, so used_bytes and remaining_bytes are null — unmeasured, not zero.
  A real source needs a server-side usage field (owner work in DuckBrain).",
"measured": false,
"per_record":  {"cap_bytes": 65536, "used_bytes": null, "remaining_bytes": null},
"per_kind":    {"<kind>": {"cap_bytes": …, "used_bytes": null, "remaining_bytes": null}},
"per_project": {"soft_bytes": 1048576, "hard_bytes": 4194304,
                "used_bytes": null, "remaining_soft_bytes": null, "remaining_hard_bytes": null}
```

Rules the report now keeps: a caller-supplied `0` stays `0` (a measured empty);
an omitted key stays `None`; a usage object whose keys are all `None` is NOT
`caller-supplied` (`_usage_measured`, `retention.py:847` area). Caps are always
reported in full; only the usage side is allowed to be absent.

**Owner work this row cannot do** (stated, not fabricated): a store-side
per-namespace byte usage surface — e.g. a usage field on the fabric receipts or
namespaces route returning `{namespace, used_bytes, soft_bytes, hard_bytes}`.
With that, `usage_source` becomes `"server"` and `measured: true` without any
plugin-side storage. Until then `"none"` plus the detail string is the honest
answer, and `docs/retention.md` documents it that way.

## 5. The battery now reports observations

`scripts/pilot_rollout.py`:

- removed the success-derived flag; the check is now
  ```python
  "ac6_budget": isinstance(cap_bytes, int)
                and refusal["attempted"]
                and refusal["server"]["refused"]
                and refusal["plugin"]["refused"]
  ```
- the budget block carries `cap_bytes`, `usage_source`, `usage_source_detail`,
  `usage_measured`, a `refusal` object `{attempted, layer, status, code,
  record_id, plugin{…}, server{…}}` and a `proof` string. `layer` is the
  outermost thing that actually stopped the write (`server`, else
  `plugin-pre-wire`, else `none` — `none` is reported as `none`, not as a pass).
- the report distinguishes `ac6_budget` (the boolean) from
  `ac6_budget_observed` (the full per-lane block), so a reader can check the
  claim instead of trusting the flag.

Run artifact: `docs/evidence/MFP-055/pilot-report.json`,
`generated_at: 2026-12-06T15:17:46+00:00`, `pass: true`, 5/5 lanes, every lane
`ac6_budget: true` under the new criterion. Example `proof` string
(memory-fabric lane):

```
over-cap write (69632 chars > cap 65536) refused at layer=server: server HTTP 400
SIZE_OVER_CAP (record mfp055-overcap-wire-20261206t151737z-a7145a1c);
plugin pre-wire refused SIZE_OVER_CAP with 0 client call(s)
```

## 6. Also fixed: a server refusal is no longer "unavailable"

`memory_fabric/controller.py` mapped every wire exception other than the
`RECORD_NOT_FOUND`/`RECORD_DELETED` codes to `status: "unavailable"`, which
would have blurred a `400 SIZE_OVER_CAP` into a transport failure. A
`FabricRefused` (`400/403/409/422`, never retried — `client.py`) now surfaces
as `status: "refused"` with the envelope `code` and the `http_status`
(`controller.py:2889`). `404 ROUTE_NOT_FOUND` still degrades to `unavailable`,
so the documented "a deployment gap is never 'no record'" rule is intact.

## 7. Tests and gates

| gate | result |
|---|---|
| `.venv/bin/python -m pytest -q` | **852 passed** (61 s) |
| `python -m ruff check .` | clean |
| `python -m ruff format --check .` | 109 files clean |

New/updated coverage:

- `tests/test_retention.py` — unmeasured usage reports `measured: false` and
  nulls; partial usage echoes only the supplied axis; a supplied `0` stays `0`;
  an all-`None` usage is not called measured.
- `tests/test_durable_crud.py::test_server_side_size_refusal_is_reported_as_a_refusal`
  — a store `400 SIZE_OVER_CAP` comes back `status: "refused"` with `code` and
  `http_status`, single un-retried attempt.
- `tests/test_pilot_cap_proof.py` (5 tests) — the shipped battery helpers:
  plugin refuses pre-wire with zero client calls; server arm records the raw
  status/code; a server that ACCEPTS is reported as `NOT enforced server-side`;
  neither layer refusing reports `layer: "none"`; the call counter counts and
  restores.

RED proofs (each new test was run against the pre-fix file, then restored
byte-identical):

- `memory_fabric/retention.py` from `HEAD` → the two new `budget_report`
  assertions fail with `KeyError: 'measured'`.
- `scripts/pilot_rollout.py` from `HEAD` → all 5 pilot tests fail with
  `AttributeError` (the helpers did not exist).

## 8. Boundaries of this evidence

- The live attempts are recorded in the battery artifact and quoted above; the
  suite's wire test uses a scripted exchange (no socket) because the daemon's
  availability is environment-dependent — the test pins the MAPPING, the
  battery artifact pins the live behaviour.
- The exact canonical byte count varies with the payload (namespace length,
  source string); the invariant that matters is `canonical_bytes > 65536` and
  `code == SIZE_OVER_CAP`.
- `usage_source` cannot honestly be anything but `"none"` today (§4). No
  server-side counter was added; that is owner work, named rather than faked.
- No daemon restart, no token mint/revoke, no writes outside
  `memory-fabric-foreman` (and the four other pilot namespaces the battery
  already uses). Nothing was cleaned up: the battery's own tombstoned records
  remain with their receipts.

## Reproduction

```bash
# unit level (no sockets)
.venv/bin/python -m pytest tests/test_pilot_cap_proof.py -q

# live level, one battery run, evidence written outside MFP-047's artifact
.venv/bin/python scripts/pilot_rollout.py --out docs/evidence/MFP-055/pilot-report.json
```

The over-cap id from that run can be re-read (404 expected) and the battery's
tombstoned record used as the positive control (§3) — the check script is
outside the repo (scratch) because it reads a token file at runtime.
