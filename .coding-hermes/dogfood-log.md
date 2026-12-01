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
