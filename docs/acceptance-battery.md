# Memory Fabric — MVP acceptance battery (MFP-007)

Source of truth: `~/duckbrain/docs/design/memory-fabric-protocol-mvp.md`, sec 3
("POC/MVP — defined cut"), in-scope item 5 ("Acceptance battery").
Config model referenced by the items: sec 2. Wire verbs referenced by the items: sec 1.1.

Battery: `tests/test_acceptance_battery.py` — one hermetic test per item,
plus the shared loopback stand-in `tests/acceptance_stub.py`.

## Count discrepancy (named, not silently resolved)

The board row **MFP-007 says "7 items"**; the protocol doc's item 5 defines **eight**
(`a`–`h`). This battery covers **all eight**. The row's "7 items" is a transcription
error in the ticket, not a scoping decision — no item was dropped to match the row.

## How the battery is built

- **Real path only.** Each test constructs `MemoryFabricProvider` with the real
  `FabricHttpClient` (`/api/fabric/v1` client) and the real `DuckBrainReadClient`
  read seam. No monkeypatching of provider internals, no fabricated Entry/receipt
  objects: the receipt and pack under assertion are the ones the provider produced.
- **Assertions live on the wire and on returned fields.** `AcceptanceFabric` records
  every request (`method`, `path`, `query`, lower-cased `headers`, decoded JSON
  `body`); tests assert on those records and on the provider's returned
  entry / receipt / pack, so removing a behavior breaks the battery for the right
  reason instead of leaving a green test that no longer tests anything.
- **Hermetic.** Loopback `127.0.0.1:0` only. No live DuckBrain, no external network.
  The one credential is a dummy (`DUCKBRAIN_FABRIC_API_KEY` monkeypatched to
  `dummy-fabric-key-not-a-credential`); nothing in the battery can reach a real
  backend, and the "backend down" arm deliberately points at a closed loopback port.
- **Both former strict-xfail items are now real tests.** The original MFP-007 cut
  changed no `memory_fabric/**` code; item (f) was then genuinely unsatisfiable and
  marked `xfail(strict=True)`. Item (c)'s xfail was resolved by MFP-012 and item
  (f)'s by MFP-013 (see below); `strict=True` was the signal both times — the suite
  went RED the moment the behavior appeared, which converted each item into a real
  test with its assertions intact. Today: 8 PASS, 0 XFAIL.

From the repo root of a fresh clone (with dev extras installed, e.g.
`uv pip install -e '.[dev]'`):

```
python3 -m pytest tests/test_acceptance_battery.py -q     # 8 passed, 0 xfailed
python3 -m pytest tests -q                                # whole suite
```

## Item → test → what it proves → verdict

