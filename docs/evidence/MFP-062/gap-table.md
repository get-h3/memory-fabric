# MFP-062 — the §2 gap table corrected against live evidence

Row: **MFP-062**. Date: 2026-12-06. Worktree `/home/kara/worktrees/memory-fabric-MFP-062`
(branch `wt/MFP-062`, base `19e38a9`). Files changed: `docs/full-memory-system.md`
(the §2 inventory table) and this evidence file. No product code, no daemon
restart, no token mint, no live record written or deleted by this row.

Method: read every row of the table, then read the artifact it cites. A row was
changed only where an artifact in this repository at this commit contradicts its
text. The before column quotes the **load-bearing clause** of the old cell, not
the whole cell; the full old text is in `git show 19e38a9:docs/full-memory-system.md`.

## Disposition table

| # | Row (capability) | Before | After | Evidence |
|---|---|---|---|---|
| 1 | Three-layer session profile | CODE-ONLY; "No end-to-end fleet acceptance." | **unchanged** | No artifact demonstrates L2-project + L3-task + L-file resolution in a real fleet session. The pilot supplies one flat `session_tags` map (`scripts/pilot_rollout.py:705`), not per-layer resolution. |
| 2 | Fail-closed tag grading | CODE-ONLY; "Live prompt-lane propagation remains MFH-011." | **unchanged** | The pilot's `ac2_tag` is a host-relayed tag set, not prompt-lane propagation (see row 13); MFH-011 is still the open row, so the sentence is still true. |
| 3 | Lane→project namespace aliases | LANDED, NOT LIVE-PROVEN; "Live grants still block mount." | **CHANGED** — grants no longer block mount for the five pilot namespaces, but no scheduler lane has been shown resolving its namespace through the alias map | `docs/evidence/MFP-047/live-rollout.md:15-21` (2 mounts per lane, `scoped=true`); `docs/evidence/MFP-047/live-rollout.md:8-13` (one minted token per lane); `scripts/pilot_rollout.py:703-708` (`session_tags={"project": ns, …}` set directly by the battery). State stays LANDED, NOT LIVE-PROVEN. |
| 4 | Pre-loaded project memory | PARTIAL; row counts per project | **unchanged** | Nothing re-measured the fleet row counts or the legacy-row coverage; the pilot proves five namespaces can mount, not that every active project is seeded. |
| 5 | Mount / unmount / reslice session context | CODE-ONLY; "reslice dispatch exists but is not exposed as a tool schema." | **CHANGED** — `fabric_reslice` IS an advertised tool schema; no live agent-driven mount lifecycle is observed | `memory_fabric/tools.py:76` (`"name": "fabric_reslice"`); `plugin.yaml:25` (`provides_tools` includes `fabric_reslice`); the independent audit already called the old claim stale — `docs/evidence/MFP-048/independent-audit.md:137`. State stays CODE-ONLY. |
| 6 | Session size control | CODE-ONLY; ceilings/floors/pins exist | **unchanged** | No over-limit, pin, eviction or hold-timeout enforcement was exercised; MFP-055 tests the record-size cap, which is a different capability (row 10). |
| 7 | Durable agent add | CODE-ONLY; "Live proof blocked (see below)." | **CHANGED (one clause)** — the live wire round trip is proven; the agent-tool verb leg is not independently live-proven | `docs/evidence/MFP-047/live-rollout.md:34` (create 201 → read 200 → update 200 → forget 200 → 410 over the live route); `docs/evidence/MFP-048/independent-audit.md:140` (a raw HTTP leg is not proof of agent-tool wiring). State stays CODE-ONLY. |
| 8 | Durable agent update | CODE-ONLY; "Live proof blocked." | **CHANGED (one clause)** — same split as row 7 | `docs/evidence/MFP-047/live-rollout.md:34`; `docs/evidence/MFP-048/independent-audit.md:142`. |
| 9 | Durable agent remove / forget | CODE-ONLY; "Live proof blocked." | **CHANGED (one clause)** — same split as row 7 | `docs/evidence/MFP-047/live-rollout.md:34` (forget 200 rev3, read-after-forget 410 `RECORD_DELETED`); `docs/evidence/MFP-048/independent-audit.md:143`. |
| 10 | Record-level size and retention | PARTIAL; cap enforced plugin-side and server-side; no TTL/revision-cap/GC yet | **unchanged** | MFP-055 confirms exactly that, with both layers refusing a 69 632-char write: plugin pre-wire `SIZE_OVER_CAP` with 0 client calls, server HTTP 400 `SIZE_OVER_CAP` (`docs/evidence/MFP-055/budget-enforcement.md:6-10,52-58`); cap constant `memory_fabric/record_contract.py:63`. Nothing added TTL, revision-cap or GC enforcement. |
| 11 | Selectable memory taxonomy | **MISSING / PARTIAL**; seeder writes `completed`/`prd`; no complete vocabulary across legacy rows | **unchanged** | The closed enum exists (`memory_fabric/record_contract.py:46`), but the preload writes one domain (`docs/preload-taxonomy.md:22`), the seeder writes lifecycle kinds only (`scripts/preload_projects.py:208,512`), and the live recall still reads an unclassified legacy row — `kinds {"None": 1, "completed": 3, "lesson": 54, "prd": 1}` (`docs/evidence/MFP-047/live-rollout.md:32`). The row is still true. |
| 12 | Per-project / per-lane grant provisioning | **BLOCKED**; "shipped token covers `fabric-pilot` only; real namespaces refused" | **CHANGED → PARTIAL** — per-lane tokens were minted MANUALLY and worked for five real namespaces; provisioning is not automated and the shipped token still covers `fabric-pilot` only | `docs/evidence/MFP-047/live-rollout.md:8-13` (one least-privilege token per lane, five namespaces, two of them created for the pilot); `docs/evidence/MFP-047/live-rollout.md:15-21` (scoped mounts + CRUD with those tokens); `docs/evidence/MFP-048/independent-audit.md:126` (per-project provisioning not established); `README.md:120` (shipped token scoped to `fabric-pilot`). State is PARTIAL, not DONE, because minting is manual. |
| 13 | Lane tag propagation to prompt sessions | **BLOCKED**; "prompt-lane sessions resolve `scoped=false`" | **unchanged** | The pilot's `ac2_tag` passes `session_tags` straight to `provider.initialize` (`scripts/pilot_rollout.py:703-717`) — probe-session tagging, not prompt-lane resolution. MFH-006's identity work is a fail-closed refusal: `422 BINDING_IDENTITY_REQUIRED` on a project-less binding write (`docs/evidence/MFH-004/recall-flip.md:616` onward; `docs/evidence/MFP-048/independent-audit.md:15`). Neither proves a scheduler-spawned prompt lane resolving scoped, so the BLOCKED row stands. |
| 14 | Live fleet proof | **MISSING**; no lane demonstrated mount → read → write → update → recall → delete; daemon predates the route and answers 404 | **CHANGED → PARTIAL** — five lane namespaces demonstrated mount, recall, the live CRUD round trip, refusal, both-layer cap refusal, isolation and self-cleanup; residual limits kept in the cell | `docs/evidence/MFP-047/live-rollout.md:6,15-21,34-40` (5/5 PASS); `docs/evidence/MFP-047/pilot-report.json` (`pass: true`, `generated_at 2026-12-06T13:06:31+00:00`); `docs/evidence/MFP-055/budget-enforcement.md:6-10,52-58`; `docs/evidence/MFP-059/fixture-cleanup.md:61-72,159-169` (319/319 rows 204 → 404, `cleanup_residue` empty). The 404 observation is stale: the daemon serving these runs started 2026-12-06 01:41 (`docs/evidence/MFH-004/recall-flip.md:620-623`) and answered 201 on the scoped route. |
| 15 | Owner-facing custom profiles/presets | **MISSING**; no named presets | **CHANGED → CODE-ONLY** — four presets ship and validate at load; no live lane assignment | `memory_fabric/defaults/{coding,review,ops,research}.yaml`; `tests/test_profiles.py:70` (parametrized `load_profile` for all four); `tests/test_packaging.py:61-66` (all four packaged); loaded by hand at this commit: coding 3 layers/4 rules, review 3/4, ops 2/3, research 2/3. `fast` is not shipped (MFP-060; §4 of the same document). |
| 16 | POC/MVP acceptance | PARTIAL; bunker pilot blocked | **unchanged** | MFP-017 is still an owner-gated blocked board row (`.coding-hermes/board/tasks.jsonl:17`; `DRIVER.md:26`), and none of the MFP-047 work is a bunker install. |

