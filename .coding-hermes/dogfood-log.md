# Dogfood — memory-fabric — 2026-12-01

Tick: memory-fabric-dogfood-2026-12-01-11-17-19 (fire 2; fire 1 wrote the DuckBrain run record and QA evidence)

Verdict: PROMISING-BUT-ROUGH

## Promise under test
A Hermes user can point `memory.provider` at memory-fabric, inspect the fabric
config/status/receipts from the CLI, and have a tagged session mount its project
slices with receipts on the DuckBrain fabric wire.

## What fire 1 measured (kept as evidence, not re-run)
- `hermes memory status` / `hermes memory-fabric status` / `config show` all work;
  `receipt` returns the documented typed refusal `NO_RECEIPT_SOURCE`.
- Status cost: WALL 3.42s / 3.11s / 4.25s, MAXRSS ~152MB, rc 0.
- Install battery on bunker-mvp agent `6c82af21` at HEAD `949d2cd`:
  target-binding OK, fresh-install OK, lint OK, 491 tests passed, ci-pass OK;
  `chaos-disconnect` FAIL; shutdown/corruption cells skipped by safety gates.
- Evidence: `~/.hermes/qa/evidence/memory-fabric/qa-20261201T114006Z`
  (`manifest.json`, `evidence.jsonl`, `logs/qa-logs-3493872/disc.log`,
  `UNFILED-findings.md`).

## What this fire did
- Confirmed the product tree is unchanged since the install-tested HEAD:
  `git diff --stat 949d2cd..38ab921` touches only
  `.coding-hermes/board/{tasks,events}.jsonl`. Install coverage therefore still
  holds; no battery relaunch and no SKIPPED-install row.
- Re-measured the headline op at HEAD `38ab921`: `hermes memory-fabric status`
  WALL 3.37s / 3.90s, MAXRSS ~152MB, rc 0. Startup-dominated; not slow enough
  for a user to act on, so no PERF row.
- Reproduced the two CLI findings live and filed all findings as board rows
  (fire 1 could not write the board):
  - `MFP-022` P2 — `--profile` selects a Hermes profile, not the fabric config
    profile; refusal does not explain the two namespaces.
  - `MFP-023` P1 — documented `config set` refuses outside a Hermes core
    process with `CONFIG_STORE_UNAVAILABLE`, while README presents it as the
    normal setup path.
  - `MFP-024` P1 — `chaos-disconnect` RED: `FabricHttpClient` calls
    `urllib.request.urlopen` directly with no loopback bypass, so
    `HTTP_PROXY=http://127.0.0.1:9` from the battery cut routes a loopback
    DuckBrain stub request through the dead proxy
    (`tests/test_acceptance_battery.py:146`).

## Friction / trust notes
Time-to-first-success: the read-only inspection path is immediate; changing
configuration from a plain shell is the blocker (MFP-023). No data corruption or
restart-persistence issue observed. No code was modified by this lane.

## Next
The foreman should schedule MFP-023 and MFP-024 first; MFP-022 is help/docs
polish. MFP-017 (bunker pilot) remains owner-gated.

## Fire 3 — records-only receipt (2026-12-01 12:09Z dispatch, glm-5.3-flash)

Third delivery of the same tick; fire 2's fresh product arm left no open
clause, so this fire is a provenance check, not a re-walk.

- Census (agent.log turn_context, history=0, turn-watch excluded): 3
  dispatches of this tick — 11:17Z (gpt-5.6-terra), 11:49Z (deepseek-flash),
  12:09Z (glm-5.3-flash, this fire) — all ONE session 71694447, no foreign
  live owner.
- Stand-down proofs at origin tip 596ccf4: tick marker committed in
  dogfood-log.md; MFP-022/023/024 counted once each in the committed
  tasks.jsonl blob; paired task_created events present in the committed
  events.jsonl blob (76 lines, worktree == committed); HEAD...origin/main
  = 0 0.
- Product delta empty: 949d2cd (install-tested)..596ccf4 touches only
  .coding-hermes records paths; 596ccf4..HEAD empty; 949d2cd still an
  ancestor of origin/main. Install coverage (battery evidence
  qa-20261201T114006Z) holds; no battery relaunch, no SKIPPED-install row.
- Untracked worktree artifacts observed, NOT committed or removed by this
  lane: DRIVER.md (a leaked foreman prompt brief at the repo root) and
  uv.lock (2026-11-30 uv run). Left for the foreman to own or ignore.
- No new findings; board state unchanged (pending: MFP-005, 017
  owner-gated, 022, 023, 024, MFH-001 blocked, MFH-005..008).
