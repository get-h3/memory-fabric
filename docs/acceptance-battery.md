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
- **No `memory_fabric/**` changes in this row.** Two items are genuinely not
  satisfiable by the current code and are marked `xfail(strict=True)` with the
  missing behavior named (see below). `strict=True` means the suite goes RED the
  moment either starts passing, which is the signal to convert it into a real test.

Run it:

```
cd /home/kara/worktrees/memory-fabric-plugin-MFP-007-r2
python3 -m pytest tests/test_acceptance_battery.py -q     # 6 passed, 2 xfailed
python3 -m pytest tests -q                                # whole suite
```

## Item → test → what it proves → verdict

| Item | Test | What it proves (assertion surface) | Verdict |
|---|---|---|---|
| (a) | `test_battery_a_tagged_spawn_self_mounts_and_receipt_reproduces_pack` | A tagged spawn self-mounts ≥1 slice **taken from config** (each applied row's `layer_id` + `source_rule` exist in the loaded profile; the `{project}` placeholder resolved to `duckbrain://ns/proj-acme/kinds/*`); exactly one T0 transaction reaches `POST /api/fabric/v1/mounts` with per-slice `delta_chars`; the T0 receipt's `pack_hash` equals `sha256` of the exact string `prefetch()` returns for that turn (and is asserted non-empty so both sides cannot be `sha256("")`). | **PASS** |
| (b) | `test_battery_b_untagged_session_unscoped_mounts_refused_writes_quarantined` | Arm 1: an untagged session grades `unscoped` (`grade="unknown"`, reason cites fail-closed), performs **zero** provider I/O (`stub.requests == []`), delivers an empty pack/base, and answers `fabric_write` with `status="quarantined"` (still zero I/O). Arm 2: a substrate `409 SESSION_IDENTITY_UNRESOLVED` surfaces as `FabricRefused` (typed: `code`, `status`) at the client **and** as a deterministic provider degradation (no raise out of `initialize()`, no silent mount, no receipt, exactly one mount POST — refusals are never retried). | **PASS** |
| (c) | `test_battery_c_two_threads_never_share_a_binding_key` | Two providers for the *same* `chat_id` ("chat-1") with different `thread_id` must mint disjoint mount/binding keys (substrate PK uniqueness cannot separate them, so the plugin must), and must mint/read one binding row per thread. | **XFAIL — defect** |
| (d) | `test_battery_d_cold_k_unmount_frees_budget_as_signed_delta` | After K cold turns (K=2) the unpinned mounts unmount in one T5 transaction: `unmounts` are exactly the `mount_key()`s of the cold rows, `unmount_deltas` are **signed** (`-1200` each, sum `-2400`) — never absolutes; the pinned `while_task_resolves` mount survives (`status="applied"`, key absent from `unmounts`); the T5 receipt reports `evicted_chars=2400` with both uris; the cold counter resets. Second arm: with a layer `floor` the cold set would breach, the refusal is **local** (`stub.requests == []`), rows stay applied, and the detail names `BUDGET_FLOOR` / `floor 1200`. | **PASS** |
| (e) | `test_battery_e_ceiling_change_takes_effect_next_session` | Two sessions identical except the profile file (`ceiling: 1200` → `800`): served chars per slice go `1200→800`, the per-turn budget delta on the wire goes `1200→800`, and the delivered pack shrinks accordingly (tail slice: `ENDMARK` present, `HEADMARK` clipped). No code differs between the runs. | **PASS** |
| (f) | `test_battery_f_jev_ambiguity_call_receipted_llm_failure_deterministic` | An ambiguous identity (two `chat_id` values) must produce a receipt carrying `engine_calls[{engine:"jev", verdict_ref}]`, and an LLM-lane failure must leave a deterministic-only turn with no inline engine I/O. | **XFAIL — defect** |
| (g) | `test_battery_g_version_header_refusal_is_clean_400_and_degrades` | The plugin stamps `X-Fabric-Version: 1` on **every** fabric request; a missing header is the doc's flat `400` envelope (`{"error": str, "code": "FABRIC_VERSION_MISSING"}`); a wrong major (`required_version="2"`) is `400 FABRIC_VERSION_UNSUPPORTED` surfaced as `FabricRefused` and as a provider degradation (`"400"` + code in `degraded_reason`), never a raise out of `initialize()`, never retried, and no receipt for an unapplied mount. | **PASS** |
| (h) | `test_battery_h_backend_down_no_activation_flap_deterministic_only` | Arm 1 (nothing listening): `is_available()` stays `True` before/after `initialize()` (availability is a local check — no activation flap), every mount row is `unapplied`, the client attempts exactly **3** calls with **2** backoff sleeps then degrades (`"network error"` in `degraded_reason`), the pack is empty (deterministic-only turn), the system base is byte-identical across a re-initialize, and `fabric_status` reports the outage. Arm 2 (mounts land, receipt leg 503): the gap is **recorded** (`stats()["receipt_gaps"] == 1`) not raised, bounded at 3 attempts, both `fabric_status` and `stats()` report it, and the turn still delivers what it legitimately mounted. | **PASS** |

Totals: **6 PASS, 2 XFAIL (defect)**.

## Defects filed by this battery (not fixed here — `memory_fabric/**` is out of scope)

- **MFP-007 / item (c) — no thread-distinct binding identity.**
  `memory_fabric/controller.py:90-99` derives the mount row key as
  `sha256(session_id|uri|slice)`; `chat_id`/`thread_id` never participate. Worse, the
  binding surface is never used: `memory_fabric/client.py:176` exposes
  `get_binding(session_id)`, but `controller.initialize()`
  (`memory_fabric/controller.py:396-464`) never calls it and no binding **write** path
  exists at all. Consequence: two threads of one chat share every mount key
  (observed: 2 identical keys across both threads), and the substrate's single-column
  PK cannot rescue it — the protocol doc sec 1.1 says this uniqueness is
  application-enforced, i.e. this repo's job.
  Evidence in the battery: `--runxfail` shows
  `AssertionError: two threads collided on ['4f99167b…', 'f5c5e9e5…']`.

- **MFP-007 / item (f) — the typed-decisions (Jev) call is never receipted.**
  `engines.typed_decisions: jev` is parsed as config but never consumed; there is no
  typed-decisions or LLM engine in this repo. `controller.initialize()`
  (`memory_fabric/controller.py:448-456`) returns early on an unscoped grade without
  emitting any receipt, and the receipt body builder
  (`memory_fabric/controller.py:636-664`) has no `engine_calls` field, so the doc's
  `engine_calls[{engine:"jev"|"llm", verb, cost_tokens, cost_usd, verdict_ref}]`
  contract cannot be satisfied.
  Evidence: `--runxfail` shows `AssertionError: an ambiguity call must be receipted,
  not silently dropped; assert []`.
  Note the *deterministic-only* half of item (f) does hold today (no inline engine I/O,
  empty pack, no raise) — that is asserted in the same test, after the receipt
  assertion, and item (a)/(b)/(h) independently cover the degrade-to-deterministic
  behavior.

## Honesty notes

- Neither xfail was created by weakening an assertion: in both cases the failing
  assertion is the item's own requirement, and the `strict=True` marker keeps the
  suite honest if the behavior later appears.
- Item (h)'s "receipt gap recorded" is only observable with a receipt **due**, so arm 2
  runs a session whose mounts succeed while the receipt leg answers `503`. Without
  that arm the gap counter is trivially `0` and would prove nothing.
- Item (d)'s "pinned mounts never cold-unmount" is only meaningful if the pin actually
  holds: the mount is made while the session is graded (task_id tagged), and the test
  asserts the pin (`mount.pinned is True`) *and* the survival, so a pin that silently
  failed to hold would fail the battery.