Rows 1, 2, 4, 6, 10, 11, 13 and 16 are left alone; the "why" clause is in the
After column above.

## What the corrected rows do NOT claim

Kept explicit so the table cannot be read as more than the artifacts prove:

- **No scheduler-spawned lane is proven.** Every pilot session is created by the
  battery with a `session_tags` map it supplies itself
  (`scripts/pilot_rollout.py:703-717`). The tag source is real (Layer A,
  host-relayed declared tags) and the daemon grades it `scoped=true`
  (`docs/evidence/MFP-047/live-rollout.md:15-21`), but nothing here shows the
  scheduler emitting `MEMORY_FABRIC_TAGS` into a prompt lane. Row 13 therefore
  stays BLOCKED, and row 1 keeps "no scheduler-spawned prompt lane" as a limit.
  (The env-layer *consumer* exists — `memory_fabric/tag_arrival.py:459` — so the
  blocked half is the producer/prompt-lane path, not the parser.)
- **The CRUD ladder ran over the raw route.** `scripts/pilot_rollout.py:772-830`
  calls `/api/fabric/v1/scoped-records` with `urllib`, not the agent tool verbs.
  Rows 7–9 keep CODE-ONLY for that reason; only the wire is live-proven.
- **Budget usage is still unmeasured.** `usage_source: "none"` and null
  `used_bytes` are the honest report (`docs/evidence/MFP-055/budget-enforcement.md:92-129`).
  The over-cap refusal proves the CAP, not usage accounting; row 1 says exactly
  that and nothing more.