| Item | Test | What it proves (assertion surface) | Verdict |
|---|---|---|---|
| (a) | `test_battery_a_tagged_spawn_self_mounts_and_receipt_reproduces_pack` | A tagged spawn self-mounts ≥1 slice **taken from config** (each applied row's `layer_id` + `source_rule` exist in the loaded profile; the `{project}` placeholder resolved to `duckbrain://ns/proj-acme/kinds/*`); exactly one T0 transaction reaches `POST /api/fabric/v1/mounts` with per-slice `delta_chars`; the T0 receipt's `pack_hash` equals `sha256` of the exact string `prefetch()` returns for that turn (and is asserted non-empty so both sides cannot be `sha256("")`). | **PASS** |
| (b) | `test_battery_b_untagged_session_unscoped_mounts_refused_writes_quarantined` | Arm 1: an untagged session grades `unscoped` (`grade="unknown"`, reason cites fail-closed), performs **zero** provider I/O (`stub.requests == []`), delivers an empty pack/base, and answers the write verbs (`fabric_write` alias / `fabric_remember`) with `status="quarantined"` and `persisted=false` (still zero I/O). Arm 2: a substrate `409 SESSION_IDENTITY_UNRESOLVED` surfaces as `FabricRefused` (typed: `code`, `status`) at the client **and** as a deterministic provider degradation (no raise out of `initialize()`, no silent mount, no receipt, exactly one mount POST — refusals are never retried). | **PASS** |
| (c) | `test_battery_c_two_threads_never_share_a_binding_key` | Two providers for the *same* `chat_id` ("chat-1") with different `thread_id` must mint disjoint mount/binding keys (substrate PK uniqueness cannot separate them, so the plugin must), and must mint/read one binding row per thread. | **PASS — resolved by MFP-012** |
| (d) | `test_battery_d_cold_k_unmount_frees_budget_as_signed_delta` | After K cold turns (K=2) the unpinned mounts unmount in one T5 transaction: `unmounts` are exactly the `mount_key()`s of the cold rows, `unmount_deltas` are **signed** (`-1200` each, sum `-2400`) — never absolutes; the pinned `while_task_resolves` mount survives (`status="applied"`, key absent from `unmounts`); the T5 receipt reports `evicted_chars=2400` with both uris; the cold counter resets. Second arm: with a layer `floor` the cold set would breach, the refusal is **local** (`stub.requests == []`), rows stay applied, and the detail names `BUDGET_FLOOR` / `floor 1200`. | **PASS** |
| (e) | `test_battery_e_ceiling_change_takes_effect_next_session` | Two sessions identical except the profile file (`ceiling: 1200` → `800`): served chars per slice go `1200→800`, the per-turn budget delta on the wire goes `1200→800`, and the delivered pack shrinks accordingly (tail slice: `ENDMARK` present, `HEADMARK` clipped). No code differs between the runs. | **PASS** |
| (f) | `test_battery_f_jev_ambiguity_call_receipted_llm_failure_deterministic` | An ambiguous identity (two `chat_id` values) produces ONE receipt (trigger `T0`) carrying `engine_calls[{engine:"jev", verb:"grade_ambiguity", lane:"local", cost_tokens:0, cost_usd:0.0, verdict_ref}]` where `verdict_ref` is the sha256 of the real decision payload (`jev-verdict-v1:<digest24>`) — a local deterministic decision honestly receipted, never an invented remote verdict. The grade stays fail-closed unscoped (no mounts, caller session id not minted), and `prefetch()` stays wire-free and deterministic-only (requests limited to mounts/receipts/binding/memories). | **PASS — resolved by MFP-013** |
| (g) | `test_battery_g_version_header_refusal_is_clean_400_and_degrades` | The plugin stamps `X-Fabric-Version: 1` on **every** fabric request; a missing header is the doc's flat `400` envelope (`{"error": str, "code": "FABRIC_VERSION_MISSING"}`); a wrong major (`required_version="2"`) is `400 FABRIC_VERSION_UNSUPPORTED` surfaced as `FabricRefused` and as a provider degradation (`"400"` + code in `degraded_reason`), never a raise out of `initialize()`, never retried, and no receipt for an unapplied mount. | **PASS** |
| (h) | `test_battery_h_backend_down_no_activation_flap_deterministic_only` | Arm 1 (nothing listening): `is_available()` stays `True` before/after `initialize()` (availability is a local check — no activation flap), every mount row is `unapplied`, each failed wire verb (the MFP-012 binding read, then the mount transaction) attempts **3** calls — **3** mount POSTs and **4** backoff sleeps total — then degrades (`"network error"` in `degraded_reason`), the pack is empty (deterministic-only turn), the system base is byte-identical across a re-initialize, and `fabric_status` reports the outage. Arm 2 (mounts land, receipt leg 503): the gap is **recorded** (`stats()["receipt_gaps"] == 1`) not raised, bounded at 3 attempts, both `fabric_status` and `stats()` report it, and the turn still delivers what it legitimately mounted. | **PASS** |

Totals: **8 PASS, 0 XFAIL**.

## Defects filed by this battery

- **MFP-012 resolved item (c): thread-distinct binding identity.**
  A scoped session now derives an effective identity from the caller session id
  PLUS the graded `chat_id`/`thread_id` —
  `effective_session_id(session_id, grade.values)` hashes the canonical JSON
  triple `[session_id, chat_id, thread_id]` (`json.dumps(..., separators=(",", ":"))`,
  version-tagged `binding-v1`) and uses `<caller>:binding-v1:<digest24>` on the
  wire. That identity is what `mount_key()` folds, what the T0/T5 wire
  `session_id` and idempotency keys carry, and what `initialize()` reads via
  the binding GET (404/None is the normal unbound state; a wire failure is
  non-fatal and T0 still mounts). Raw identities without both graded
  chat/thread values are unchanged, unscoped sessions still perform zero
  provider I/O, and no binding write exists. The old strict-xfail marker on
  item (c) was removed; its collision and binding-count assertions are intact.

- **MFP-013 resolved item (f): the typed-decisions (Jev) ambiguity call is receipted.**
  A stdlib-only seam now consumes `engines.typed_decisions`
  (`memory_fabric/typed_decisions.py`); when it is configured on (the shipped
  template's `jev`), an initialize() whose tags WERE supplied but grade ambiguous
  invokes the engine at one decision boundary and appends ONE receipt
  (trigger `T0`, idempotency key `<session>:ambiguity`) whose
  `engine_calls[0]` is `{"engine": "jev", "verb": "grade_ambiguity",
  "cost_tokens": 0, "cost_usd": 0.0, "verdict_ref": "jev-verdict-v1:<sha256-24>",
  "lane": "local"}`. What is real vs local: the shipped engine is the
  DETERMINISTIC in-process grading (`LocalJevEngine`) — the verdict_ref is
  honestly derived (sha256 of the canonical decision payload) and costs are
  honestly zero; there is NO remote LLM call on this path and no model field.
  The seam is injectable (`MemoryFabricProvider(typed_engine=...)`): any engine
  failure (unavailable, rate-limited, timeout surfaced as an exception) or
  malformed decision (empty verdict_ref) is caught at the boundary
  (`safe_decide`), receipted as FAILURE evidence (`error` + `fallback:
  "deterministic-local"` + EMPTY verdict_ref — never an invented verdict), the
  grade stays fail-closed unscoped, and nothing raises out of
  `initialize()`/`prefetch()`. Gating: absent/empty/`off`/`deterministic`
  config keeps today's pure-local grading (no engine call, no receipt), and a
  no-tags or malformed-tags session NEVER receipts (battery item (b)'s
  zero-I/O contract holds). Eligibility and eviction-tie decisions remain
  deterministic-local (Jev eviction ties are explicitly out of MVP scope —
  controller `_cold_proposal`); they can route through this seam later without
  changing its shape. `prefetch()` gained no engine I/O: the ambiguity receipt
  is the only wire verb on that path.
  Evidence: RED on the pre-fix tree — `python3 -m pytest --runxfail
  tests/test_acceptance_battery.py::test_battery_f_jev_ambiguity_call_receipted_llm_failure_deterministic -q`
  failed with `AssertionError: an ambiguity call must be receipted, not silently
  dropped; assert []`; the same test passes after the fix with the xfail removed.

## Honesty notes

- No xfail in this battery was ever created by weakening an assertion: item (f)'s
  failing assertion was the item's own requirement, and `strict=True` kept the suite
  honest if the behavior later appeared — which is exactly how items (c) and (f)
  were converted into real tests (MFP-012, MFP-013) with their assertions intact.
  There are zero xfails today.
- Item (h)'s "receipt gap recorded" is only observable with a receipt **due**, so arm 2
  runs a session whose mounts succeed while the receipt leg answers `503`. Without
  that arm the gap counter is trivially `0` and would prove nothing.
- Item (d)'s "pinned mounts never cold-unmount" is only meaningful if the pin actually
  holds: the mount is made while the session is graded (task_id tagged), and the test
  asserts the pin (`mount.pinned is True`) *and* the survival, so a pin that silently
  failed to hold would fail the battery.
- Since MFP-012, arm 1 of item (h) issues TWO wire verbs (`binding`, then
  `mounts`) before a dead backend; the test still asserts the bounded x3 retry
  arm per verb (3 mount POSTs, 4 backoff sleeps total) rather than the old
  single-verb total.
