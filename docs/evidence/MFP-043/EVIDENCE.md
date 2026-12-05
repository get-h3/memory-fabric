# MFP-043 — durable agent CRUD: in-repo evidence (2026-12-05)

Worktree: `/home/kara/worktrees/memory-fabric-plugin-MFP-043-ripg-20261205`
(base `a42eb12`; origin had advanced by one CHANGELOG-only commit `29daab0` —
no code difference, so no gap claims depend on it).

Two-system law holds: nothing here stores records. DuckBrain owns them; the
plugin only speaks `/api/fabric/v1/scoped-records` and enforces local pre-checks
before the wire.

## What landed

| surface | file | behaviour |
|---|---|---|
| contract | `memory_fabric/record_contract.py` | canonical JSON identical to the store's, closed `kind` enum, 65 536-byte canonical cap, record-id/idempotency derivations, `sources` and `expected_revision` validation |
| wire | `memory_fabric/client.py` → `scoped_record` | POST/GET/PATCH/DELETE over the scoped route; `404 RECORD_NOT_FOUND` → absent, `410 RECORD_DELETED` → absent+tombstone, `404 ROUTE_NOT_FOUND` → `WireUnavailable` (never "no record") |
| stub | `memory_fabric/client_stub.py` | `scoped_record` raises typed `WireUnavailable` (a deploy with no credential degrades, never crashes) |
| verbs | `memory_fabric/controller.py` → `_tool_crud` | `fabric_remember`, `fabric_update`, `fabric_forget`, `fabric_recall`; `fabric_write` is a deprecated durable alias; `_tool_write` (validate-only) deleted |
| schemas | `memory_fabric/tools.py`, `plugin.yaml` | the four durable verbs advertised; `provides_tools` in lockstep (parity test) |
| tests | `tests/test_durable_crud.py` | 33 tests: contract, receipts, conflicts, tombstone vs absent, pre-wire scope/cap refusals, wire shapes |

## Commands actually run

```
$ .venv/bin/python -m pytest -q
625 passed in 45.48s

$ .venv/bin/python -m pytest -q tests/test_durable_crud.py
33 passed in 0.68s

$ .venv/bin/python -m ruff check .
All checks passed!

$ .venv/bin/python -m ruff format --check .
71 files already formatted

# paired DuckBrain contract suite (read-only run in the duckbrain checkout,
# HEAD e0f3de26; no file modified there)
$ cd /home/kara/duckbrain && pnpm exec vitest run \
    src/http/routes/fabric-record-contract.test.ts \
    src/http/routes/fabric-records.test.ts
 Test Files  2 passed (2)
      Tests  36 passed (36)
```

## Live probe — the route is NOT deployed on the running daemon

```
$ ps -o lstart= -p <:3000 pid>            # daemon started Tue Dec  1 02:02:30 2026
$ git -C /home/kara/duckbrain log -1 --format='%h %ci %s' b234aefd
b234aefd 2026-12-05 01:36:04 -0500 feat(fabric): add scoped revisioned record routes

# recall probe (no mutation) with the fabric key:
$ curl -s -H 'X-Fabric-Version: 1' -H "x-api-key: $DUCKBRAIN_FABRIC_API_KEY" \
    'http://127.0.0.1:3000/api/fabric/v1/scoped-records/rec_probe_absent?namespace=mfp043_probe'
{"error":"Route GET /api/fabric/v1/scoped-records/rec_probe_absent not found","code":"ROUTE_NOT_FOUND"} [404]

# legacy route exists but the namespace grant does not:
$ curl -s -o /dev/null -w '%{http_code}' -H "x-api-key: $DUCKBRAIN_FABRIC_API_KEY" \
    'http://127.0.0.1:3000/api/memories?namespace=mfp043_probe&limit=1'
403
```

Conclusion: the plugin half is landed and exercised in-repo; **AC5 (live round
trip) is blocked** by (a) the daemon process predating the route commit and
(b) missing namespace/`fabric_records` table grants for a disposable namespace.
No service was restarted, and no live record was created or deleted.

## Acceptance criteria

| AC | state | evidence |
|---|---|---|
| AC1 contract + storage ownership | DONE (in-repo) | `record_contract.py`; `DRIVER.md` "Durable record contract"; `test_record_contract_*` |
| AC2 remember + receipt | DONE (in-repo) | `test_remember_persists_and_returns_the_record_contract` |
| AC3 update/forget semantics | DONE (in-repo) | `test_update_*`, `test_stale_revision_*`, `test_forget_*` |
| AC4 no validation-only ok | DONE (in-repo) | `_tool_write` deleted; `test_no_validate_call_on_any_write_tool_path`, `test_deprecated_write_*` |
| AC5 live round trip | **BLOCKED** | probe above; owner-gated daemon restart + grants |
| AC6 idempotency | DONE (in-repo) | `test_remember_is_idempotent*`, `test_changed_content_under_the_same_key_*` |
| AC7 undeclared refused pre-wire | DONE (in-repo) | `test_undeclared_cross_project_write_is_refused_before_wire_io` |
| AC8 oversize refused pre-wire | DONE (in-repo) | `test_oversize_record_is_refused_before_wire_io`, cap boundary test |
| AC9 suite + docs | DONE except live rows | 625 plugin tests, 36 paired contract tests, capability rows updated with evidence |