- **Five lanes are not the fleet.** Fleet-wide rollout stays unproven, the
  MFP-017 bunker pilot stays open, and the shipped token still covers
  `fabric-pilot` only — all three are named in row 1, and no row is marked
  LIVE-PROVEN on this evidence.
- **MFP-048's own verdicts are not upgraded.** The audit's PARTIAL/CODE-ONLY
  classifications for the narrower capabilities (grants, agent verbs, budget
  measurement) are preserved; only claims the later MFP-047/055/059 artifacts
  directly disprove were changed.

## One edit outside the table (and why)

The MFP-043 landing narrative in §3 carries the same stale sentence —
"**AC5 unfulfilled.** The live :3000 daemon (started 2026-12-01 02:02) predates
the scoped-record route … answers `404 ROUTE_NOT_FOUND`"
(`docs/full-memory-system.md:167-173` before this commit). It sits under a dated
heading (`Landing (2026-12-05)`), so the history itself is accurate, but with
row 14 corrected the document would read as both "live round trip proven" and
"AC5 unfulfilled" in the same file. A dated **Superseded 2026-12-06 (MFP-062)**
note was appended after that paragraph; the historical text is untouched, and
the note states exactly what the pilot proves (the wire) and what it does not
(MFP-043's AC5 was not re-run; the agent tool verbs are not proven).

Stale observations found and deliberately NOT edited (out of this row's scope —
listed here so the foreman can file them):

- `tests/test_durable_crud.py:15-16` — the module docstring's AC ledger still
  says "AC5 live round trip … NOT HERE (live :3000 predates the route)". It is a
  landing-time ledger, not a live claim, but it repeats the stale 404 framing.
- `.coding-hermes/dogfood-log.md:1789,1836,1941,1955` — historical tick logs;
  logs are append-only history and must not be rewritten.
- `memory_fabric/client.py:294,457` — the 404-`ROUTE_NOT_FOUND` handling is a
  correctness RULE (a route-missing daemon must never read as "no record"), and
  it is still right; `docs/full-memory-system.md:157` states that rule and was
  left alone for the same reason.

## Citation existence checks (run at this commit)

Every path cited by a changed row or by this file was checked to exist, and each
`file:line` anchor was matched by content:

    memory_fabric/tools.py:76                  "name": "fabric_reslice"
    plugin.yaml:25                             provides_tools ... fabric_reslice
    memory_fabric/record_contract.py:46        RECORD_KINDS: Tuple
    memory_fabric/record_contract.py:63        RECORD_MAX_CANONICAL_BYTES = 64 * 1024
    README.md:120                              shipped pilot token scoped to `fabric-pilot`
    docs/preload-taxonomy.md:22                the preload always writes `lifecycle`
    scripts/pilot_rollout.py:705               session_tags={
    scripts/pilot_rollout.py:878               zero = zero_wire_refusal(provider, other_ns)
    scripts/preload_projects.py:208,512        def classify(...); "kind": "prd"
    memory_fabric/tag_arrival.py:459           # 3. MEMORY_FABRIC_TAGS env (MFH-011)
    docs/evidence/MFP-047/live-rollout.md:6    Overall: **PASS** — 5/5 pilots green.
    docs/evidence/MFP-055/budget-enforcement.md:6   Verdict: both layers enforce.
    docs/evidence/MFP-059/fixture-cleanup.md:51,141 319; cleanup_residue
    docs/evidence/MFP-048/independent-audit.md:15,126,137  identity refusal; grants PARTIAL; reslice stale
    docs/evidence/MFH-004/recall-flip.md:616   ## S5 re-measurement — MFH-006 (2026-12-06)

Also present: `docs/evidence/MFP-047/pilot-report.json`,
`docs/evidence/MFP-055/pilot-report.json`, `docs/evidence/MFP-059/pilot-report.json`,
`docs/evidence/MFP-047/live-rollout.md`, `docs/evidence/MFP-055/budget-enforcement.md`,
`docs/evidence/MFP-059/fixture-cleanup.md`, `docs/evidence/MFP-048/independent-audit.md`,
`memory_fabric/defaults/{coding,review,ops,research}.yaml`, `tests/test_profiles.py`,
`tests/test_packaging.py`, `tests/test_durable_crud.py`, `DRIVER.md`,
`.coding-hermes/board/tasks.jsonl`.

## Gates

- `.venv/bin/python -m pytest -q` at this commit: **860 passed in 61.51s**.
- The table was re-read after editing: 3 columns, 16 capability rows, unchanged
  header and legend. No row's state was upgraded beyond the artifact that
  supports it.
- Every path cited by the corrected rows exists at this commit; each `file:line`
  anchor was matched by content (the check script and its output are summarized
  above).
