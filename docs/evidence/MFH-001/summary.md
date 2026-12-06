# MFH-001 — live :3000 wire-conformance battery evidence

**Row:** MFH-001 (Memory Fabric hardening loop) · **Branch:** `wt/MFH-001`
**Runs:** 2026-12-06, two consecutive clean battery runs against the DEPLOYED daemon
(run 1 `23:30:39Z`, run 2 `23:30:40Z`, same deployed build, ~0.4 s apart).
**Driver:** `scripts/live_wire_conformance_battery.py` — happy paths through the real
`memory_fabric.client.FabricHttpClient` (layer `client`); refusal arms through raw
stdlib urllib (layer `raw`) because the row grades the SERVER contract and the client
refuses some drift shapes client-side.

## Verdict

**19 legs × 2 runs. Run 1: 18 PASS + 1 KNOWN-GAP, 0 FAIL (`passed: true`, exit 0).
Run 2: 18 PASS + 1 KNOWN-GAP, 0 FAIL (`passed: true`, exit 0).** Two consecutive
clean runs against the same deployed build; no baseline entries excuse any closed row
(the one KNOWN-GAP names its owner row, MFH-012).

## Daemon identity (recorded by the battery itself, both runs identical)

- `node bin/duckbrain.js http --port 3000`, pid **3184570**
- started **2026-12-06T06:41:03.750000+00:00** (01:41:03 local), base `http://127.0.0.1:3000`
- auth `x-api-key`, fabric verbs under `/api/fabric/v1`, `X-Fabric-Version: 1`

## Battery hash pin

- battery script sha256 (embedded in both run JSONs as `battery_sha256`, and the
  sha of the committed file):
  `c29712aed8558300649c9312317c9c405424b0207f9f6a4262c5ebdaa870cd14`
- git HEAD at all executions: `5e72f69` (branch `wt/MFH-001`; the battery script was
  uncommitted working-tree content at run time, committed unchanged — sha above is
  the byte identity of the committed file)
- run 1 evidence sha256: `ef7591d2868e39435fe5a5a338f857d92c7049d323ea1fe0fbc8fb9dcd9f6937`
- run 2 evidence sha256: `92b62d1ffc32e9f1dfc44620ae652716dc2372bd7952f21bfefc58aaf22ade87`
- **Discarded executions, disclosed:** the battery ran twice more before the pinned
  runs. Execution A (23:17:53Z / 23:18:36Z, script sha
  `1c30cab7c0c78964142bb5d650b21c9a0d6cef06f465786031ef2da1d7a3c870`) was also
  18 PASS + 1 KNOWN-GAP but was discarded because the pre-commit guard refused its
  commit (tier1 `tests` + `static_analysis`): the script used a `# noqa: E402`
  line-level suppression (banned by `tests/test_lint_baseline.py`) and a
  `_exchange` monkeypatch mypy flagged. Execution B (after the subclass rewrite,
  before the id-suffix fix) FAILED on identity collisions with execution A's rows
  (`422 IDENTITY_ALREADY_BOUND`, `409` idempotency-key conflict) — proof that
  re-running with fixed per-run ids collides on live state; the fix gave every
  session/row/idempotency key a per-invocation suffix. Rows from executions A and B
  remain in the namespace (see residue).

## Run 1 — `mfh001-run1.json`

| leg | layer | expected | got | verdict |
|---|---|---|---|---|
| binding_write_full_identity | raw | 201 | 201 (none) | PASS |
| binding_readback_echoes_identity | raw | 200 | 200 (none) | PASS |
| mounts_apply_with_project_ns | client | 200 | 200 (none) | PASS |
| records_write_scoped_client | client | 201 | 201 (none) | PASS |
| records_scoped_readback | client | 200 | 200 (none) | PASS |
| records_write_legacy_verb | raw | 201 | 201 (none) | PASS |
| receipt_append_recorded | client | 201 | 201 (none) | PASS |
| mounts_token_cost_chars_refused_422_schema | raw | 422 SCHEMA | 422 SCHEMA | PASS |
| receipt_missing_evicted_refused_400_validation_error | raw | 400 VALIDATION_ERROR | 400 VALIDATION_ERROR | PASS |
| cross_read_undeclared_refused | raw | 403 FORBIDDEN | 403 FORBIDDEN | PASS |
| cross_read_declared_own_allowed | raw | 200 | 200 (none) | PASS |
| binding_project_less_refused | raw | 403 FORBIDDEN | 403 FORBIDDEN | PASS |
| fabric_version_missing_refused_400 | raw | 400 FABRIC_VERSION_MISSING | 400 FABRIC_VERSION_MISSING | PASS |
| fabric_version_2_refused_400 | raw | 400 FABRIC_VERSION_UNSUPPORTED | 400 FABRIC_VERSION_UNSUPPORTED | PASS |
| receipt_identical_replay_answered_duplicate | raw | 200 | 200 (none) | PASS |
| receipt_conflict_same_key_different_body_409 | raw | 409 FABRIC_RECEIPT_CONFLICT | 409 FABRIC_RECEIPT_CONFLICT | PASS |
| records_kind_lesson_refusal | raw | 400 KIND_NOT_IN_ENUM | 201 (none) | KNOWN-GAP |
| cleanup_scoped_record_tombstoned | client | 200 | 200 (none) | PASS |
| cleanup_read_after_delete_410 | raw | 410 RECORD_DELETED | 410 RECORD_DELETED | PASS |

## Run 2 — `mfh001-run2.json`

Identical table, all legs same expected/got/verdict as run 1 (18 PASS +
1 KNOWN-GAP, `passed: true`). Full per-leg request/response bodies, checks and
residue blocks are in the JSON files.

## Leg detail notes (both runs)

- `receipt_append_recorded`: body `status:"recorded"`, `receipt_key` equals
  `sha256("<session_id>|<turn>")` (deterministic derivation verified), and
  `observation_hash` matched `^[0-9a-f]{64}$` in both runs.
- `receipt_identical_replay_answered_duplicate`: replay of the identical body under
  the identical `Idempotency-Key` answered `200 {"status":"duplicate"}` with the same
  `receipt_key` — idempotency holds on the live wire.
- `receipt_conflict_same_key_different_body_409`: same receipt key (same
  session/turn), different `pack_hash`, different idempotency key →
  `409 {"code":"FABRIC_RECEIPT_CONFLICT","error":"receipt_key re-appended with
  different canonical content"}`.
- `cross_read_undeclared_refused`: the scoped token reading namespace
  `fabric-pilot` got `403 {"code":"FORBIDDEN","reason":"namespace_scope"}`;
  `cross_read_declared_own_allowed` read its own namespace `200` with a real
  `items` list — the isolation law holds in both directions on the live wire.
- `binding_project_less_refused`: a binding POST without `project_ns` resolves
  namespace `''` and is refused `403 FORBIDDEN / namespace_scope` (the daemon never
  falls back to a canonical namespace).
- `binding_write_full_identity` required the complete session identity: a
  `grade:"declared"` binding without `thread_id` is refused
  `422 {"code":"SCHEMA","error":"grade 'declared' requires a complete session
  identity (chat_id and thread_id); ..."}` (measured during pre-battery probing);
  the battery sends chat_id + thread_id + session_id + project + grade and asserts
  the readback echo.

## KNOWN-GAP: `records_kind_lesson_refusal` (owner: MFH-012, duckbrain lane)

Row expectation: `400 KIND_NOT_IN_ENUM` for a records write with `kind=lesson`.
Observed on the DEPLOYED daemon, both runs: **`201` accepted (no named code)** —
the record-kind enum was already widened to the nine-kind set
(person, event, concept, message, config, raw_note, lesson, completed, prd;
DF-2026-40/42), superseding the row's expected refusal. Per the brief this leg is
marked KNOWN-GAP citing MFH-012 and the enum was NOT touched (it is server-side);
the `record_contract.py` mirror already matches the served enum. The mismatch
(expected 400 KIND_NOT_IN_ENUM vs got 201) is quoted here and in the run JSONs —
not silenced.

## Residue disclosure (never silence)

Removed by the battery (scoped surface has a real delete verb):

- `mf001-mfh001-run1-scoped` / `mf001-mfh001-run2-scoped`: created 201 rev1, read
  back 200, DELETE → 200 tombstone rev2, read-after-delete `410 RECORD_DELETED`
  (legs prove it).

Left in namespace `mf-mf001-20261206` (no delete verb exists on those surfaces —
`DELETE /api/fabric/v1/records/:id` measured `404 ROUTE_NOT_FOUND`; the
scoped-records DELETE does not see `/records` ids; bindings, mounts and the
receipt ledger have no delete verb):

- run 1: `fabric_binding` + `fabric_mounts` rows under session
  `mf001-mfh001-run1-5f6f1d51-s1`; legacy `/records` rows
  `mf001-mfh001-run1-5f6f1d51-recnote`, `mf001-mfh001-run1-5f6f1d51-lesson`;
  receipt ledger key
  `4460c56ca7d842bfa01094f4089e01806c11c98e7d7e81fd9536d76b50c97621`.
- run 2: same shape under session `mf001-mfh001-run2-b5cb023c-s1`, legacy rows
  `mf001-mfh001-run2-b5cb023c-recnote`, `mf001-mfh001-run2-b5cb023c-lesson`,
  receipt key
  `28135e810638b95eeaa0b864c095b6b4923261fc3b5028603e6f07bdf6336fcc`
  (each run JSON's `residue` block is the authoritative list).
- execution A (disclosed above): binding/mount sessions
  `mf001-mfh001-run1-s1`, `mf001-mfh001-run2-s1`; legacy rows
  `mf001-mfh001-run{1,2}-recnote`, `mf001-mfh001-run{1,2}-lesson`; receipt keys
  `42ce3e707116681734fa254024f4a75cfb07c07fc8c8764d2efbbc204af636fb`,
  `17106db5a926443b91f02b53fb8204d22fd942a46d0be787d97cb737972f16ee`.
- execution B (disclosed above): binding/mount session
  `mf001-mfh001-run1-0925038e-s1` plus the same-shaped run 2 session of that
  execution; its suffixed legacy rows and receipt keys were refused mid-run
  (409 idempotency conflict) or overwritten in place — the two live rows it did
  create are covered by the session ids above.
- pre-battery exploratory probes by this same tick (same scratch namespace):
  legacy records `mf001-mfh001-explore-recnote`, `mf001-mfh001-explore-lesson`,
  `mf001-mfh001-explore-lesson2`; scoped record `mf001-explore-scoped-1`
  (created then tombstoned via DELETE during probing); binding/mount sessions
  `mfh001-explore-s1`, `mfh001-explore-s2`; receipts keyed
  `9be44154e3a00553707f89f855ee8d323dd8759a90c8aeba4e35bffb5267352f` and the
  lesson2 receipt. Two project-less binding attempts (`mfh001-x-s3/s4`) were
  refused 422/403 and left no rows.

## Credential handling

The scoped writer token was read from `--token-file` only. It is never printed,
copied, committed or deleted; the run JSONs additionally redact the daemon's
echoed principal name (`token-<digits>` → `[REDACTED-PRINCIPAL]`, 12 occurrences
per run file, verified `0` raw leaks by scan) and no request headers are stored.

## Evidence file list

- `docs/evidence/MFH-001/mfh001-run1.json` — run 1 battery result (19 legs)
- `docs/evidence/MFH-001/mfh001-run2.json` — run 2 battery result (19 legs)
- `docs/evidence/MFH-001/summary.md` — this document
- driver: `scripts/live_wire_conformance_battery.py`
