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

## Fire 4 — records-only receipt (2026-12-01 12:37Z dispatch, glm-5.3)

Fourth delivery of the same tick; fire 2's fresh product arm still leaves no
open clause, so this fire is again a provenance check, not a re-walk.

- Census (agent.log + agent.log.1 turn_context, history=0, turn-watch
  excluded): 4 dispatches of this tick — 11:17Z (openai/gpt-5.6-terra),
  11:49Z (deepseek-flash), 12:09Z (glm-5.3-flash), 12:37Z (glm-5.3, this
  fire) — all ONE session 71694447, no foreign live owner. Entry map: fire 1
  → DuckBrain run record only; fire 2 → main entry (596ccf4); fire 3 →
  fire-3 receipt (c35eac3); fire 4 → this entry.
- Stand-down proofs at origin tip c35eac3 (fetched, HEAD...origin/main
  = 0 0): product delta 949d2cd..c35eac3 touches only .coding-hermes records
  paths (board tasks/events, dogfood-log.md, wave manifest); 949d2cd is an
  ancestor of HEAD, so install coverage (battery qa-20261201T114006Z) still
  holds; no battery relaunch, no SKIPPED-install row.
- AC-pin decay check on the rows this tick filed: MFP-022/023/024 all still
  pending at tip; grep of product source for the three row ids returns 0 hits
  (no fix landed in-tree yet). Sibling foreman wave
  memory-fabric-foreman-2026-12-01-12-10-20 (dispatched 12:24:12Z, LIVE at
  receipt time): workers on wt/MFP-023 + wt/MFP-024 at base 596ccf4;
  MFP-022 sequenced serial after the wave merges (shared cli.py file
  hazard, per the wave manifest). This lane touched no worktree and no code.
- Board census at tip (tasks.jsonl alone, jq .id): 32 rows / 32 distinct
  ids / 0 duplicates; pending 8 (MFP-017 owner-gated, 022, 023, 024,
  MFH-005..008), blocked 1 (MFH-001), complete 23. Board blob unchanged by
  this lane (hash-object equality against origin/main asserted at push).
- Corrections to fire 3's receipt, disclosed not silently rewritten: (1)
  fire 3's pending list included MFP-005, which was already `complete` at
  fire 3's own base 596ccf4 — the corrected predicate is 8 pending, not 9;
  (2) fire 3 wrote no DuckBrain record key — the only dogfood keys before
  this fire were the fire-1 run record and -fire2.
- Memory leg: DuckBrain key
  `/dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-11-17-19-fire4`
  written BEFORE this entry (namespace memoryfabric, id a66f2fe3); readback
  = recall with explicit namespace (count 1) + partition grep key 1 / id 1.
- Untracked residue unchanged: DRIVER.md + uv.lock left untracked for the
  foreman (documented in the wave manifest recovery note). Zero rows filed
  this fire; board state unchanged by this lane.

## Fire 5 — records-only receipt (2026-12-01 12:54Z dispatch, cline-pass/glm-5.3)

Fifth delivery of the same tick; fire 2's fresh product arm still leaves no
open clause, so this fire is again a provenance check, not a re-walk.

- Census (agent.log + agent.log.1 turn_context, history=0, turn-watch
  excluded): 5 dispatches of this tick — 11:17Z (openai/gpt-5.6-terra),
  11:49Z (deepseek-flash), 12:09Z (glm-5.3-flash), 12:37Z (glm-5.3),
  12:54Z (cline-pass/glm-5.3, this fire) — all ONE session 71694447, no
  foreign live owner. Entry map: fire 1 -> DuckBrain run record only;
  fire 2 -> main entry (596ccf4); fire 3 -> c35eac3; fire 4 -> 5dee593;
  fire 5 -> this entry.
- Stand-down proofs at origin tip 5dee593 (fetched, HEAD...origin/main
  = 0 0): tick marker committed in dogfood-log.md; MFP-022/023/024
  counted once each in the committed tasks.jsonl blob and once each as
  task_created in the committed events.jsonl blob; product delta
  596ccf4..HEAD touches only .coding-hermes records paths; 949d2cd is an
  ancestor of HEAD, so install coverage (battery qa-20261201T114006Z)
  still holds; no battery relaunch, no SKIPPED-install row.
- AC-pin decay check: MFP-022/023/024 still pending at tip; grep of
  product source for the three row ids returns 0 hits (no fix landed
  in-tree yet).
- Observed, not filed: sibling foreman wave
  memory-fabric-foreman-2026-12-01-12-10-20 is still open
  (finished_at null, dispatched 12:24:12Z); its worktrees wt/MFP-023 and
  wt/MFP-024 remain at base 596ccf4 with zero commits and no live worker
  processes at 13:00Z — foreman recovery is owed by the next foreman
  tick. This lane touched no worktree and no code.
- Board census at tip (tasks.jsonl alone, jq .id): 32 rows / 32 distinct
  ids / 0 duplicates; pending 8 (MFP-017 owner-gated, 022, 023, 024,
  MFH-005..008), blocked 1 (MFH-001), complete 23. Board blob unchanged
  by this lane.
- Memory leg: DuckBrain key
  `/dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-11-17-19-fire5`
  written BEFORE this entry (namespace memoryfabric, id 7ab5641d,
  partition event/2026-12/). Readback: store-of-record grep = key 1 /
  id 1. The MCP recall leg lost its stdio subprocess mid-call
  (outcome_uncertain) and was not retried per the no-retry rule, so the
  recall half is unproven; the record is proven on disk.
- Untracked residue unchanged: DRIVER.md + uv.lock left untracked for the
  foreman. Zero rows filed this fire; board state unchanged by this lane.

## Fire 6 — records-only receipt (2026-12-01 13:31Z, gpt-6-luna session 71694447)

Steward stand-down again: no re-walk. New live data only.

- MFP-023 boundary refinement (reconciles this fire's first probe against the
  row's reasoning): on the DEFAULT config root, `hermes memory-fabric config
  set layer.L2-project.ceiling 1200` SUCCEEDED rc=0 (idempotent, loader-
  validated). With an OVERRIDDEN --config-root (/home/kara/.hermes/cache/
  scratch/mf-fire6-nonexistent, never created), the same command refused rc=1
  CONFIG_STORE_UNAVAILABLE. So the refusal binds to the config-root-override
  arm, not the documented default path. Foreman boundary data; row untouched.
- Perf: `hermes memory-fabric status` 2.90s / 3.02s real (warm, back-to-back),
  `config show` 2.50s — hermes CLI interpreter startup dominates; nothing a
  user would notice beyond it. No PERF rows filed; this is the win-nobody-can-
  feels outcome the perf doctrine asks to be stated plainly.
- Session surface: fabric_status ok/unscoped (fail-closed, no tags supplied);
  fabric_mount refused; fabric_write quarantined — correct quarantine, clear
  typed errors. DuckBrain :3000 healthy during the walk (uptime ~6h).
- Census at origin tip 4b3c185 (fetched): 32 rows / 32 distinct ids; pending 8
  (MFP-017 owner-gated, 022, 023, 024, MFH-005..008), blocked 1 (MFH-001),
  complete 23; grep for the three dogfood row ids in product source still 0
  hits; foreman wave 2026-12-01-12-10-20 worktrees wt/MFP-023 + wt/MFP-024
  still stalled at base 596ccf4 — recovery owed by the next foreman tick.
- Memory leg: DuckBrain key
  `/dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-11-17-19-fire6`
  written BEFORE this entry (namespace memoryfabric, id c2f0dd03, partition
  event/2026-12/); readback proven on disk (store-of-record grep = key 1 /
  id 1, line 10 of event/2026-12/current.jsonl).
- Untracked residue unchanged: DRIVER.md + uv.lock left untracked for the
  foreman. Zero rows filed this fire; board state unchanged by this lane.

## Fire 7 — full walk (2026-12-01 14:03Z dispatch, tick memory-fabric-dogfood-2026-12-01-11-17-19)

Census (agent.log turn_context, history=0, turn-watch excluded): 7 dispatches of
this tick — 11:17Z (openai/gpt-5.6-terra), 11:49Z (deepseek-flash),
12:09Z (glm-5.3-flash), 12:37Z (glm-5.3), 12:54Z (cline-pass/glm-5.3),
13:14Z (cline-pass/kimi-k3), 13:33Z (this fire). All one session 71694447,
no foreign live owner. Fire 6's receipt (1099da2) covers through the 13:14Z
dispatch; this fire had real product delta, so it walked, did not stand down.

### Product moved three times mid-fire (sibling foreman live)
- cc3ec4c (13:40Z) landed MFP-023 (file-backed config-root store) before this
  fire began reading; foreman closed MFP-023 (3e3106b merge, judge 41c549b4
  PASS, boarded at 797ce3a).
- While this fire was mid-walk the foreman landed f3efa1a (MFP-024 proxy
  loopback bypass), then 9a05350 + 1624109 (MFP-022 --fabric-profile flag with
  --profile alias), closed MFP-024 (judge d6c4f122 PASS) and filed follow-ups
  MFP-025 (settings.json whitelist write-drop) and MFP-026 (proxy-bypass
  judge-uncovered paths); board tip 943e9f7. The local working tree was
  fast-forwarded to 943e9f7 by the sibling mid-fire (reconciled: earlier
  read-only greps at the older tip are not attributed to the new tree).
- This lane did not pull, push, or modify any product file; the fast-forward
  was the sibling's.

### User walk (at the pre-MFP-022-fix tip for the flag, 943e9f7 for the rest)
- Fresh --config-root arm: `config set --config-root <scratch>/mf-fire7-root
  layer.L2-project.ceiling 1776` refused CONFIG_NOT_FOUND with an exact cp
  hint — good refusal UX (README lines 38-41 document the mkdir+cp step, so
  this is documented behavior, not a gap). After cp defaults/coding.yaml the
  same command rc=0 (loader-validated), ceiling: 1776 byte-verified in
  coding.yaml line 17, and `config show --config-root DIR` reads it back
  (ceiling 1776 in the L2-project layer). The fire-6 blocker (MFP-023) is
  resolved for this flow.
- NEW FINDING filed as MFP-027 (P2): the DEPLOYED plugin copy at
  ~/.hermes/plugins/memory-fabric (mtimes 06:24) predates all three merged
  fixes; the README-documented `hermes memory-fabric --fabric-profile coding
  status` fails under the launcher in 3 forms (provider refusal treating
  'coding' as subcommand; 'unrecognized arguments' for the other two), while
  repo-direct `python -m memory_fabric.cli --fabric-profile coding status` is
  rc 0. Failure persists after the local tree holds the fix → merge ≠
  deployed; README install is a manual cp with no documented refresh path and
  today's ACs demanded none. boardctl create MFP-027 verified: row present,
  paired task_created event present, validate OK (44 pre-existing warnings,
  none new). First id minted (MFP-026) was lost to a race with the sibling's
  judge-follow-up row at 14:55Z — re-minted per the minter, never reused.
- Perf: config show 2.53s / 4.38s real (warm), interpreter-startup dominated
  as in fires 2/6 — not a user-noticeable slowdown; no PERF row.
- Regression: tests/test_cli_install.py 54 passed (0.63s) locally.

### Install leg (twice; product moved between)
- Battery 1 on bunker-mvp agent 8dc36be8 graded HEAD 797ce3a: fresh-install
  OK, lint OK, tests OK, ci-pass OK, chaos-resource PASS; chaos-disconnect
  FAIL — test_acceptance_battery.py:146 AssertionError "a tagged spawn must
  self-mount at least one slice", the exact MFP-024 defect (correct for that
  tip; the fix landed 17 minutes after launch). Evidence:
  ~/.hermes/qa/evidence/memory-fabric/qa-20261201T143551Z.
- Battery 2 relaunch at 943e9f7 (agent 7adb4287, same server): fresh-install
  OK, lint OK, tests OK, ci-pass OK, chaos-resource PASS, chaos-disconnect
  INFO "passes with network cut (no network dep)" — MFP-024's AC "fresh
  bunker-qa battery reports chaos-disconnect at the fix commit" is
  lane-verified live. No shutdown/corruption/deploy legs (safety-gated, as in
  all prior fires). Evidence:
  ~/.hermes/qa/evidence/memory-fabric/qa-20261201T151307Z.

### Verdict update
The three fire-2 findings (MFP-022/023/024) are all fixed and closed within
hours, verified live by this lane (config set/readback loop, battery 2). The
remaining real gap is deployment liveness (MFP-027): fixes close in the repo
faster than the served surface refreshes. Value: the product now does what
the README says when installed from HEAD; the install path itself is the
rough edge.

Memory leg: DuckBrain key
/dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-11-17-19-fire7
(namespace memoryfabric, id 3129b078-c5a6-40d3-bcfc-05df8f444b58, partition
event/2026-12/) written BEFORE this entry; store-of-record readback = key
grep 1 / id grep 1 in namespaces/memoryfabric/event/2026-12/current.jsonl
(note: record JSON is space-less; substring greps match). MCP write returned
success first call.

## Fire 8 — records-only receipt (2026-12-01 15:42Z dispatch, glm-5.3-flash)

Steward stand-down of the same tick; fire 7 walked the product, so this fire is
a provenance check plus new live data, not a re-walk.

- Origin tip 4c89110 = HEAD; fetched; HEAD..origin/main = 0 and 0. Board tail
  unchanged since fire 7: 35 rows / distinct ids, pending MFP-025/026/027
  (plus owner-gated MFP-017, open MFH-005..008, blocked MFH-001);
  MFP-022/023/024 complete. No board blob change since fire 7's commit.
- NEW: the stalled foreman worktrees wt/MFP-023 and wt/MFP-024 (stalled at
  base 596ccf4 per fires 3-6) are GONE — `git worktree list` shows only main.
  The "recovery owed by the next foreman tick" is resolved (foreman merge
  016f3c5/6e347db closed the wave). Nothing owed.
- MFP-027 still live at 15:42Z, same evidence class as fire 7: deployed copy
  ~/.hermes/plugins/memory-fabric mtimes still 06:24; deployed cli.py has 0
  hits for fabric-profile vs 10 in the repo copy. Cited against the existing
  row, NOT re-filed.
- Install coverage holds without a relaunch: tested head of battery 2 was
  943e9f7 (qa-20261201T151307Z); delta since touches only .coding-hermes
  records paths. No SKIPPED-install row needed.
- Memory leg: DuckBrain key
  /dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-11-17-19-fire8
  (namespace memoryfabric, id d100fb9e-5089-4548-832e-a0c8af34108d, partition
  event/2026-12/) written BEFORE this entry; store-of-record readback = key
  grep 1 / id grep 1 in namespaces/memoryfabric/event/2026-12/current.jsonl.
- Zero rows filed this fire; no code touched; untracked residue (DRIVER.md,
  uv.lock) left for the foreman unchanged.

## Fire 1 — full walk + installed battery (2026-12-01 ~13:58-14:05 EST, NEW tick memory-fabric-dogfood-2026-12-01-18-38-16; gpt-6-luna)

First fire of a NEW scheduler tick (the entries above belong to the retired
tick 11-17-19; this fire walked because the product moved since battery 2's
test head 943e9f7).

- Board: 35 rows at read time; pending MFP-017 (owner-gated) + MFH-005..008;
  MFP-025/026/027 closed by foreman wave 15-37-00; sibling wave
  17-23-07 LIVE mid-fire (landed MFP-029 prune b40cb69 at 18:11Z and MFP-028
  read-merge-write serialization 8b5861c at 18:35Z; board files carry
  uncommitted sibling edits this lane did not touch).
- MFP-027 live verification (user walk): deployed copy at
  ~/.hermes/plugins/memory-fabric refreshed (mtimes 09:51, `--fabric-profile`
  present in deployed cli.py); `scripts/sync_plugin_deploy.py` verify →
  status ok, rc=0 (50ms); the launcher path that failed in fire 7,
  `hermes memory-fabric --fabric-profile coding status`, is rc=0. The deploy
  refresh path (README "Update / refresh" section) does what it documents.
- New `--prune` flag exercised on a SCRATCH deploy dir only
  (~/.hermes/cache/scratch/mf-prune-walk; live deploy untouched): verify
  mismatch rc=1 naming `missing_deploy_parts`/`extras`/`unequal`; `--prune`
  without `--apply` → rc=2 JSON error "nothing deleted"; `--apply` copy-only
  keeps the stale module and lists it in `extras` (status mismatch, exit 1);
  `--apply --prune` removes it and lists it in `pruned`, status ok rc=0.
  MFP-029's ACs hold live.
- Perf (Step 2b, warm AND cold): `hermes memory-fabric --fabric-profile
  coding status` 4.66s first (cold), then 2.63s / 2.57s / 3.03s warm;
  `config show` 2.50s warm. Baseline `hermes memory status` 6.79s.
  Interpreter-startup dominated, same class as fires 2/6/7; the plugin status
  reads are FASTER than the builtin baseline, so nothing a user would act on
  — no PERF row, stated as the win-nobody-can-feel outcome. No profiling run
  justified by the numbers.
- Install leg (battery 3): agent 2ffbf871 @ bunker-mvp (launched via
  bunker-qa.sh, --keep), graded 8b5861c: fresh-install OK, lint OK, tests OK
  (pytest -x -q rc=0, **519 passed** in 42.24s), ci-pass OK (act skip, no
  triggerable workflow), chaos-disconnect INFO "passes with network cut",
  chaos-resource PASS (3GB cap); docker-deploy + chaos-shutdown SKIPPED by
  the controller safety gate; chaos-corruption/chaos-errorpath N/A.
  Fresh-machine documented entry point executed:
  `python -m memory_fabric.cli --fabric-profile coding status` on the
  installed venv → rc=0 with the typed first-run refusal
  (`profile config not found`). Evidence committed byte-identical at
  .coding-hermes/evidence/qa-20261201T185839Z/ (INDEX.md with provenance;
  ledger sha256 ed764388c69a09684a0b1f0962a1bfa20cf6b037da2b0d09a23bea629c31c4cc
  matching the /tmp collect file). No SKIPPED-install row needed, the leg ran.
- Findings: none new — the fire-7 finding (MFP-027 deploy lag) is now
  verified fixed live by this lane; today's install coverage is at the
  newest tip including MFP-025..028 fixes. Zero rows filed this fire.
- Push withheld by this lane deliberately: local HEAD carries the live
  sibling foreman's in-flight commits (b40cb69, 8b5861c) and uncommitted
  board edits; publishing them is the foreman's closeout, not the dogfood
  lane's. This lane's commit touches only .coding-hermes/evidence/ +
  dogfood-log.md. No SKIPPED-install row.

## Fire 2 — records-only receipt (2026-12-01 14:17:19 EST dispatch, glm-5.3)

Stand-down of the same tick: fire 1 completed the full walk (MFP-027
deploy-refresh verified live, scratch `--prune` exercise, perf no-op,
installed battery 3 at graded 8b5861c), so this fire is a provenance
check, not a re-walk.

- Census (agent.log turn_context, history=0): THREE dispatches of this
  tick label, all in session 83c99501 — 13:38:46 (fire 1 walk),
  14:03:53 (mid-walk re-delivery while fire 1's window was still open;
  absorbed by fire 1's combined reply but not named in its entry —
  recorded here), 14:17:19 (this fire). No foreign session or owner.
- Provenance at origin/main (git@github.com:get-h3/memory-fabric.git):
  fetched; `git rev-list --left-right --count HEAD...origin/main` = 0/0;
  fire-1 receipt 4a8324e and the evidence tree
  `.coding-hermes/evidence/qa-20261201T185839Z/` (INDEX.md + manifest +
  logs/qa-logs-3747824/*) present in the remote blob; fire-1 marker
  grep in remote dogfood-log.md = 1.
- Board unchanged by this fire and byte-identical to the remote:
  `git hash-object .coding-hermes/board/tasks.jsonl` =
  `git rev-parse origin/main:.coding-hermes/board/tasks.jsonl` =
  1a27e11a8fedfc622e46e9780821f45a1607ccec. Per-file census
  (rows/distinct-ids/duplicates): tasks.jsonl 42/42/0, events.jsonl
  99/99/0, fixtures.jsonl 1/1/0; status tally 31 complete / 10 pending
  / 1 blocked. Pending MFP-030..034 are foreman/PM-filed rows (plus
  owner-gated deferred MFP-017) — fire 1 filed zero rows, so no
  dogfood-filed pending row needs an AC-pin decay check this fire.
- Product delta: `git diff --name-only 8b5861c..HEAD` names only
  record paths (`.coding-hermes/board/*`, `.coding-hermes/dogfood-log.md`,
  `.coding-hermes/evidence/qa-20261201T185839Z/*`,
  `.coding-hermes/waves/memory-fabric-foreman-2026-12-01-17-23-07.json`)
  — the allowlist diff against `memory_fabric/`, `tests/`, `scripts/`,
  `docs/`, README is EMPTY, so fire 1's completed user workflow remains
  reusable and the install leg is not owed a relaunch (battery 3 stands
  at graded 8b5861c). The two commits since fire 1's receipt (4a8324e
  evidence/receipt, ea60805 board filing by the foreman lane) are both
  records-only.
- Scheduler row re-checked at delivery time: project memory-fabric-dogfood
  Enabled=true, no disabled_at/disabled_by — not parked.
- Memory leg: DuckBrain key
  /dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-18-38-16-fire2
  (namespace memoryfabric, id 8233a109-59a0-4a21-9998-f72cd2badb76,
  partition event/2026-12/) written BEFORE this entry; store-of-record
  readback = key grep 1 / id grep 1 in
  namespaces/memoryfabric/event/2026-12/current.jsonl.
- Zero rows filed this fire; no code touched; untracked residue
  (DRIVER.md, uv.lock,
  `.coding-hermes/waves/memory-fabric-foreman-2026-12-01-19-09-14.json`)
  left for the foreman unchanged. This fire's commit touches only
  `.coding-hermes/dogfood-log.md`.
## Fire 3 — records-only receipt (2026-12-01 14:26:43 EST dispatch, glm-5.3-flash)

Tick: memory-fabric-dogfood-2026-12-01-18-38-16 — delivery 4 of 4, records-only.

- Dispatch census re-derived (grep -h -a turn_context across agent.log*, unique
  timestamps for this label): 13:38:46, 14:03:53, 14:17:19, 14:26:43 — four
  deliveries. Fire 2's census accounted for the first three (14:03:53 folded
  into fire 1's open walk); this delivery is the fourth, recorded here as
  per-tick Fire 3. Delivery→entry map is now 1:1 with no undocumented fire.
- Dispatch plane: scheduler tick row for the dogfood lane reads status=running,
  spawned 13:38:17 EST, completed_at EMPTY across all four deliveries. Labeled
  inference (close path not observable from inside the lane): the tick never
  receives a completion signal, so the gateway keeps re-delivering the same
  label; receipts stacked on receipts add nothing a human can act on beyond
  this line.
- Stand-down re-derived at this tip (0bb5d48): fire 1's full walk + installed
  battery 3 (agent 2ffbf871 @ bunker-mvp, graded 8b5861c, 519 passed) remain
  the completed user workflow; no open clause from fire 2. This delivery is a
  provenance check, not a fresh arm.
- Product delta vs the battery tree 8b5861c is now NON-EMPTY for product
  paths: 1e12b3a (MFP-030 prune fix, scripts/), wt/MFP-031 39b3840 (README),
  wt/MFP-032 d04275a (tests/). Install/battery leg: HELD this fire, not
  merely covered — the only tree bunker-qa dispatches is the shared primary
  checkout, which sits mid-merge (M README.md, UU
  tests/test_sync_plugin_deploy.py) while the foreman wave is open. The leg
  is OWED on a clean post-wave tree; the next fire of this lane should take
  it (fresh battery over the post-wave tip, scripts/docs/tests all changed)
  unless the wave's own harness closes it first.
- Sibling live owner, named: foreman wave
  memory-fabric-foreman-2026-12-01-19-09-14 (status=running, tokens_in 0,
  finished_at null) — MFP-030 merged (0bb5d48), MFP-031/MFP-032 worktree
  commits unmerged; live worker PIDs observed with cwd=this repo during the
  census, gone by probe time. No dogfood code or board writes were made into
  that lifecycle. Board unchanged by any dogfood fire since ea60805: at this
  tip 42 rows (31 complete / 10 pending / 1 blocked), pending rows
  MFP-030/031/032 are actively owned by the open wave, so zero rows filed is
  correct this fire — no dogfood-filed pending row exists for a decay check.
- Perf: no new use leg was run, so no new measurement; fire 1's perf no-op
  stands.
- Memory leg: DuckBrain key
  /dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-18-38-16-fire3
  (namespace memoryfabric, id b01eaa35-7663-4942-b2e8-e76607643070, partition
  event/2026-12/) written BEFORE this entry; exact-key readback count = 1.
- Zero rows filed; no code touched. Untracked residue (DRIVER.md, uv.lock,
  .coding-hermes/waves/memory-fabric-foreman-2026-12-01-19-09-14.json) and the
  mid-merge index are left for the foreman unchanged. This fire's commit
  touches only .coding-hermes/dogfood-log.md; the ff push (if accepted) also
  carries the foreman's pre-existing local commits 1e12b3a and 0bb5d48 —
  committed by the wave before this fire, disclosed here.

## Fire 4 — records-only receipt (2026-12-01 14:36:15 EST dispatch, ~z-ai/glm-flash-latest)

Tick: memory-fabric-dogfood-2026-12-01-18-38-16 — delivery 5 of 5, records-only.

- Census re-derived (agent.log turn_context, history=0, turn-watch excluded):
  FIVE dispatches of this label — 13:38:46 (glm-5.3-flash), 14:03:53
  (~z-ai/glm-flash-latest, folded into fire 1's window), 14:17:19 (glm-5.3),
  14:26:43 (glm-5.3-flash), 14:36:15 (~z-ai/glm-flash-latest, this fire).
  All ONE session 83c99501, no foreign live owner. The 14:36:15 delivery was
  undocumented in fire 3's "delivery 4 of 4" census — the tick row still reads
  status=running with no completion signal, and the gateway keeps
  re-delivering; delivery→entry map is now 1:1 with this entry.
- Wave memory-fabric-foreman-2026-12-01-19-09-14 has CLOSED: MFP-030/031/032
  merged (0bb5d48 prune-empty-dirs, 9912c2d README prune doc, d04275a
  fcntl-unavailable test; merge tip 5dfe483) and board-closed at 9d738c2.
  HEAD = 9d738c2 = origin/main (0/0); the fire-3 mid-merge UU is resolved.
  Board tail this fire read 42 rows / 42 distinct ids.
- Fire 3's open clause (install leg OWED post-wave; product delta
  8b5861c..9d738c2 = README.md, scripts/sync_plugin_deploy.py,
  tests/test_cli_install.py, tests/test_sync_plugin_deploy.py) was taken up
  by this fire and STOOD DOWN: a sibling lane is LIVE running
  `bunker-qa.sh launch /home/kara/memory-fabric-plugin --server bunker-mvp`
  (PIDs 2278914/2278915/2298833/2298835 observed mid-run; a fifth probe PID
  2304911 died between probes). Racing the same server with a second battery
  is a duplicate dispatch; the leg belongs to that sibling's harness, and the
  next dogfood fire verifies install coverage at ITS graded commit instead.
  The clause stays OPEN, attributed to the sibling, not closed by this lane.
- Sibling workers live in wt/MFP-033 (pending P1 row, prune-containment
  guard): probe PIDs 2237751/2237788 cwd=worktree at receipt time. Not this
  lane's lifecycle; MFP-033/034 are the foreman/PM's rows.
- Perf (Step 2b): no new use leg was run, so no new measurement; fire 1's
  numbers stand (status reads ~2.5-4.7s, interpreter-startup dominated,
  faster than `hermes memory status` baseline — no user-noticeable slowdown,
  no PERF row).
- Memory leg: DuckBrain key
  /dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-18-38-16-fire4
  (namespace memoryfabric, id d4ad1f0c-0de6-4f3f-ada3-c375ae0af01b, partition
  event/2026-12/) written BEFORE this entry; store-of-record readback = key
  grep 1 / id grep 1 in namespaces/memoryfabric/event/2026-12/current.jsonl.
- Zero rows filed; no code touched. The staged sibling board-events edit and
  untracked residue (DRIVER.md, uv.lock, both wave manifest files) are left
  for the foreman unchanged. This fire's commit touches only
  .coding-hermes/dogfood-log.md.

# NEW tick memory-fabric-dogfood-2026-12-01-19-49-20 — owed install battery leg taken (2026-12-01 19:49:20 EST dispatch, glm-5.3-flash)

Fire 1 of a NEW scheduler tick. Inheritance: the previous tick's fire 3/4
entries left the bunker-qa install battery leg OWED on a clean post-wave
tree (only tree battery-3 had graded 8b5861c). No fresh product arm was run
this fire — the fire is exactly that owed leg, taken.

- Wave check at start: 19-09-14 wave finished_at 19:40:00Z, no MERGE_HEAD,
  primary checkout out of the mid-merge hazard. A NEW wave
  memory-fabric-foreman-2026-12-01-19-43-53 is LIVE (MFP-033/034, worktrees
  based at 9d738c2) — the primary checkout was clean at launch, and the
  battery tree is synced at launch, so a later merge cannot contaminate the
  run.
- Dispatch: bunker-qa.sh launch ~/memory-fabric-plugin @ bunker-mvp —
  agent=2c59c895, target-binding verdict=bound (head=9d738c2), evidence sha
  b0f19d37... at launch, collect pulled 28 merge-deduped rows in 1 attempt.
- Verdict (read from the evidence ledger, not the wrapper exit code): ALL
  actionable cells green on tip 9d738c2. fresh-install OK; lint ruff rc=0;
  tests pytest -x -q rc=0 524 passed in 41.19s (battery-3 @ 8b5861c was 519 —
  growth = MFP-030/031/032's new tests, no regression); ci-pass native PASS
  (act skip: no triggerable workflow); chaos-resource PASS at 3G effective
  cap; chaos-disconnect INFO-pass (no network dep); chaos-errorpath INFO
  missing-config UNVERIFIED (no start command observable — standing known
  gap, not re-filed); docker/compose lifecycle cells correctly forced off by
  the live-host safety gate; upgrade/ui-probe/chaos-corruption N/A. Zero
  FAILs.
- The OWED leg is therefore CLOSED: no SKIPPED-install-bunker row (the leg
  ran), zero rows filed (battery green: nothing to work). No code or board
  state touched.
- Perf (Step 2b): the install/battery leg is not a latency-sensitive use;
  no user-noticeable slowness measured. Fire 1 of tick 18-38-16's numbers
  stand (status reads ~2.5-4.7s, interpreter-startup dominated). No PERF row
  — filing one would devalue real findings.
- Durable evidence: ~/.hermes/qa/evidence/memory-fabric/qa-20261201T200252Z
  (evidence.jsonl sha 60610d7a... , 28 rows, logs incl. the 524-passed run;
  cite THIS, not the /tmp collect path, which the harness itself warns is
  deletable).
- Memory leg: DuckBrain key
  /dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-19-49-20 (namespace
  memoryfabric, id 0b728d80-3dd6-475a-b6ec-448e63f04668, partition
  event/2026-12/) written BEFORE this entry; store-of-record readback = key
  grep 1 / id grep 1 in namespaces/memoryfabric/event/2026-12/current.jsonl.
- Commit provenance check: HEAD re-read before reporting; this fire's commit
  touches only .coding-hermes/dogfood-log.md; staged sibling events.jsonl
  edit and untracked foreman residue left unchanged.

## Fire 5 — records-only receipt (2026-12-01 15:01:07 EST dispatch, glm-5.3)

Tick: memory-fabric-dogfood-2026-12-01-18-38-16 — delivery 6 of 6, records-only.

- Census re-derived (agent.log turn_context, history=0, turn-watch excluded):
  SIX dispatches of this label — 13:38:46 (glm-5.3-flash), 14:03:53
  (~z-ai/glm-flash-latest, folded into fire 1), 14:17:19 (glm-5.3),
  14:26:43 (glm-5.3-flash), 14:36:15 (~z-ai/glm-flash-latest, fire 4),
  15:01:07 (glm-5.3, this fire). All ONE session 83c99501, no foreign
  live owner. Delivery→entry map is 1:1 with this entry (fires 1-5).
- OPEN CLAUSE CLOSED (fire 3 owed the install leg; fire 4 deferred to the
  sibling's graded commit): the sibling bunker-qa battery COMPLETED inside
  this fire's window — agent 2c59c895 @ bunker-mvp, launch 19:57:24Z, collect
  finished 20:04:34Z (24 agent rows merged, collect cell OK). Its
  target-binding cell records graded head=9d738c2 = exactly the post-wave
  product tip (MFP-030/031/032 merge tip 5dfe483 + board close 9d738c2) that
  fire 3 named as the owed tree (README.md, scripts/sync_plugin_deploy.py,
  tests/test_cli_install.py, tests/test_sync_plugin_deploy.py). Cells
  quoted from its evidence: fresh-install OK (clean pip install of
  hermes-agent-0.19.0 + deps on the bare agent), lint OK, tests OK
  (pytest -x -q rc=0), ci-pass OK, chaos-resource PASS (3G ulimit -v cap,
  mechanism named), chaos-disconnect INFO (passes with network cut);
  docker-deploy/chaos-shutdown SKIPPED by the live-host safety gate,
  upgrade N/A (no release tags), ui-probe/compose N/A. Zero FAIL cells.
  Evidence dir salvaged out of /tmp by the harness itself:
  /home/kara/.hermes/qa/evidence/memory-fabric/qa-20261201T200252Z
  (evidence.jsonl + logs/ + manifest.json) — survives the /tmp prune; the
  collect cell's WARN (evidence-outside-repo) is answered by that dir.
- Install coverage holds at HEAD: product delta 9d738c2..HEAD (182958f)
  touches only .coding-hermes/dogfood-log.md (fire 4's records commit),
  so the graded tip IS the live product tree. The clause closes
  ATTRIBUTED to the QA lane's battery; this lane launched no racing
  battery at any fire.
- Board unchanged by any dogfood fire since ea60805: 42 rows / 42 distinct
  ids / 0 duplicates; board blob local == remote (4c730a76); HEAD ==
  origin/main at 182958f (0/0). Pending rows re-censused at this tip:
  MFP-017 (owner-gated bunker pilot), MFH-005..008 (duckbrain-server
  owned), MFP-033/034 (owned by live foreman wave 19-43-53, base 9d738c2;
  workers observed live in the wt/MFP-033/034 worktrees during this
  census — foreman lifecycle, not touched). Row-id grep in product
  source (scripts/, src/, README.md) returns no in-tree fix for
  MFP-033/034 yet: both rows are legitimately pending, decay check clean.
  No dogfood-filed pending row exists for a decay check.
- Perf (Step 2b): no new use leg was run, so no new measurement; fire 1's
  numbers stand (status reads ~2.5-4.7s, interpreter-startup dominated,
  faster than the `hermes memory status` baseline — no user-noticeable
  slowdown, no PERF row).
- Memory leg: DuckBrain key
  /dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-18-38-16-fire5
  (namespace memoryfabric, id d6bd14bb-b00c-4320-8cd8-b3ecfb013862,
  partition event/2026-12/) written BEFORE this entry; store-of-record
  readback = key grep 1 / id grep 1 in
  namespaces/memoryfabric/event/2026-12/current.jsonl.
- Zero rows filed; no code touched. Sibling residue left unchanged: the
  staged board events.jsonl edit, untracked DRIVER.md, uv.lock, both
  foreman wave manifest files, and the MFP-034 worktree workers. This
  fire's commit touches only .coding-hermes/dogfood-log.md.

## Fire 6 — records-only receipt (2026-12-01 15:09:02 EST dispatch, glm-5.3)

Tick: memory-fabric-dogfood-2026-12-01-18-38-16 — delivery 7, records-only.

- Census re-derived (agent.log turn_context, history=0, turn-watch excluded):
  SEVEN dispatches of this label — 13:38:46 (fire 1 walk), 14:03:53 (folded),
  14:17:19 (fire 2), 14:26:43 (fire 3), 14:36:15 (fire 4), 15:01:07 (fire 5),
  15:09:02 (this fire). All ONE session 83c99501, no foreign live owner;
  delivery→entry map 1:1 with this entry (fires 1-6). Note: the interleaved
  "# NEW tick ...-19-49-20" entry above this section is the QA lane's own
  fire of a later tick label that took the same battery directly (524
  passed) — its section header sits mid-file because that lane inserted
  rather than appended; ordering by its own header timestamp (19:49:20 EST)
  it is the most recent receipt, after fire 5.
- NEW PRODUCT DELTA since fire 5 / the covered graded tree 9d738c2: MFP-033
  and MFP-034 have landed in main (worktree commits 2aa690c/others, merges
  69e2866 "containment guard" and eedf6c4 "_write_lock failure paths
  tested"). HEAD = eedf6c4, 2 commits ahead of origin/main (origin at
  87ea2fb). Product paths changed again (scripts/sync_plugin_deploy.py,
  tests/) — so install coverage at 9d738c2 is stale for the new tip.
- Clause stays OPEN, attributed: wave memory-fabric-foreman-2026-12-01-19-43-53
  (started 19:43:53Z, no finished_at key) is LIVE mid-closeout in the
  primary checkout at receipt time (live PIDs 2670559/2670591/2670592 cwd =
  this repo; board rows MFP-033/034 still pending — the board close belongs
  to them). Racing the checkout is a duplicate dispatch; this fire files
  zero rows and launches no battery. The OWED coverage over the 033/034
  merges goes to the wave's own closeout (same pattern that covered
  030/031/032: battery 3 + the 19-49-20 battery) or the next fire's
  verification.
- Board unchanged by any dogfood fire since ea60805: 42 rows / 42 ids / 0
  duplicates; pending MFP-017 owner-gated, MFH-005..008 duckbrain-owned,
  MFP-033/034 wave-owned. No dogfood-filed pending row exists.
- Perf (Step 2b): no new use leg was run, so no new measurement; fire 1's
  numbers stand (~2.5-4.7s status reads, interpreter-startup dominated; no
  PERF row).
- Memory leg: DuckBrain key
  /dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-18-38-16-fire6
  (namespace memoryfabric, id 3bc65a40-d062-4cc6-9118-9b7ae6962110, partition
  event/2026-12/) written BEFORE this entry; store-of-record readback = key
  grep 1 / id grep 1 in namespaces/memoryfabric/event/2026-12/current.jsonl.
- Zero rows filed; no code touched. Sibling residue left unchanged (staged
  events.jsonl edit, DRIVER.md, uv.lock, both wave manifests). This fire's
  commit touches only .coding-hermes/dogfood-log.md; if the ff push is
  accepted it will also carry the wave's already-merged local commits
  69e2866/eedf6c4 (disclosed; those merges exist locally before this fire).

## Fire 2 of tick memory-fabric-dogfood-2026-12-01-19-49-20 — MFP-033/034 delta battery TAKEN (2026-12-01 ~20:07-20:24 EST, glm-5.3-flash)

Redelivery of the same tick label -> a real owed item existed: wave
19-43-53 had finished its merges (69e2866, eedf6c4), the tree was fully
clean with zero live workers, and the product delta vs the battery-graded
tip 9d738c2 is NON-EMPTY (scripts/sync_plugin_deploy.py +34,
tests +131, MFP-033/034). Sibling fire-6 (8206677) had declared that
coverage OWED. This fire is exactly that leg.

- Launch: first attempt hit 3x spawn timeouts on bunker-mvp (transient,
  disclosed here; no SKIPPED row since a retry succeeded). Retry launched
  agent=929d0ecd @ bunker-mvp, target-binding verdict=bound.
- Graded head 8206677b (records-only receipt commit, product tree ==
  eedf6c4); 28 evidence rows collected in 1 attempt.
- Verdict from the evidence ledger: ALL actionable cells green. tests
  pytest -x -q 529 passed in 41.05s (524 + MFP-033/034's new tests, no
  regression), lint ruff rc=0, fresh-install OK, ci-pass native PASS,
  chaos-resource/disconnect clean, no FAILs; compose lifecycle cells
  safety-gated off on the live host.
- The owed delta-coverage is CLOSED. Zero rows filed (battery green: both
  judge-activated fixes survive a fresh-machine battery, including the
  MFP-033 prune containment and MFP-034 write-lock paths they added tests
  for). Board rows MFP-033/034 were closed by the wave's tier-1 gate commit
  7d78efd, not by this lane.
- Perf (Step 2b): suite runtime 41s unchanged vs prior batteries; install
  leg not latency-sensitive; no user-noticeable slowdown → no PERF row,
  same reasoning as fire 1 of this tick.
- Durable evidence+logs:
  ~/.hermes/qa/evidence/memory-fabric/qa-20261201T202343Z (evidence sha
  4aef66ee72ac81da..., 28 rows; cite this, not the /tmp collect path).
- Memory leg: DuckBrain key
  /dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-19-49-20-fire2
  (namespace memoryfabric, id dce0e04f-f3af-4c5d-957a-706f84651dc6,
  partition event/2026-12/) written BEFORE this entry; store-of-record
  readback = key grep 1 / id grep 1 in
  namespaces/memoryfabric/event/2026-12/current.jsonl.
- Commit provenance: HEAD 7d78efd re-read before append; this fire's commit
  touches only .coding-hermes/dogfood-log.md; the staged sibling events
  edit is left for the wave unchanged.

## Fire 3 of tick memory-fabric-dogfood-2026-12-01-19-49-20 — deploy-lag recurrence FILED as MFP-027-R2 (2026-12-01 15:40-15:45 EST / 20:40-20:45Z)

Redelivery of the same tick label. Previous fires of this label: fire 1
(perf + first walk), fire 2 (owed MFP-033/034 delta battery, all green).
Board reads 43 rows / 43 unique ids / 0 duplicates; product tree unchanged
since fire 2's graded battery (board-only commits 7d78efd/6dd9847).

What this fire DID find, by walking the product the way a user does (the
README-installed deployed copy at ~/.hermes/plugins/memory-fabric):

- Deploy copy re-drifted: of 13 memory_fabric modules + plugin.yaml, only
  cli.py differs from repo HEAD 6dd9847 (deployed sha256 87862b79 vs repo
  6e84cb28; all 12 other modules + plugin.yaml byte-equal).
- Provenance: the deployed cli.py blob 45c78a5558 matches exactly one repo
  tree - 1f89fa5 (11:23 EST, MFP-025) - and no later commit. The last full
  deploy refresh was MFP-027's post-merge sync_plugin_deploy --apply at
  43380ea (11:40 EST). Merges that changed cli.py since: 8b5861c (MFP-028
  concurrent config set lock, 13:35) and 2aa690c (MFP-034 _write_lock
  failure paths, 15:05, merged eedf6c4). So the served copy still has the
  concurrent config-set dropped-keys race and the inconsistent os.open
  failure contract those rows fixed. No close note for MFP-028/030..034
  discloses a refresh (grep board+events: 0 refresh mentions after
  MFP-027). Same class as MFP-027 filed twice today.
- Filed MFP-027-R2 (pending, P3, foreman-side refresh deliverable per the
  MFP-021/027 post-merge convention). Minted via board_next_id.py --recur
  MFP-027; validate RESULT OK (44 warnings, all pre-existing on MFH rows);
  census after append 43/43/0, ids all satisfy ^[A-Z][A-Z0-9]+(-[A-Z0-9]+)+$.
  events.jsonl task_created id 105.
- Per (Step 2b): no new perf leg - cli.py's user-visible latency is
  unchanged since fire 1's measurement (~2.5-4.7s status reads,
  interpreter-startup dominated); the two missing fixes are not latency
  fixes. No PERF row.
- Install leg: no new battery owed - fire 2 already took the delta battery
  for the product tree at eedf6c4 == current product tree (529 passed,
  fresh-install OK, evidence ~/.hermes/qa/evidence/memory-fabric/
  qa-20261201T202343Z).
- Memory leg: DuckBrain key
  /dogfood/2026-12-01/memory-fabric-dogfood-2026-12-01-19-49-20-fire3
  (namespace memoryfabric, id 9d81a256-e21f-4575-9b76-37c7fcb614a0,
  partition event/2026-12/); store-of-record readback = key grep 1 /
  id grep 1 in ~/duckbrain/namespaces/memoryfabric/event/2026-12/current.jsonl.
- This fire's commit touches only .coding-hermes/board/{tasks,events}.jsonl
  and .coding-hermes/dogfood-log.md; sibling residue (staged events edit
  superseded by this event append, DRIVER.md, uv.lock, wave manifests)
  unchanged.

## Fire 1 of tick memory-fabric-dogfood-2026-12-02-04-04-14 — tag-arrival CLI contract bug + docs gap FILED as MFP-036/MFP-037 (2026-12-02 04:04-05:10Z)

Board read before work: 44 rows / 44 unique ids / 0 duplicates; 3 pending
(MFH-005/006/008, all duckbrain-owned), 2 blocked, 39 complete. The product
tree moved during this fire (7331bb8 -> 01fc11d -> ef19d94 -> eff63eb) from
a live MFP-035 wave; no closed row was re-opened or re-filed.

What this fire DID find by using the README-installed deployed plugin copy
(scripts/sync_plugin_deploy.py at eff63eb: status ok, unequal=[]):

- MFP-036 (bug, P2): `hermes memory-fabric --config-root <tmp>
  --memory-tags project status` and `--memory-tags =x status` raise an
  uncaught CliRefusal traceback from deployed cli.py:1072/1076 and exit 1;
  README's CLI contract says one JSON object and exit 2. The bare form
  `hermes memory-fabric --memory-tags project=dogfood-probe` prints blank
  lines then `Error: Gateway did not answer session.create` (exit 2), while
  `.venv/bin/python -m memory_fabric.cli --memory-tags project=dogfood-probe`
  returns nonce JSON exit 0 — the flag works; the hermes dispatch/refusal
  path does not. Happy path with `,mode=foreman,grade=declared status` works.
  Evidence: .coding-hermes/evidence/MFP-036/cli-refusal.txt.
- MFP-037 (task, P3): MFP-035's four-layer tag arrival has no user docs.
  `grep -RInE "memory-tags|tag.?arrival|pending.nonce|[.]memory-fabric[.]tags"
  README.md docs` matches only docs/evidence/MFP-035/battery.log; docs/ has
  no tag-arrival page. Help names the flag but not layers A-D, precedence,
  declaration format/path, TTL, or consumption. Evidence:
  .coding-hermes/evidence/MFP-037/docs-gap.txt.
- IDs minted by board_next_id.py MFP --count 2; boardctl create appended both;
  validate RESULT OK (46 rows / 46 unique / 0 duplicates; 43 pre-existing
  warnings on legacy MFH/MFP rows); events.jsonl task_created events present
  for MFP-036/MFP-037 (117 events total after append).

Install leg (not a silent pass): the prior battery graded eedf6c4 and was
stale — product diff at launch was 7 files / +1045 lines (MFP-035 tag arrival
plus MFP-018 fixes). Ran a fresh battery: agent=8feee845 @ bunker-mvp,
graded head 01fc11d59907e5aec46d1016e6676fc86e141921, 28 evidence rows,
tests 556 passed in 42.31s, lint ruff rc=0, fresh-install OK, ci-pass native
PASS, chaos-resource PASS, chaos-disconnect INFO (no network dep),
docker/compose/ui/upgrade N/A, zero FAIL. Teardown: agent gone from bunker
list, key absent. Evidence dir qa-20261202T044317Z (sha256
ead57f07f869ec0af38c2d6265b252686410a7ec10460e7715ac268a058b117e), logs
kept outside the checkout. Boundary: after the graded tip the sibling wave
landed source delta ef19d94 (tag_arrival.py +24, tests +56) and 8f8247a
(tag_arrival.py +2/-1, tests +34); that delta is NOT covered by this
battery and remains unverified here. The MFP-036 repro was re-run after
8f8247a against the repo HEAD: it still raises the same CliRefusal
traceback, exit 1.

Perf (Step 2b): `hermes memory-fabric --fabric-profile coding status` warm
mean 3.113s (min 2.888, max 3.475, 8 runs, loadavg 13.92/16 cores); direct
`.venv/bin/python -m memory_fabric.cli --fabric-profile coding status` mean
152.0ms (20.5x faster). The gap is the Hermes launcher entrypoint, not a
plugin hot path; prior fire measured the same interpreter-startup cost, so
no PERF row was filed. Cold was not separately measurable without a fresh
HOME, which would measure setup rather than the operation.

- Memory leg: DuckBrain key
  /dogfood/2026-12-02/memory-fabric-dogfood-2026-12-02-04-04-14
  (namespace memoryfabric, id 53a77e81-ce49-4260-861f-f748c3ab28ff,
  partition event/2026-12/); store-of-record readback = key grep 1 / id 1
  in ~/duckbrain/namespaces/memoryfabric/event/2026-12/current.jsonl.
- Board files were swept into the sibling's 8f8247a commit before this
  fire's own commit (it staged board/{tasks,events}.jsonl alongside its code
  change; the commit message does not mention them). Verified HEAD's tree
  still carries both rows and both task_created events. This fire's own
  commit is based on 8f8247a and touches only .coding-hermes/dogfood-log.md
  and .coding-hermes/evidence/MFP-036|MFP-037; the pre-existing
  docs/evidence/MFP-018/container_gate.log worktree change is left alone.

## Fire 2 of tick memory-fabric-dogfood-2026-12-02-04-04-14 — reconciliation stand-down, NO second product walk, NO new rows (2026-12-02 05:30-05:55Z)

Dispatch census: 2 history=0 agent.turn_context deliveries carry this tick
label (23:04:27Z fire 1, model deepseek-flash; 05:30:29Z fire 2, model
~z-ai/glm-latest), both in session a8998e67 — no foreign concurrent owner;
fire 2 is a refire of the same tick in the same session. Per the duplicate-
delivery rule, fire 1's completed walk stands; only reconciliation arms were
spent (probes below), and MFP-036/037 stay untouched pending rows for the
foreman.

Why no second walk: product delta since fire 1's boundary tip is EMPTY.
`git diff --name-only 8f8247a..HEAD` = records only (.coding-hermes/{board,
dogfood-log,evidence}, .gitreins/config.yaml, docs/evidence/MFP-018/
container_gate.log); `git diff --stat 8f8247a..HEAD -- memory_fabric tests
plugin.yaml pyproject.toml` is empty. Fire 1's named unverified arm (battery
graded 01fc11d, delta ef19d94+8f8247a unverified) is CLOSED by the sibling
wave's own evidence commit 07130ef: the committed
docs/evidence/MFP-018/container_gate.log blob (read at HEAD, not the commit
subject) shows the docker container gate at the AC5 blank-marker tip = last
product commit 8f8247a with 559 passed + section-3 battery 8 passed and
CONTAINER_GATE_EXIT_STATUS=0. Fresh-install coverage therefore exists for
the exact tree that is HEAD's product tip; no SKIPPED-install-bunker row —
this tick's install leg is fire 1's same-tick battery (agent 8feee845 @
bunker-mvp, graded 01fc11d, tests 556 passed, zero FAIL) plus that gate.

MFP-036 liveness re-proved at HEAD d5bae94 (not assumed stale): deploy copy
verified byte-equal first (scripts/sync_plugin_deploy.py verify: 16/16 same,
status ok, unequal=[]), then `hermes memory-fabric --config-root <scratch>
--memory-tags project status` exits 1 with the same uncaught CliRefusal
traceback at deployed cli.py:1072 — row is live, dispatch-safe.

Real-use probes fire 2 added (README CLI section, scratch config root,
read-only + isolated writes): `config show` returns ok/exit 0 with the
missing-profile setup_hint on a bare DIR; `receipt` returns typed
NO_RECEIPT_SOURCE exit 1 exactly as README documents; `config set base_url`
writes the documented DIR/settings.json store (README line 76) and the value
is visible in a follow-up config show; `config set layer.L2-project.ceiling`
on the profile-less root refuses with typed CONFIG_NOT_FOUND + cp-template
hint — coherent with the two-store design, so no row filed for any of them.
Board sanity: 46 rows / 46 unique ids / 0 duplicates, all parse clean.

Perf 2b at d5bae94 (operation = the MFP-036 refusal probe and the status
happy path): launcher `hermes memory-fabric … --memory-tags project status`
wall 2.81/2.85/2.95 s (rc=1, bug live); direct `.venv/bin/python -m
memory_fabric.cli --config-root <scratch> --fabric-profile coding status`
warm 0.09/0.10/0.10 s (rc=0), cold-with-fresh-PYTHONPYCACHEPREFIX 0.68 s.
Launcher overhead ≈ 30x is the hermes entrypoint wrapper (sh → python -I -c
bootstrap imports the agent stack), not a plugin hot path — same verdict as
fire 1's 3.11 s / 152 ms measurement; no PERF row because the fix is not in
this repo and a row the foreman cannot deliver would be noise.

Residual disclosed: 12 commits are local-only (HEAD d5bae94 vs origin/main
f78674b, `git rev-list --left-right --count` = 12/0), including fire 1's
record commit 4f34cc5 and the sibling wave's MFP-035 fixes+gates. A sibling
foreman is LIVE on this checkout right now (it rewrote MFP-037's ACs and
landed d5bae94 mid-fire), so this lane does NOT push per isolation
discipline; the strand-push cron is the closer for fire 1's records.

- Memory leg: DuckBrain key /dogfood/2026-12-02/
  memory-fabric-dogfood-2026-12-02-04-04-14/fire-2 (namespace memoryfabric,
  id ca1bbc45-e762-4607-a603-97601e117aac, partition event/2026-12/);
  store-of-record readback = key grep 1 / id grep 1 in
  ~/duckbrain/namespaces/memoryfabric/event/2026-12/current.jsonl.

POSTSCRIPT (supersedes the residual paragraph above, whose 12/0 count was
true at its own tip): mid-fire the sibling foreman pushed origin/main to
d5bae94 — fire 1's record commit 4f34cc5 and the whole MFP-035 wave are now
ON origin (verified by ancestry at the fetched remote). This lane then
fast-forwarded the remaining 3 commits (sibling chores 4060cbb/625d996 +
this fire's receipt 4e8120f) with `git push origin main`: d5bae94..4e8120f,
post-push fetch parity 0/0, 4e8120f an ancestor of origin/main. The
strand-push cron is not needed for this tick.

## Fire 3 of tick memory-fabric-dogfood-2026-12-02-04-04-14 — new-delta arm: root-registry fix verified in real use, NO rows (2026-12-02 06:46-07:0xZ)

Dispatch census at `agent.turn_context` (one session a8998e67): six
deliveries carry this tick label — 23:04:27Z (fire 1), 00:07:16Z local,
00:25:29Z (fire 2), 01:10:40Z, 01:22:46Z, 01:41:40Z (this fire). Fire 2's
entry named 2 of the 3 deliveries that existed at its own tip: the
05:07Z (00:07:16Z local) delivery went unrecorded, so its ordinal
under-counted. No foreign owner (all six in one session); this fire adds
its own receipt and edits no prior entry.

Board first (workdir `/home/kara/.hermes/stand-in/dogfood/memory-fabric`
is empty; canonical product workdir from the sibling lane rows is
`/home/kara/memory-fabric-plugin`): 46 rows / 46 unique ids, 7 open —
MFP-017 + MFH-001 blocked, MFH-005/006/008, MFP-036, MFP-037 pending.
MFP-036/037 are fire 1's rows and stay untouched. Zero new rows: the one
product delta since fire 2's boundary works.

Delta: `git diff --stat 4e8120f..HEAD` = 2ab119b (`memory_fabric/
tag_arrival.py` +6/-1, `tests/test_mfp035_tag_layers.py` +28) and
bf182d1 (`docs/evidence/MFP-018/container_gate.log` only). Everything
else records-only.

Real-use arm — layer A cwd grading, the one documented-behavior surface
no prior fire of this tick drove (fires 1-2 drove the CLI: status /
config / receipt / --memory-tags refusal). Parity first:
`scripts/sync_plugin_deploy.py` status ok, 0 unequal; tag_arrival.py
sha256 bb29f898 in both repo and `~/.hermes/plugins/memory-fabric`.
Fixture registry `{workdir:"/"}` + a deeper row, driven through
`tag_arrival.resolve_init_tags`:
- scratch/proj-b/sub -> `project=root-proj` source=cwd_lookup (the
  `//`-prefix bug 2ab119b fixed is gone)
- scratch/proj-a/src -> `proj-a` (deeper entry still wins)
- exact proj-a -> `proj-a`; cwd `/` -> `root-proj`
- supplied session_tags project + root entry -> `explicit` (session_tags
  outranks layer A)
- no root row + unrelated cwd -> `tags=null`, source=none (fail-closed)
So MFP-035 AC1's longest-prefix contract holds in real use at bf182d1.
Evidence `.coding-hermes/evidence/dogfood-2026-12-02-04-04-14-fire3/
probe-root-registry.log`.

MFP-036 liveness re-proved at bf182d1 rather than assumed: both
`--memory-tags project status` and `--memory-tags =x status` still raise
the uncaught CliRefusal traceback (deployed cli.py:1072 / :1076) and no
`pending-tags/` dir is created, so the row's no-pending-file clause also
holds. Row stays pending, dispatch-safe, not re-filed.

Perf (Step 2b; loadavg 9.35/16 cores): direct `.venv/bin/python -m
memory_fabric.cli status` warm mean 0.130 s (min 0.119, max 0.143,
5 runs), cold with fresh PYTHONPYCACHEPREFIX + fresh config 0.484 s;
`--memory-tags` nonce path warm 0.095 s (short-circuits before config
load); launcher `hermes memory-fabric … status` 3.071 s / 2.949 s. The
~23x gap is the Hermes bootstrap outside this repo — same verdict as
fires 1-2, so no PERF row (one the foreman cannot deliver is noise).
Evidence `.../perf.log`.

Concurrency disclosed: a sibling foreman is LIVE on this checkout —
board rewritten 06:10:55Z (MFP-035 re-judged rebind) and commits
2ab119b (06:30:28Z) / bf182d1 (06:42:55Z) landed mid-tick. This lane
touched no code and staged no board file; the records commit is
path-limited to `.coding-hermes/dogfood-log.md` and the new evidence dir.

Install leg: not a silent pass, and no second battery relaunched — this
tick's fire-1 battery (agent 8feee845 @ bunker-mvp, graded 01fc11d, 556
passed, zero FAIL) plus the committed container gate for the exact
root-prefix tip (bf182d1: 560 passed + section-3 battery 8/8,
CONTAINER_GATE_EXIT_STATUS=0) already cover the graded tree. No
SKIPPED-install-bunker row.

- Memory leg: DuckBrain key `/dogfood/2026-12-02/
  memory-fabric-dogfood-2026-12-02-04-04-14/fire-3` (namespace
  memoryfabric, id 9e5c0783-ec7f-44c5-9cb3-bd9c04d9eeca, partition
  event/2026-12/); store-of-record readback = id grep 1 in
  ~/duckbrain/namespaces/memoryfabric/event/2026-12/current.jsonl.

## Fire 1 of tick memory-fabric-dogfood-2026-12-02-11-26-56 — real scoped session on live :3000: recall dead outside the pilot grant, prd layer 500; 2 rows (2026-12-02 11:26-12:4xZ)

Board first (stand-in workdir `/home/kara/.hermes/stand-in/dogfood/memory-fabric`
is empty; canonical product workdir `/home/kara/memory-fabric-plugin` per the
sibling rows): 50 rows / 50 unique ids before this fire, 7 open (MFP-017 +
MFH-001 blocked; MFH-005/006/008, MFP-036/037, RELEASE-002/003 pending;
RELEASE-001/004 blocked). No row covered either defect below.

Dispatch census: exactly ONE `agent.turn_context` history=0 delivery carries
this tick label (session 6e368d53-c80a-40f6-b35a-8217bdc1a060, model
deepseek-flash, platform api_server) — first fire of this tick, no foreign
concurrent owner.

Delta: the product tree is unchanged since fire 3's boundary tip — `git diff
--name-only bf182d1..HEAD -- memory_fabric tests README.md docs pyproject.toml
plugin.yaml` = 0 files; the two intervening commits are board-only (942722b
MFP-035 close, 9dd78e4 RELEASE blockers). Deploy parity 16/16 same
(`scripts/sync_plugin_deploy.py` status ok, unequal=[]); daemon :3000 healthy.
So this fire drove the SAME product tree with user arms no earlier fire used.

Real-use arms (provider API = exactly what the Hermes host calls; probes are
scratch scripts outside the repo, no repo edit):
1. Live session as-is (`fabric_status` in this very session): scoped=false,
   grade=unknown, mounts=[], reason "no session tags supplied (fail-closed:
   tags are never inferred)" — correct fail-closed behavior, but it means a
   fresh install recalls nothing until tags are relayed (the tag docs gap is
   MFP-037; not re-filed).
2. Supplying only `project` still grades unscoped: "identity grade '' is not
   declared/verified". A complete identity needs grade + chat_id + thread_id +
   project — all undocumented (MFP-037, not re-filed).
3. Complete tags with `project=memory-fabric-foreman`: scoped=true, then the
   first T0 `apply_mounts` returns HTTP 403 "token 'fabric-pilot-writer' has
   no grant for namespace 'memory-fabric-foreman'"; both mounts unapplied,
   mounted=0, prefetch 0 chars — ZERO recall. The live auth store grants that
   key namespace `fabric-pilot` only (76 keys; none grants a real project
   namespace) and README/docs carry no mint/grant instruction (0 hits for
   `--fabric-writer` / `--namespace`). NEW ROW **MFH-009** (P1).
4. Complete tags with `project=fabric-pilot` (the token's only grant): recall
   WORKS — mount 1 (recent-5) applied, 5 records / 519 chars, prefetch 632
   chars; mount 2 (prd-on-load, take `kind:prd`) fails HTTP 500 "Invalid
   input: Invalid option: expected one of person|event|concept|message|
   config|r..." so half the shipped default layer set never delivers in any
   namespace. NEW ROW **MFH-010**.

Perf (Step 2b; headline = session-start recall = `provider.initialize` with T0
mounts against live loopback :3000): cold first-ever 0.514 s; warm 0.122 s
mean (min 0.090 / max 0.183, n=3, first battery) and 0.021 s mean (min 0.019 /
max 0.024, n=3, second battery); `prefetch` (local tail) 0.0 s. Nothing a user
would feel → no PERF row (the ~3 s Hermes launcher wrapper lives outside this
repo; same verdict as fires 1-3). Evidence `.../perf.log`.

Install leg — RUN, not a silent pass and not a re-used prior run:
`bunker-qa.sh resolve` → product root (verdict=bound); `bunker-qa.sh launch
/home/kara/memory-fabric-plugin --keep` spawned agent 31b44b22 @ bunker-mvp
and collected 24 rows: fresh-install OK, lint OK (ruff rc=0), tests OK
(pytest -x -q rc=0), ci-pass OK (native suite; act=skip, no workflow),
chaos-resource PASS (3 GiB cap), chaos-disconnect INFO (no network dep),
chaos-errorpath INFO (no start command — this is a plugin, no daemon
entrypoint), docker-deploy + chaos-shutdown SKIPPED by the live-host safety
gate, upgrade/ui-probe/docker_build N/A. Durable evidence
`~/.hermes/qa/evidence/memory-fabric/qa-20261202T123426Z` (28 rows,
sha256 3840e3eee9f605ef3cffad06074b71de794052eb57d29b80e2915ee01d143795).
No SKIPPED-install-bunker row: the leg ran and is green on every applicable
cell.

Rows: MFH-009 (P1 grant+docs blocker) and MFH-010 (prd-layer 500), both
pending; `boardctl validate` RESULT OK (43 pre-existing warnings, 0 new);
events 124/125 (`task_created`, actor foreman).

- Memory leg: DuckBrain key `/dogfood/2026-12-02/
  memory-fabric-dogfood-2026-12-02-11-26-56/fire-1` (namespace memoryfabric,
  id 53ac9aaf-4270-46c9-bd39-0861e72a1860, partition event/2026-12/);
  store-of-record readback = id grep 1 / key grep 1 in
  ~/duckbrain/namespaces/memoryfabric/event/2026-12/current.jsonl.

## Fire 2 of tick memory-fabric-dogfood-2026-12-02-11-26-56 — DELIVERY 2/2: duplicate delivery, product tree unchanged; records-only, 0 rows (2026-12-02 12:52-13:2xZ)

Board first (stand-in workdir `/home/kara/.hermes/stand-in/dogfood/memory-fabric`
is empty — no tasks.jsonl; canonical product workdir `/home/kara/memory-fabric-plugin`
per the sibling lanes. The five sibling rows still carry `repo_url`
`local:/home/kara/memory-fabric`, a path that does not exist; disclosed, no row:
the qa lane's 2026-12-02 battery ran and this lane's fire-1 ran against the real
workdir, so nothing user-visible breaks. Cross-checked the board for an existing
row covering it — none matched `repo_url|workdir|stand-in`). Committed blob
3f794e3b7674864f7a4351920661c10ae5dca6d8: 52 rows / 52 unique ids, 9 pending
(MFH-005/006/008/009/010, MFP-036/037, RELEASE-002/003), 4 blocked (MFH-001,
MFP-017, RELEASE-001/004). No pending row is this lane's to work; MFH-009/010
were filed by fire-1 and are the foreman's.

Dispatch census: `state.db` shows TWO distinct user-message stamps carrying this
tick label, both in session 6e368d53-c80a-40f6-b35a-8217bdc1a060 —
2026-12-02 11:27:13Z (delivery 1, the fire-1 walk) and 12:51:56Z (delivery 2,
this fire; `agent.log` `agent.turn_context` history=0 at 07:52:06 local =
12:52:06Z, model deepseek-flash, provider openrouter). One session id for both
stamps ⇒ no foreign concurrent owner. That `agent.log` window holds only the
second dispatch's turn_context line: the 11:27Z delivery left none there
(rotation/dispatch path), so it is flagged as undocumented in that surface
rather than inherited. Fire-1's "Dispatch census: exactly ONE" was true when
written and went stale the moment this delivery landed; tally corrected here,
fire-1's entry left byte-untouched.

Stand-down proofs (fetched origin/main; evidence
`.coding-hermes/evidence/dogfood-2026-12-02-11-26-56-fire2/census.log`):
- `git rev-list --left-right --count HEAD...origin/main` = 0 0.
- Product delta since the fire-1 boundary tip bf182d1 = ZERO files:
  `git diff --name-only bf182d1..HEAD -- memory_fabric tests README.md docs
  pyproject.toml plugin.yaml scripts` is empty. The intervening commits
  (0d067a0, 942722b, 9dd78e4, aa87d8a) touch only
  `.coding-hermes/{dogfood-log.md,board/*.jsonl,evidence/*}`.
- Board blob unchanged at all three points: `git hash-object
  .coding-hermes/board/tasks.jsonl` = HEAD: = origin/main: = 3f794e3b….
  MFH-009 and MFH-010 each present once (jq `select(.id=="…")` on the committed
  blob) with paired `task_created` events 124/125. `boardctl validate` at this
  exact blob was RESULT OK (43 pre-existing warnings, 0 new); reused because
  the remote blob is byte-identical — no second validate.
- Prior receipt: `.coding-hermes/dogfood-log.md` § "Fire 1 of tick …11-26-56"
  (committed 12:41Z) records the full product walk: live :3000 session recall
  works only under `project=fabric-pilot`; every real project namespace 403s on
  the first `apply_mounts` (row MFH-009, P1) and the `kind:prd` mount answers
  HTTP 500 (row MFH-010). Both rows pending; re-filing them would duplicate.

No new product arm was driven — fire-1 completed a fresh arm and named no open
clause, so this is the provenance check the skill prescribes, not a licence to
repeat the walk. Zero rows filed.

Perf (Step 2b): nothing new was used, so nothing new was timed; fire-1's
measured numbers stand and justify no PERF row — cold `provider.initialize`
0.514 s, warm mean 0.021 s (min 0.019 / max 0.024, n=4) against live loopback
:3000, `prefetch` 0.0 s; the ~3 s `hermes memory-fabric` launcher wrapper is
outside this repo. Evidence
`.coding-hermes/evidence/dogfood-2026-12-02-11-26-56-fire1/perf.log`.

Install leg: not re-run and not silent — fire-1's battery on this SAME tree
(agent 31b44b22 @ bunker-mvp: fresh-install OK, lint rc=0, pytest rc=0,
chaos-resource PASS at 3 GiB; durable evidence
`~/.hermes/qa/evidence/memory-fabric/qa-20261202T123426Z`, 28 rows, sha256
3840e3eee9f605ef3cffad06074b71de794052eb57d29b80e2915ee01d143795) already
covers the unchanged tip. No SKIPPED-install-bunker row: the leg ran and is
green on every applicable cell; relaunching would mint a second number for no
delta.

- Memory leg: DuckBrain key `/dogfood/2026-12-02/
  memory-fabric-dogfood-2026-12-02-11-26-56/fire-2` (namespace memoryfabric,
  id 1634d0d0-2c76-4370-a248-1bbfe8d657b1, partition event/2026-12/); recall
  with the namespace keyed explicitly returned count=1, and the store of record
  says key grep 1 / id grep 1 in
  `~/duckbrain/namespaces/memoryfabric/event/2026-12/current.jsonl` (line 50).

## Fire 3 of tick memory-fabric-dogfood-2026-12-02-11-26-56 — DELIVERY 3/3: duplicate delivery, no product delta, records-only, 0 rows (2026-12-02 13:29-13:4xZ)

Board first: the dispatch names `/home/kara/wojons/memory-fabric`, which does not
exist; the stand-in workdir `/home/kara/.hermes/stand-in/dogfood/memory-fabric` is
empty (no tasks.jsonl). Canonical product workdir resolved from the sibling lanes'
scheduler rows as `/home/kara/memory-fabric-plugin` (the five rows' `repo_url` still
carries the phantom `local:/home/kara/memory-fabric`, already disclosed in fire-2).
Committed blob `3f794e3b7674864f7a4351920661c10ae5dca6d8` byte-identical on disk, at
HEAD and at `origin/main`: 52 rows / 52 unique ids, 39 complete, 9 pending
(MFH-005/006/008/009/010, MFP-036/037, RELEASE-002/003), 4 blocked. No pending row is
this lane's work; MFH-009/010 were filed by fire-1 and belong to the foreman.

Dispatch census (evidence `.coding-hermes/evidence/dogfood-2026-12-02-11-26-56-fire3/census.log`):
`state.db` holds THREE distinct user-message stamps for this tick label, all in session
`6e368d53-c80a-40f6-b35a-8217bdc1a060` — 11:27:13Z (fire-1 walk), 12:51:56Z (fire-2
receipt), 13:29:24Z (this fire). One session id ⇒ no foreign concurrent owner. `agent.log`
`agent.turn_context` shows two history=0 turns for the label (07:52:06 local deepseek-flash,
08:29:30 local zai-org/GLM-5.3 @ openrouter); the 11:27Z delivery left none in that surface,
as fire-2 already recorded.

Stand-down proofs at the tip:
- `git rev-list --left-right --count HEAD...origin/main` = `0 0`; working tree clean.
- `git diff --name-only f3b9445..HEAD` = EMPTY — not one commit since fire-2's tip.
- Product delta `aa87d8a..HEAD` over the quoted allowlist
  (`memory_fabric tests README.md docs pyproject.toml plugin.yaml scripts`) = ZERO files.
- Board blob identical at all three points; MFH-009 and MFH-010 each present exactly once
  with one paired `task_created` event apiece. No `boardctl validate` re-run: the blob is
  byte-identical to the one fire-2 validated RESULT OK, so a second run would grade the
  same bytes.

Prior receipt: this log's § "Fire 1 of tick …11-26-56" records the live product walk —
scoped recall on :3000 works only under `project=fabric-pilot`; every real project namespace
403s on the first `apply_mounts` (MFH-009, P1) and the `kind:prd` mount answers HTTP 500
(MFH-010, P2). Both fresh, both the foreman's.

No new arm was driven: fire-1 completed a real user workflow on an unchanged tree and left
no open clause, so this is the provenance check the skill prescribes for a repeated
delivery, not a licence to repeat the walk or a reason to spend on unrelated pending rows.

Perf (Step 2b): nothing new was used, so nothing new was timed. Fire-1's measured numbers
stand and justify no PERF row — cold `provider.initialize` 0.514 s, warm mean 0.021 s
(min 0.019 / max 0.024, n=4) on live loopback :3000, `prefetch` 0.0 s; the ~3 s
`hermes memory-fabric` launcher wrapper is outside this repo.

Install leg: not re-run and not a silent pass. Fire-1's battery covers this exact tree
(agent 31b44b22 @ bunker-mvp: fresh-install OK, lint rc=0, pytest rc=0, chaos-resource PASS
at 3 GiB; durable evidence `~/.hermes/qa/evidence/memory-fabric/qa-20261202T123426Z`, 28
rows, sha256 3840e3eee9f605ef3cffad06074b71de794052eb57d29b80e2915ee01d143795). No
SKIPPED-install-bunker row: the leg ran, it is green on every applicable cell, and the
product tree has not moved since.

- Memory leg: DuckBrain key `/dogfood/2026-12-02/memory-fabric-dogfood-2026-12-02-11-26-56/fire-3`
  (namespace memoryfabric); read back below after the write.

## Fire 4 of tick memory-fabric-dogfood-2026-12-02-11-26-56 — DELIVERY 4/4: duplicate delivery, product delta 0, records-only, 0 rows (2026-12-02 13:5xZ)

Board first: the dispatch names `/home/kara/wojons/memory-fabric`, which does not exist; the
stand-in workdir `/home/kara/.hermes/stand-in/dogfood/memory-fabric` is empty (no tasks.jsonl).
Canonical product workdir resolved, as in fires 2 and 3, from the sibling lanes' scheduler rows
to `/home/kara/memory-fabric-plugin` (their `repo_url` still carries the phantom
`local:/home/kara/memory-fabric` — first disclosed in fire 2, unchanged). The scheduler row for
this lane reads `enabled=true`, `disabled_at` empty, `disabled_by` empty: not parked, so the
records path stays open.

Committed blob `3f794e3b7674864f7a4351920661c10ae5dca6d8` byte-identical at HEAD and at
`origin/main`: 52 rows / 52 unique ids, 39 complete, 9 pending (MFH-005/006/008/009/010,
MFP-036/037, RELEASE-002/003), 4 blocked (MFH-001, MFP-017, RELEASE-001/004). MFH-009 and
MFH-010 each present exactly once. No pending row is this lane's work — MFH-009/010 were filed
by fire 1 and belong to the foreman.

**Live sibling on the working tree (new since fire 3):** another lane (PM stand-in, by its
`updated_at` stamps) spliced the board in place while this fire ran — `M
.coding-hermes/board/tasks.jsonl` plus `.bak-splice-20261202T084535` and
`.bak-splice-20261202T084846`; the disk blob moved `3f794e3` → `592e52d` → `7ad1287` across this
fire. The splice rewrote acceptance criteria on RELEASE-002 (AC1-AC6 commands), RELEASE-004,
MFH-009 and MFH-010, added a `blocked_reason` to RELEASE-001 and MFH-001, and bumped
`updated_at` to 13:45-13:46Z. Census is unchanged (52/52 unique, 39/9/4) and a read-only
`boardctl -C .coding-hermes/board validate` on the spliced disk board answers `RESULT: OK (43
warning(s))` — same warning count as the committed blob, so the splice adds no lint debt and
blocks no commit. That edit is not this lane's: it is left uncommitted and untouched, and this
fire commits only its own log + evidence paths.

Dispatch census (evidence `.coding-hermes/evidence/dogfood-2026-12-02-11-26-56-fire4/census.log`):
`state.db` holds FOUR distinct user-message stamps for this tick label, all in session
`6e368d53-c80a-40f6-b35a-8217bdc1a060` — 11:27:13Z (fire 1 walk), 12:51:56Z (fire 2), 13:29:24Z
(fire 3), 13:41:10Z (this fire). One session id across all four ⇒ no foreign concurrent owner.

Stand-down proofs at the tip:
- `git rev-list --left-right --count HEAD...origin/main` = `0 0`; HEAD = origin/main =
  `1bc8a90e5bf2ce004baaff511a1d10657c6f7936`.
- Only one commit since fire 3's tip f3b9445: `1bc8a90` — fire 3's own receipt.
- Product delta `bf182d1..HEAD` over the quoted allowlist
  (`memory_fabric tests README.md docs pyproject.toml plugin.yaml scripts`) = ZERO files
  (`PRODUCT_DELTA_FILES=0`). The allowlist is the claim; harness/records paths are outside it.
- Board blob identical at HEAD and origin/main; MFH-009/010 present once each.

Prior receipt: this log's § "Fire 1 of tick …11-26-56" records the live product walk — scoped
recall on :3000 works only under `project=fabric-pilot`; every real project namespace 403s on
the first `apply_mounts` (MFH-009, P1) and the `kind:prd` mount answers HTTP 500 (MFH-010, P2).
Both rows are still pending; re-filing them would duplicate. Fire 3's records-only receipt did
not reset the arm state, so this delivery is the same provenance check.

No new product arm was driven: fire 1 completed a real user workflow on a tree whose product
paths have not moved since, and left no open clause.

Perf (Step 2b): nothing new was used, so nothing new was timed. Fire 1's measured numbers stand
and justify no PERF row — cold `provider.initialize` 0.514 s, warm mean 0.021 s (min 0.019 /
max 0.024, n=4) against live loopback :3000, `prefetch` 0.0 s; the ~3 s `hermes memory-fabric`
launcher wrapper is outside this repo.

Install leg: not re-run and not a silent pass. Fire 1's battery covers this exact tree (agent
31b44b22 @ bunker-mvp: fresh-install OK, lint rc=0, pytest rc=0, chaos-resource PASS at 3 GiB;
durable evidence `~/.hermes/qa/evidence/memory-fabric/qa-20261202T123426Z`, 28 rows, sha256
3840e3eee9f605ef3cffad06074b71de794052eb57d29b80e2915ee01d143795). No SKIPPED-install-bunker
row: the leg ran, it is green on every applicable cell, and the product tree has not moved since.

- Memory leg: DuckBrain key `/dogfood/2026-12-02/memory-fabric-dogfood-2026-12-02-11-26-56/fire-4`
  (namespace memoryfabric); read back below after the write.

- Memory leg readback: id b924af55-42d9-4632-b2ff-823c37214813, partition event/2026-12/; store of record `~/duckbrain/namespaces/memoryfabric/event/2026-12/current.jsonl` carries key grep 1 (exact `/dogfood/2026-12-02/memory-fabric-dogfood-2026-12-02-11-26-56/fire-4` line present) and id grep 1. (Observation, not a row: the DuckBrain `remember` tool rejects a non-email `author` with "Memory validation failed: Invalid email address" — expected an identity string, wants an email.)
## Fire 1 of tick memory-fabric-dogfood-2026-12-02-18-09-57 — FRESH tick (new label): real-use arm in a live scheduler lane session; lane-wake tagging dead-ends, filed MFH-011 (2026-12-02 18:10-19:05Z)

Board first: the dispatch names `/home/kara/wojons/memory-fabric`, which does not exist;
the stand-in workdir `/home/kara/.hermes/stand-in/dogfood/memory-fabric` is empty (no
tasks.jsonl). Canonical workdir resolved from the sibling lanes' scheduler rows to
`/home/kara/memory-fabric-plugin` (their `repo_url` still carries the phantom
`local:/home/kara/memory-fabric` — first disclosed in fire 2 of tick 11-26-56). The
scheduler row for this lane reads `enabled=true`, `disabled_at` empty, `disabled_by`
empty: not parked, so the records path stays open.

Tick identity: this label has ONE `agent.turn_context` line (history=0, 18:10:08Z,
session `e38c67b1-4fb8-41a3-9bfc-9bfc7e6f64bd`, deepseek-flash @ openrouter, api_server)
and ZERO prior entries in this log — a fresh tick, not a duplicate delivery of
`…11-26-56`. Census: `.coding-hermes/evidence/dogfood-2026-12-02-18-09-57-fire1/census.log`.

Tree: HEAD = origin/main = `23da228eb63fecda1d83d3bfeb7ed78cdfefe680`, parity `0 0`, clean
working tree. Three commits since the prior tick's measured tip `1bc8a90` — `4b860d7`
(dogfood receipt), `a97dd19` and `23da228` (both `board(PM)` record/edit commits). Product
delta over the quoted allowlist (`memory_fabric tests README.md docs pyproject.toml
plugin.yaml scripts`) = **0 files** (`PRODUCT_DELTA_FILES=0`); the allowlist is the claim.
Board at filing: 52 rows / 52 unique ids / 39 complete / 9 pending / 4 blocked, matching
prior fires; no pending row is this lane's work.

## The arm: real use of the product in the session it was shipped for

A new tick gets a fresh surface; this one is the product's own reason to exist — a live
agent session inside a scheduler-spawned lane. I did not read tests to decide anything;
I used the verbs the plugin injects into this session:

- `fabric_status` → `{"scoped":false,"grade":"unknown","mounts":[],"unscoped_reason":
  "no session tags supplied (fail-closed: tags are never inferred)"}`.
- `fabric_mount(layer_id=L2-project, uri=fabric://memory-fabric/prd)` → `{"status":
  "refused","error":"session is unscoped — mounts refused (fail-closed)"}` — the refusal
  names no remediation (no declaration file, no env var, no config key).
- `hermes memory-fabric status` (documented CLI, cold+warm, three consecutive runs):
  WALL 3.39 s / 3.79 s / 3.05 s, RSS ≈151 MB each, `available:true`, `api_key_set:true`,
  `initialized:false` (status never probes the wire).

Three mechanisms measured, each with a file:line or a population count:

1. The gateway relay emits `session_tags` ONLY when chat_id AND thread_id both exist
   (`~/.hermes/hermes-agent/agent/agent_init_memory_provider.py:155-162`). Population:
   `sessions where source='api_server'` = **197280**, of which **197280** have
   NULL/empty `thread_id` (tagged_capable = 0); scheduler tick sessions
   (`title like '[Scheduler tick%'`) = **3879**, of which **3879** have no thread_id.
   This session's own row: chat_id set, chat_type `dm`, thread_id NULL.
2. The `project` key is a cwd git-root basename (`agent_init_memory_provider.py:163-182`)
   and is applied only once `session_tags` already exists — never from the lane's
   scheduler project row. This lane's target workdir does not exist and its stand-in dir
   is not a git tree, so even a thread_id fix would grade with an empty project.
3. The scheduler-side producer covers ONLY custom-command lanes — the env append sits in
   the `if project.Command != ""` branch (`coding-herms-scheduler/internal/scheduler/
   spawn.go:1743-1745`), and the `else` gateway-prompt branch emits nothing. Worse, the
   variable has **zero consumers**: `grep -rn MEMORY_FABRIC_TAGS` returns 0 hits in the
   plugin repo, the deployed plugin dir, all of `~/.hermes/plugins`, and
   `~/.hermes/hermes-agent`.

Net: gateway chat sessions that carry a topic thread can scope; every fleet **prompt
lane** cannot. MFP-020 and SCHED-TAG-001 deliver a server-side binding row and zero
mounted memory — the lane pays the write and recalls nothing. This contradicts the
shipped usage skill's current-tense claim (`~/.hermes/skills/memory-fabric/SKILL.md:61`)
that lane-wake tagging is LANDED and that the flip is verifiable as `scoped + mount rows`.

Server-side readback is blocked and disclosed as unverified: `GET
/api/fabric/v1/binding?session_id=…` answers `403 — token 'fabric-pilot-writer' has no
grant for namespace 'fabric'`, so this tick's binding row (if written) could not be
read. That corroborates MFH-009 (pending) rather than duplicating it.

## Filed

**MFH-011** (P1, chore, complexity 4) — lane-wake tagging never reaches prompt lanes,
with five runnable ACs: AC1 re-runs the population census (equality, not a frozen
literal — the counters grow with new sessions); AC2 requires a fresh lane tick to report
`scoped=true` + `mounted>=1` with the project taken from the lane's project row; AC3 pins
producer/consumer parity (`grep -rn MEMORY_FABRIC_TAGS memory_fabric tests` must find a
parser — 0 today); AC4 pins a remediation hint in the unscoped refusal; AC5 pins the
api_server DM shape (chat_id, NULL thread_id) with a RED-proof against `23da228`.
`boardctl validate` on the target board after filing: `RESULT: OK (41 warning(s))` — a
read-only run on the committed-plus-appended bytes, no new lint debt attributed to this
row (the boarded warnings are pre-existing rows). No duplicate id.

## Perf (Step 2b)

Timed above. The headline CLI verb is ~3-3.8 s wall, but that floor is the `hermes`
launcher's own interpreter/plugin boot, not plugin code: the prior tick's in-process
measurement stands (provider.initialize cold 0.514 s, warm mean 0.021 s n=4, prefetch
0.0 s). Nothing a user would feel is attributable to this repo, so no PERF row and no
profiler run — filing one would devalue the real rows.

## Install leg

Not re-run and not a silent pass. The prior tick's bunker battery covers this exact tree
(agent `31b44b22` @ bunker-mvp: fresh-install OK, lint rc=0, pytest rc=0, chaos-resource
PASS at 3 GiB; durable evidence `~/.hermes/qa/evidence/memory-fabric/qa-20261202T123426Z`,
28 rows, sha256 `3840e3eee9f605ef3cffad06074b71de794052eb57d29b80e2915ee01d143795`), and
the product delta on this fire is zero. No SKIPPED-install-bunker row: the leg ran and
it is green on every applicable cell.

## Evidence

`.coding-hermes/evidence/dogfood-2026-12-02-18-09-57-fire1/` — `tag-probe.log` (verb
outputs, the three mechanisms with file:line, the counts, the 403 limitation, the perf
runs) and `census.log` (tick identity, parity, product delta, board counts).

- Memory leg: DuckBrain key `/dogfood/2026-12-02/memory-fabric-dogfood-2026-12-02-18-09-57/fire-1`
  (namespace memoryfabric) — read back below after the write.

- Memory leg readback (two-legged, both say one): `recall` with `namespace=memoryfabric` and
  the exact key returns count 1 / total 1, record id `028bbdb1-b5c3-4bf7-ba2c-768fc739887b`,
  partition `event/2026-12/`; the store of record
  `~/duckbrain/namespaces/memoryfabric/event/2026-12/current.jsonl` carries grep 1 for the
  exact key and grep 1 for the record id. (Observation, not a row: the `remember` tool
  rejects a non-email `author` — identity is expected as an email address.)
## Fire 2 of tick memory-fabric-dogfood-2026-12-02-18-09-57 — delivery 3 so far: duplicate delivery, zero product delta since fire 1's boundary; records-only stand-down, 0 rows (2026-12-02 19:2xZ)

Dispatch census: `state.db` (distinct `datetime(timestamp,'unixepoch')`, role=user, tick label
filtered) holds THREE distinct stamps for this tick label, all in session
`e38c67b1-4fb8-41a3-9bfc-9bfc7e6f64bd` — 18:10:04Z (fire 1's walk), 19:11:30Z (an unrecorded
delivery that landed 2.5 min after fire 1's last receipt commit and left no trace), 19:25:12Z
(this fire). `agent.log` turn_context cross-check agrees (13:10:08 / 14:11:34 / 14:25:16 local,
one session id across all three ⇒ no foreign concurrent owner). Ordinal reconciliation: fire 1's
entry covered delivery 1 only and named no total; the 19:11Z delivery arrived after fire 1's
closeout commits (c07e90d 19:05:47Z, 781e25e 19:08:57Z) with no log entry, so the next free
ENTRY ordinal is fire 2 while the delivery count reads 3 so far (total left open).

Stand-down proofs at the tip (all from fetched blobs, not prose):
- `git fetch origin` then `git status -sb`: HEAD = origin/main, `0 0` left-right parity.
- Zero commits since fire 1's boundary `781e25e` (`git rev-list --count 781e25e..HEAD` = 0);
  product-path delta over the allowlist `hermes_memory_fabric src tests pyproject.toml
  plugin.yaml` = ZERO files.
- Board hash triple equal — `git hash-object tasks.jsonl` = `git rev-parse HEAD:tasks.jsonl` =
  `git rev-parse origin/main:tasks.jsonl` = `123e0184c7008f117b810ffd9cd50d32e6409fe4` — so
  disk, local tip and remote tip hold the same board bytes; no row filed, closed or spliced
  since fire 1.
- Fire 1's records verified from committed blobs at origin/main: MFH-011 present exactly once in
  the committed board blob (53 rows: 39 complete, 10 pending, 4 blocked) and exactly once as its
  paired event in the committed events blob; evidence dir
  `.coding-hermes/evidence/dogfood-2026-12-02-18-09-57-fire1/` present with census.log +
  tag-probe.log; DuckBrain fire-1 key readback already proven in 781e25e.

Pending inventory attributed before standing down (rule 3 of the dispatch): the 10 pending rows
are MFH-005/006/008/009/010/011, MFP-036/037, RELEASE-002/003. MFH-009/010 were filed by fire 1
of the earlier label 11-26-56 and MFH-011 by fire 1 of THIS label; the rest predate this tick.
All route to the foreman/hardening contract (MFH-001) and the release rows to the owner gate
(RELEASE-001) — none is dogfood-lane work, and none newly appeared since fire 1.

Perf: no product delta and no fresh walk, so no headline re-timing is owed at this tip; fire 1's
observations stand unchanged at `781e25e`.

This fire files 0 rows and changes no code. Receipt: this entry only, pathspec commit.

## Fire 1 of tick memory-fabric-dogfood-2026-12-03-00-52-47 — first-ever real use of the monitoring watchdog: receipts leg reads the live ledger as 0 session-linked receipts, the audit costs 16-20s and misreports a healthy daemon under a tight timeout; 2 rows (2026-12-03 01:2x-01:3xZ)

NEW tick label. Dispatch census: `agent.log` `agent.turn_context` carries exactly ONE line for this
label (session 459a3368-c3f4-4d2a-955a-e76f4a3ad32b, 19:53:04 local, history=0) ⇒ delivery 1 of 1,
fire 1, no duplicate delivery and no foreign concurrent owner. `state.db` name-grep was not used as
the census source on this lane (session titles carry the label but the authority here is the
turn_context line).

Tested tree: `git archive HEAD` of the canonical product repo `/home/kara/memory-fabric-plugin`
(the `local:/home/kara/memory-fabric` path on this lane's scheduler row is a PHANTOM — it does not
exist on disk; the foreman row carries the live workdir, which is where the board and the dogfood log
actually live). HEAD `50544e0`, origin/main `50544e0`, left-right `0 0`.
Product-path delta since the prior tick boundary `781e25e` over `memory_fabric hermes_memory_fabric src
tests pyproject.toml plugin.yaml` = ZERO files; every commit in between is board/PM record-only.

## The arm: a documented surface no prior fire had ever touched

`docs/monitoring.md` ships a full user-facing CLI — the ossification watchdog — with a flag table, an
exit-code contract, stdout/stderr split and grep-able error markers. `grep -c -i watchdog
.coding-hermes/dogfood-log.md` printed **0**: sixteen prior fires had driven the CLI status/config/
receipt/--memory-tags surface, the deploy-parity script, live scoped sessions and the lane-tag arrival
path, and never once ran the health audit. Ran it from the clean HEAD export against the live daemon
(`/health` 200) with python3.12 (the repo's declared floor), the real receipts ledger, and the only
namespace the shipped token can read.

## Filed

- **MFP-038** (bug, P2) — the receipts leg reads the REAL DuckBrain ledger as zero session-linked
  receipts. The live ledger (`/home/kara/duckbrain/namespaces/.fabric-receipts/fabric-receipts.jsonl`,
  the file MFH-007 names) wraps each receipt in an envelope (`stored_at`, `receipt_key`,
  `observation_hash`, `idempotency_key`, `receipt{...}`), while `memory_fabric/monitoring.py:484`
  reads `receipt.get("session_id")` off the row. Measured: 34 receipts counted, `sessions_with_receipts
  = 0`, `unreceipted_session_count = 0`, `receipt_gap_count = 0` — the two alarms that exist to catch
  "a session changed mounts and was never receipted" are structurally pinned at the healthy value.
  GREEN control on the identical 34 rows with `receipt{}` hoisted: `sessions_with_receipts = 30`.
  `tests/test_monitoring.py` holds 40 tests and stays green because every one of them feeds bare
  receipt dicts through an injected opener; nothing outside `test_mfh002_receipt_schema.py` mentions
  the ledger envelope. Green suite, blind real use.
- **MFP-039** (bug, P3) — on a healthy quiet namespace the audit cannot answer the question. The
  `/changes` feed is a long-lived SSE that emits one `duckbrain.ready.v1` frame plus heartbeats and
  never closes; its first frame took 5.54-7.72s (TTFB) on this host, and the read loop
  (`scripts/memory_fabric_watchdog.py:207-262`) ends only at `--limit` or a socket read timeout, so the
  documented default invocation costs TTFB + `--timeout`(10): measured **15.87s** (first), **16.65s**
  (warm re-run), then **17.33 / 17.76 / 19.91s** sustained — to report exit 3 `insufficient_evidence`.
  Tightening `--timeout 5` on the SAME healthy daemon flips it to `invalid_input` /
  `TimeoutError` / "NOT HEALTHY": a false alarm about a 200 backend, because a timeout before the
  first frame is classified as an unavailable INPUT. A legitimate non-verdict also prints three
  `MEMORY_FABRIC_WATCHDOG_ERROR` lines — the marker the doc says `hermes logs errors` greps — so a
  cron alarms on every normal run. Contract gap folded in: the exit-code table never names
  `insufficient_evidence`, and `README.md` never mentions the watchdog at all (`grep -ciE
  'monitor|watchdog' README.md` = 0), so the health audit is unreachable from the front door.

Nothing was re-filed: no prior row covers the watchdog. The 403s on `memory-fabric`/`duckbrain`
namespaces are MFH-009's grant gap, cited not duplicated.

## Perf (Step 2b)

Headline operation = the documented health audit. Cold 15.87s, warm 16.65s, sustained 17.33-19.91s;
`/changes` TTFB 5.54 / 5.90 / 7.72s. The wall time is 100% blocked socket read — TTFB plus the
designed 10s timeout (5.90 + 10 = 15.90 ≈ 15.87 measured) — over a 34-row in-memory analysis. **No
PERF row and no flamegraph**: there is no CPU hot path to profile, and the fix is semantic (stop
treating "ready frame seen, no events" as invalid input; do not burn the full timeout after ready),
which is carried in MFP-039's acceptance criteria. A win nobody can feel is not a finding.

## Install leg

HELD, not skipped and not silently passed: the ephemeral bunker battery ran on this same product tree.
Durable evidence `~/.hermes/qa/evidence/memory-fabric/qa-20261202T123426Z` — 28 rows, sha256
`3840e3eee9f605ef3cffad06074b71de794052eb57d29b80e2915ee01d143795`, manifest present, logs present,
harness `bunker-qa.sh`; verified this fire with `sha256sum` + row count. The last install-surface
commit (`2ab119b`, 01:30 local) predates that battery, and no `memory_fabric/`/`tests/`/`pyproject.toml`/
`plugin.yaml`/`scripts/` commit has landed since, so the graded tree is today's product tree. No
SKIPPED-install-bunker row is owed.

## Closeout note (disclosed, not hidden)

`boardctl create` wrote both rows to disk, and a sibling PM tick's commit `93482a1` ("board(PM):
refresh duckbrain redeploy premise") swept `tasks.jsonl` into itself 70s later — both rows are live at
origin/main inside that commit with their acceptance criteria (941 and 1191 chars) intact, verified
from `git show 93482a1:.coding-hermes/board/tasks.jsonl`. The record paths themselves (the paired
`task_created` events 129/130, this entry and the evidence tree) were staged by this fire and then
swept a SECOND time by the same PM lane's `e2f704e` ("board(PM): record MFP-038/039 creation events
swept into 93482a1", 20:40:32): the commit content is byte-identical to what this fire staged
(verified per path with `git hash-object` vs `git rev-parse HEAD:<path>`), but the subject line
describes only the events, so the log entry and evidence rode along under a sibling's message. Not
amended: the commit was unpushed-shared and a rewrite could race the sibling; disclosed instead.
During filing, one missing line continuation made `boardctl create` drop MFP-038's acceptance
criteria; `boardctl update
MFP-038 --acceptance-criteria ...` restored them before the sibling commit, which is why the committed
row carries 941 chars.

## Evidence

`.coding-hermes/evidence/memory-fabric-dogfood-2026-12-03-00-52-47-fire1/watchdog-probe.log` —
sections A/A2 (feed wire shape and TTFB), B (RED), C (GREEN control), D (timeout race), E (ledger
shape), F (coverage), G (README discoverability), H (wall-time arithmetic).

- Memory leg: DuckBrain key `/dogfood/2026-12-03/memory-fabric-dogfood-2026-12-03-00-52-47/fire-1`
  (namespace `memoryfabric`), record id `5dd10c52-6d5e-4694-b5c4-ed70e583fa22`.
- Memory leg readback (two-legged, both say one): `recall` with `namespace=memoryfabric` and the exact
  key returns `count: 1` / `total: 1` with that record id and partition `event/2026-12/`; the store of
  record `~/duckbrain/namespaces/memoryfabric/event/2026-12/current.jsonl` greps 1 for the key and 1
  for the record id.

---

## Fire 2 — memory-fabric-dogfood-2026-12-03-00-52-47 (2026-12-02 20:51 -05:00) — records-only, no product walk

**Why no walk:** fire 1 of this same tick already completed a fresh product arm (the watchdog +
receipts-ledger audit that filed MFP-038/MFP-039) and named no unverified clause; its install leg was
HELD to a live bunker battery, not skipped. Product delta over the quoted allowlist is empty, so per the
duplicate-delivery rule this fire is a provenance check: the completed workflow stays reusable, and only
the bounded receipt is owed.

**Census.** Two deliveries of this tick, both in ONE session (`459a3368-c3f4-4d2a-955a-e76f4a3ad32b`,
19:53:04 and 20:51:27 via `agent.turn_context`); zero `inbound message` lines carrying the label
(scheduler-family lane), zero detector files counted. No foreign owner — this fire stewards both.

**Stand-down proofs, from committed blobs at the fetched remote.** `HEAD` = `f5b7c1c` = `origin/main`
(`rev-list --left-right --count HEAD...origin/main` = `0 0`). At that tip the board still carries
**MFP-038 pending / acceptance_criteria 941 chars** and **MFP-039 pending / 1191 chars**, with one paired
`task_created` event each, and the log carries the fire-1 entry. Product delta
`git diff --name-only bf182d1..HEAD -- memory_fabric tests pyproject.toml plugin.yaml scripts docs README.md conftest.py ruff.toml`
= **0 files**; the last allowlist-path commit (`bf182d1`, 01:42) predates fire 1's measurement window, so
the tree fire 1 graded is the tree under HEAD. Widening the range shows only `.coding-hermes/` record paths
(board, log, and ten evidence logs, including this tick's own `...-fire1/watchdog-probe.log`).

**Install leg re-verified, not re-run.** `~/.hermes/qa/evidence/memory-fabric/qa-20261202T123426Z` still
holds 28 rows / `sha256 3840e3ee…a01d143795` (identical to fire 1's quote), manifest
`b04a3b43…966698b2`, `harness=bunker-qa.sh`, `logs_present=true`, `copy_refreshed=false`. Held stands; no
SKIPPED-install-bunker row owed.

**Not filed.** Nothing new was measured, so no PERF row: fire 1's cold 15.87s / warm 16.65s / sustained
17.33-19.91s wall time is socket-blocked (TTFB + the designed 10s timeout), not a CPU hot path, and it is
already the subject of MFP-039's acceptance criteria. One observation recorded but deliberately not filed:
`.fabric-seed.json` sits untracked at the repo root (1699 bytes, mtime 20:46, a dict of `/project/MFH-00x`
and `/project/MFP-00x` keys); it has 0 references in shipped source and is not gitignored, and neither this
fire nor fire 1 created it — no evidence it is a product defect, so filing it would be invention. Left
untouched for a later fire to attribute if it recurs.

**Evidence:** `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-03-00-52-47-fire2/census.log`
(sections A-G: census, prior-arm status, parity, allowlist delta, battery re-verify, observation, decision).

## 2026-12-03 - tick memory-fabric-dogfood-2026-12-03-10-05-58 (fire 1)

**Fresh arm, not a records-only check.** Started on product HEAD `e2aa9e4` in the canonical checkout.
Walked the documented CLI on a fresh scratch config root copied from
`memory_fabric/defaults/coding.yaml`: `status`, `config show`, `receipt`, the typed-refusal matrix,
and `config set base_url`. The product was serving the preserved alias work from the working tree,
so this arm graded that surface, not only the committed main tip.

**Filed MFP-040 (P2).** `config set base_url` accepts scheme-only and empty-host values because
`memory_fabric/cli.py:803-810` checks only `text.startswith(("http://", "https://"))` plus a space,
never parses a hostname, and then `rstrip("/")` rewrites the accepted prefix. Measured, exit 0:
`http://` -> stored `http:`; `https://` -> stored `https:`; `http://:3000` -> stored unchanged.
`ftp://example.com` is correctly refused with exit 2, so the check is narrow rather than absent.
After the empty-host value, `status` returns exit 0 with `available:true` and
`settings.base_url:"http://:3000"`; `config show` returns `config_error:""`. A user sees a green
setup step and only meets the failure on the first live wire call. Evidence:
`.coding-hermes/evidence/memory-fabric-dogfood-2026-12-03-10-05-58-fire1/base-url-validation.log`.
No code touched.

**Mid-tick sibling collision, disclosed.** At 05:25 the canonical checkout moved from `main`
(`e2aa9e4`) to branch `wt/RELEASE-007-alias-preserve` and sibling commit `c6fa8ef` preserved the
814-line alias delta there. The checkout then carried an uncommitted PM board edit (MFP-036 and
RELEASE-005 worktree/dispatch fields, updated_at 10:33) and a live wave manifest. I did not append to,
stage, commit, revert or correct that board, and did not switch the branch. MFP-040 was filed from a
separate clean worktree `dogfood/MFP-040-base-url-validation` based on `main` at `e2aa9e4`; its commit
is the artifact for this tick.

**Install leg: HELD, not silently passed.** The only fresh-system battery on record is
`~/.hermes/qa/evidence/memory-fabric/qa-20261202T123426Z` (28 rows, sha256
`3840e3ee...a01d143795`, harness `bunker-qa.sh`, logs present). It covers `main`, which is unchanged
at `e2aa9e4`. `c6fa8ef` is a branch-only preservation commit, not main; it is not claimed as installed
or battery-tested. No fresh bunker run was attempted while a sibling wave owned the canonical tree.

**Perf (Step 2b).** `config set` 0.07 s / 27.2 MB; `status` 0.11 s / 30.2 MB. No user-noticeable
latency in this operation, so no PERF row.

**Not filed.** The malformed-YAML status path returns a typed `available:false` with the parser error
(exit 0) and `receipt` remains the documented `NO_RECEIPT_SOURCE`; neither is a new defect this fire.

**Fire 1 addendum (05:42 -05:00): install leg resolved, artifact landed.** The sibling QA lane
produced a fresh battery while this tick ran: `~/.hermes/qa/evidence/memory-fabric/qa-20261203T102543Z`
(harness `bunker-qa.sh`, 27 rows, `evidence_sha256` `bc059635...a2620374`). Its target-binding row
certifies `head=e2aa9e46b8017c5e6f6becaec97c18ef32f79210` — the same product tree this finding was
measured on — with `lint OK`, `tests OK`, `fresh-install OK`, `chaos-resource PASS` (3G cap) and only
N/A/SKIPPED cells for absent triggers (no Dockerfile, no web UI, live-host compose gates). The
install leg is therefore MEASURED GREEN on the certified product tree, not held: no
SKIPPED-install-bunker row is needed.

This fire's records landed as `e26315b` on `main` (MFP-040 + this log + evidence log; 4 files, 158
insertions, zero product paths), pushed as `e2aa9e4..e26315b` and confirmed by `ls-remote
refs/heads/main`. Because the commit touches no product path, the battery's target binding still
covers it.

## Fire 2 — memory-fabric-dogfood-2026-12-03-10-05-58 (2026-12-03 06:08 -05:00) — AC-pin + skipped install

**Why a second fire.** The same tick was delivered again after a foreman wave had landed product commits
mid-tick. This fire is records-only: it re-proves the one open finding at the new tip and resolves the
install leg honestly. It invents no new surface and files no duplicate.

**Product tip measured: `87fe89f`** (`git archive HEAD` of `/home/kara/memory-fabric-plugin`; current main
tip after the sibling board close is `24aabed`, a board-only commit). The post-fire-1 product delta is
`78e1253` (MFP-036 CLI refusal fix), `ab1ee97` (CI workflow) and `87fe89f` (tag-arrival docs). None touches
the `config set base_url` path.

**MFP-040 is not stale at `87fe89f`.** On a fresh archive + fresh scratch config root the documented
commands reproduce exactly: `http://` -> exit 0 `base_url:"http:"`; `https://` -> exit 0 `"https:"`;
`http://:3000` -> exit 0 unchanged; `ftp://example.com` -> exit 2 typed refusal; `status` after the
empty-host value -> exit 0 `available:true`; `config show` -> `config_error:""`; valid and path/query
controls still accepted. No new row filed; MFP-040 stays pending with its shipped acceptance criteria.

**Perf (Step 2b).** Cold `status` 0.1317 s (31,212 KB maxrss); warm `status` 0.1301-0.1532 s (mean
0.1415 s over 5); `config set` 0.1019-0.1233 s. No user-noticeable latency and no CPU hot path, so no PERF
row. The 16-20 s watchdog cost remains MFP-039's semantic finding, not re-filed here.

**Install leg: SKIPPED-install-bunker, filed as MFP-042 (P2).** `bunker-qa.sh status` was refused before
execution by the gateway lifecycle guard with a scan-budget error (launcher 420K, sha256 `7cbbe6bb...`).
`bunker status --all` independently showed healthy ONLINE hosts (mvp 0.4.0 disk 28%, las-03 0.2.1 disk 51%,
drs-01 0.4.0 disk 1%, las-02 0.1.4 disk 76%), so the skip is not host-unreachable, no credential was
minted, and no battery ran. The only fresh battery, `qa-20261203T102543Z`, binds `e2aa9e46` and predates
`78e1253`, so it cannot certify `87fe89f`. The install leg is NOT claimed green.

**Tick bookkeeping.** The scheduler's own row for this tick is `failed` with `gateway HTTP 502 ... timed
out` (completed 05:56:06) while the repo records and pushes landed; that is a scheduler telemetry artifact,
disclosed rather than papered over.

**Evidence:** `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-03-10-05-58-fire2/base-url-acpin.log`.
No product code or live config was modified. The shared checkout's uncommitted foreman board bytes were not
staged, reverted or corrected; that wave committed its own board close as `24aabed`.

## Fire 3 — memory-fabric-dogfood-2026-12-03-10-05-58 (2026-12-03 06:28 -05:00) — duplicate delivery, records-only

**Why no walk.** This is another delivery of the same tick after fire 2. `agent.log`
`agent.turn_context` carries FOUR stamps for this label, all in one session
(`757f9817-34b9-4a96-b406-c86b1d8c57d5`): 05:06:06 (fire 1), 05:41:02 (an unrecorded
attempt), 05:51:11 (fire 2), 06:28:22 (this fire); there are no inbound-message lines
carrying the label, and no foreign concurrent owner. Fire 1's real CLI arm filed MFP-040,
fire 2 re-proved it at the new tip and filed MFP-042 for the refused bunker launcher;
neither left an open clause. No product path has moved since fire 2, so a re-walk would be
a duplicate, not discovery.

**Stand-down proofs at the fetched tip.** `git fetch origin main`: HEAD = origin/main =
`125dd49bb7ae051051d4cf4d89022fe492ed4a70`, left-right `0 0`. The only commit after fire
2's measured product tip `87fe89f` is `125dd49`, and its paths are exactly
`.coding-hermes/dogfood-log.md` + the fire-2 evidence log. Product-path delta over the
quoted allowlist (`memory_fabric tests README.md docs pyproject.toml plugin.yaml scripts`)
is **0 files**. The board blob is identical at disk, HEAD and origin/main
(`a7fe8640ec6e5ee3ed2ad577139d830b9e6f3a01`): **61 rows / 61 distinct ids / 0 duplicates**,
statuses 42 complete / 16 pending / 3 blocked. MFP-040 and MFP-042 are present once each
in the board and once each as `task_created` events 133 and 138. The 16 pending rows are
the pre-existing hardening/release inventory plus this tick's two findings; none is new
since fire 2 and none is dogfood-lane work.

**Scheduler disposition.** `GET /api/v1/projects?limit=1000` shows
`memory-fabric-dogfood` enabled=true, `disabled_at`/`disabled_by` empty, workdir
`/home/kara/.hermes/stand-in/dogfood/memory-fabric`. Not parked; the records path is
permitted, and no product surface was touched.

**Install leg.** Still SKIPPED and not claimed green: MFP-042 carries the gateway
lifecycle-guard scan-budget refusal (launcher sha256 `7cbbe6bb...`) and the separately
measured healthy ONLINE hosts; no fresh battery covers `87fe89f`. No duplicate
SKIPPED-install-bunker row filed.

**Perf (Step 2b).** No fresh operation was used, so nothing new was timed. Fire 2's
numbers stand: cold `status` 0.1317 s (31,212 KB maxrss), warm mean 0.1415 s over 5,
`config set` 0.1019-0.1233 s. The user-visible 16-20 s watchdog cost remains MFP-039's
finding. No PERF row.

**Filed:** zero rows. No product code, live config, board row, or worktree touched.

**Evidence:** `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-03-10-05-58-fire3/census.log`.

- Memory leg: DuckBrain key `/dogfood/2026-12-03/memory-fabric-dogfood-2026-12-03-10-05-58/fire-3`
  (namespace `memoryfabric`), record id `31c090d8-abe0-4afa-bfb5-afaf9f26dffe`, partition
  `event/2026-12/`; store-of-record readback follows this entry's write.


## 2026-12-04 - fresh install + documented watchdog hang

Tick `memory-fabric-dogfood-2026-12-05-04-32-27` (UTC label; 2026-12-04 23:4x -05:00). Fresh product arm on
`git archive origin/main 4cb2381` — the README install path into a throwaway Hermes home, not a test suite.
Verdict: **PROMISING-BUT-ROUGH** for the install/CLI surface; the one live monitoring command in the docs can
hang forever.

**Fresh install works.** Copied `memory_fabric/.` + `plugin.yaml` into a scratch
`HERMES_HOME/plugins/memory-fabric`, activated with `hermes config set memory.provider memory-fabric`, then
`hermes memory-fabric --config-root ... --fabric-profile coding status` returned `status: ok`,
`profile: coding`, exit 0. Six-run timing: 1.851 s cold (bytecode cache removed from the scratch copy only),
1.731-1.989 s warm — launcher process startup, no product CPU hot path. No PERF row: 1.8 s for a one-shot
status command is not a user-behaviour-changing wait. The live deploy verify was byte-equal: 16/16 files
`same`, `unequal: []` against `/home/kara/.hermes/plugins/memory-fabric`.

**SKIPPED-install-bunker (MFP-042).** The fresh-system leg never ran. `bash
/home/kara/.hermes/scripts/bunker-qa.sh status` was refused before execution by the gateway lifecycle guard:
"the lifecycle guard could not scan this command or referenced script: the scan budget was exhausted
(remote reads at depth 1) ... a script the command executes must be scannable (a regular text file under
1 MiB) before it can run inside the gateway process." Hosts were reachable independently (`bunker status
--all` listed bunker-drs-01, bunker-las-02, bunker-las-03, bunker-mvp, dedi-2, hermes4friends, judgebox and
karaHermes-mde-7840hs ONLINE), so this is a launcher-execution skip, not a host outage or credential failure.
No fresh battery exists for 4cb2381; no install-green claim is made.

**Found: the docs' own watchdog example never returns.** `docs/monitoring.md` lines 83-86 document
`--limit 500 --timeout 15` against the live `/changes` feed and a receipts file. It produced zero stdout,
zero stderr and no exit within 90 s; reproduced under an external `timeout 30` with exit 124. Same
namespace/receipts controls: `--limit 200 --timeout 10` exits 3 in 14.98 s (`insufficient_evidence`),
`--timeout 5` in 9.59 s, and `--limit 500 --timeout 2` in 2.08 s (`invalid_input`). The SSE sends a ready
frame plus heartbeat comments; heartbeats reset the per-read socket timeout, so `--timeout 15` never fires
and the 500-event cap is never reached. This is the same read-loop/wall-bound mechanism already owned by
**MFP-039** (AC2/AC4); I appended audit event 151 to that row and filed no sibling.

**Also reconfirmed, not duplicated:** the shipped token still 403s on a real project namespace
(`/api/ns/memory-fabric/changes`), owned by MFH-009. An initial census that called five self-namespaced lanes
"unmapped" was a rig error and is recorded as such in the evidence file, not filed.

**Filed:** zero new rows (owner MFP-039 evidence event 151). **MFP-042** now carries the
SKIPPED-install-bunker event 152 and is marked blocked with the new tick id in its note. No product
code or live config changed.

**Evidence:** `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-05-04-32-27/watchdog-and-install.log`
and `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-05-04-32-27/install-bunker-skip.log`.

- Memory leg: DuckBrain key `/dogfood/2026-12-05/memory-fabric-dogfood-2026-12-05-04-32-27/fire-1`
  (namespace `memoryfabric`), record id `104bf4ff-6f22-43b2-88e1-9f3cc935ad30`, partition
  `event/2026-12/`; exact-key readback and on-disk month-dir grep both hit once, default-ns control 404.


## Fire 2 — records-only duplicate delivery (2026-12-05)

Tick: `memory-fabric-dogfood-2026-12-05-04-32-27`, delivery 2. The first delivery
completed a real product arm and left no open clause; this fire is a provenance check,
not a second walk.

**Dispatch plane.** The scheduler row is still `status=running`, `spawned_at`
2026-12-04T23:32:27-05:00, `completed_at` empty, with tokens, cost and worker count all
zero. `agent.turn_context` shows two distinct attempts in the same session
`59395a42-1661-4e83-ba5e-68d845e4a222`: 23:32:31 and 23:58:25 (-05:00). No
`inbound message` line carries the label, and no foreign owner exists. The tick never
closed between deliveries; that is the dispatch-plane fact, not a product finding.

**Stand-down proofs at `origin/main`.** `HEAD` = `origin/main` =
`d6fae68f090a9fafa41b709ff886429ded12448c`, left-right `0 0`. The first delivery tested
`4cb2381`. The only later commits are `75651c6` and `d6fae68`, whose paths are board,
dogfood log and evidence; the product-path allowlist (`memory_fabric tests README.md
docs pyproject.toml plugin.yaml scripts`) is empty. The first-delivery marker occurs
once at the remote. The committed board blob is byte-identical to disk
(`7f88e09a…`): **68 rows / 68 distinct ids / 0 duplicates**, statuses 43 complete / 21
pending / 4 blocked. MFP-039 audit event 151 and MFP-042 events 152/153 occur once
each; MFP-042 is blocked with the first delivery's refusal note.

**AC-pin decay.** Current product tree is unchanged and the pins still hold:
MFP-039 AC4 still lacks `insufficient_evidence` in the `docs/monitoring.md` exit-code
table; MFP-040 AC1 still accepts an empty host because `memory_fabric/cli.py:806-812`
checks only prefix and a literal space; MFH-009 AC3 still finds no `fabric-writer`
mint line in `README.md`. No pin drifted and no row was rewritten.

**Install leg.** Still SKIPPED-install-bunker under blocked MFP-042; no fresh battery
covers the tested tree and no install-green claim is made. The leg was not relaunched.

**Perf.** No fresh operation was used, so nothing new was timed. The first delivery's
numbers stand: cold `status` 1.851 s, warm 1.731-1.989 s over six runs — launcher
startup, no user-noticeable CPU hot path. The 16-20 s watchdog issue remains MFP-039's
semantic finding. No PERF row.

**Filed:** zero rows. No product code, live config, board row or worktree changed.

**Evidence:** `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-05-04-32-27/re-fire-2.log`.

- Memory leg: DuckBrain key `/dogfood/2026-12-05/memory-fabric-dogfood-2026-12-05-04-32-27/fire-2`
  (namespace `memoryfabric`), record id `ed9874d0-7487-425d-a0a5-b24f2c7a3399`, author
  `foreman-status@duckbrain.local`, partition `event/2026-12/`; exact-key readback 200 with
  matching id, prefix list one match, default-ns control 404.
## Fire 1 — 2026-12-05-19-51-48 fresh walk (memory-fabric @ 544f350)

Tick: `memory-fabric-dogfood-2026-12-05-19-51-48`. Tested tree: `git archive HEAD`
= `544f3503902f5f27e789173e144cadfaeaf454f0`; re-verified against the tip that
landed mid-tick, `5e956d32` (sibling landings RELEASE-003, MFH-011, MFP-046 — the
preset defaults, `client.py` URI parser and `pyproject.toml` dependency list this
entry cites are unchanged by them, checked with `git diff 544f350..HEAD`).

**Promise (Step 1).** An agent can install this Hermes memory provider, get a
scoped session from graded tags, mount a per-profile memory slice, and add /
update / forget durable memory that DuckBrain stores — all documented in README,
`docs/tag-arrival.md`, `docs/profiles.md` and `docs/full-memory-system.md`.

**Verdict: PROMISING-BUT-ROUGH (🟡) for the shipped presets, and the install leg is
green this tick.** Tag grading, profile selection, mount application and the
fail-closed refusals all behave as documented; three of the four shipped presets
mount nothing, and the durable CRUD verbs are still blocked by the live daemon.

### What real use showed

1. **Profile selection works; three presets serve nothing (P1, filed MFP-049).**
   A scoped session (grade=declared, project=fabric-pilot, chat_id, thread_id)
   initialised once per preset at 544f350, re-run at 5e956d3: **7 T0 mounts
   across coding/review/ops/research, 1 serving, 6 zero.** Only `coding`
   `last_n_completed` serves (519 chars). Every duckbrain layer of `review`,
   `ops` and `research` is refused by the plugin's own client:
   `unsupported duckbrain uri shape 'duckbrain://ns/fabric-pilot/kinds/review/*':
   expected duckbrain://ns/<namespace>/kinds/<pattern>` — `memory_fabric/defaults/
   review.yaml:17` (and ops:16, research:17) declare a four-segment URI while
   `memory_fabric/client.py:719-723` requires exactly three. The docs' Live smoke
   only promises that the mount tables "name different URIs", which is why this
   survived to a live run. Evidence: `profile-mount-census.json`.

2. **The documented Layer D example grades the session UNSCOPED (P2, filed
   MFP-050).** `docs/tag-arrival.md` Layer D's only example passes
   `{"project": ..., "grade": "declared"}`; run verbatim it answers `scoped=false,
   identity incomplete, missing chat_id, thread_id`, zero mounts, and
   `fabric_remember` is quarantined. Adding the pair in the same process grades
   `scoped=true` and mounts slices. The requirement is stated only in the Layer E
   prose added by MFH-011; Layer D, `docs/profiles.md` Live smoke step 2 and the
   README never name it.

3. **The documented plain-shell path fails closed on a stock interpreter (P2,
   filed MFP-051).** `python3.12 -m memory_fabric.cli --config-root cfg status`
   with a valid shipped preset answers `available:false, "yaml parser unavailable;
   config cannot be read (fail-closed)"` because `pyproject.toml` declares
   `dependencies = []` and PyYAML lives only in the `dev` extra, while every
   preset is YAML. `hermes memory-fabric --config-root cfg status` works (the
   launcher bundles a yaml module). README sells the `--config-root` path as the
   plain-shell / second-machine route and names no extra dependency.

4. **Durable CRUD still 404s live (evidence, owner MFP-043).** A scoped session
   at 5e956d3: `fabric_remember` → `http 404 code=ROUTE_NOT_FOUND Route POST
   /api/fabric/v1/scoped-records not found`, `persisted:false`. Matches the
   blocker already named in `docs/full-memory-system.md` (running :3000 predates
   the scoped-record route; restart + grants owner-gated). recall/update/forget
   never ran — untested, not passed. Event 164.

5. **Deploy lag is now user-visible (evidence, owner MFP-041).** At 5e956d3
   `scripts/sync_plugin_deploy.py` reports `mismatch` with 14 unequal/missing
   paths. Copying HEAD's presets into a config root and asking the LIVE launcher
   answers `unknown top-level config key 'lane_profiles' ... closed schema` —
   the served copy predates MFP-045 and lacks ops/research/review yaml entirely.
   No `--apply` was run (RELEASE-007 still owner-gated). Event 163.

6. **Watchdog hang is FIXED and proven by real use (evidence, owner MFP-039).**
   `docs/monitoring.md`'s exact command, same host, same namespace: pre-fix tree
   `4cb2381` cost **34.80 s / 35.33 s**; HEAD `544f350` costs **8.49 s first run,
   7.75 / 7.64 / 7.73 s warm**, exit 3 `insufficient_evidence` with the
   `MEMORY_FABRIC_WATCHDOG_INSUFFICIENT` marker (not the ERROR marker), and the
   exit table now carries row `3`. The old >90 s hang no longer reproduces.
   Event 162. No PERF row: no user-noticeable wait remains; the residual is the
   semantic non-verdict already owned by MFP-039.

7. **Install leg RAN and PASSED this tick (no SKIPPED row needed).** The earlier
   lifecycle-guard refusal did not recur: `bunker-qa.sh launch` bound
   `repo=memory-fabric` to `bunker-mvp`, and the detached battery graded
   `head=39826525088a72302adb9966d86c02b1844ad4a8` (a DESCENDANT of the tested
   544f350 and an ANCESTOR of the then-tip 5e956d3, so it covers this walk's
   tree). 28 evidence rows: `fresh-install OK` (pip install -e .[dev] on a clean
   agent), `lint OK` (ruff rc=0), `tests OK` (pytest -x -q rc=0, 58 s),
   `ci-pass OK` (act, 2 jobs green), `chaos-resource PASS` (suite survives a 3 GiB
   `ulimit -v` cap), `chaos-disconnect INFO` (no network dependency), and the
   honest non-passes `docker-deploy / chaos-shutdown SKIPPED` (safety gate: the
   controller is the live Hermes host), `chaos-corruption N/A`, `chaos-errorpath
   INFO` (no observable entrypoint — missing-config behaviour UNVERIFIED).
   Evidence persisted out-of-tree and hash-verified:
   `~/.hermes/qa/evidence/memory-fabric/qa-20261205T202205Z`,
   `EVIDENCE-VERIFY=MATCH … rows=28`, sha256 `4d5cbb56…b98f4e`. MFP-042 gets an
   audit event recording that the leg passed for this tree, superseding its
   SKIPPED-install-bunker state (the foreman decides the row transition).

**Time-to-first-success.** Scoped session + mounted slice: under a minute once
the tag set is known; following the docs alone it is unreachable (finding 2).
Status CLI: 0.125 s standalone. Cost of the health audit: 7.6-8.5 s.

**Slip-through (Step 3 scoreboard).** MFP-043 (P0 durable CRUD) was closed
complete during this tick with GitReins run `45a23eda` — `passed:true`,
`pass_class:degraded`, and `verdict.json` carries ZERO criteria entries. Real use
at HEAD 5e956d3 answers `404 ROUTE_NOT_FOUND` for the scoped-record route, so the
chain claimed a capability the composed system cannot deliver. Logged as
`/dogfood/slip-through/2026-12-05/MFP-043`, classification `integration-gap`
(the in-repo/stub proof works; the live daemon predates the route). Scoreboard
tally after the write: memoryfabric 1, fleet integration-gap 4 (several
namespaces timed out during the aggregation, so the fleet tally may be low).

**Observed, not filed.** A profile passed to the CONSTRUCTOR
(`MemoryFabricProvider(profile="ops")`) reports `profile_source: "default"`,
while `initialize(profile=...)` reports `"call"`; `docs/profiles.md` calls both a
call request. Selection itself is correct, so this is a provenance-label
ambiguity with no user-visible effect beyond the label — recorded here instead of
minting a low-value row.

**Filed:** MFP-049 (P1, preset URIs), MFP-050 (P2, Layer D docs), MFP-051 (P2,
plain-shell yaml). Evidence appended to MFP-039 (event 162), MFP-041 (163),
MFP-043 (164), MFP-042 (165). No product code, live config, or existing row
edited. Board `validate`: OK.

- Memory leg: DuckBrain key `/dogfood/2026-12-05/memory-fabric-dogfood-2026-12-05-19-51-48/fire-1`
  (namespace `memoryfabric`), record id `1dc0dc02-fda2-411f-a5c6-d3933fedadc2`,
  partition `event/2026-12/`; write returned success with that namespace. The MCP
  recall leg died with "lost its stdio subprocess" and was not retried, so the
  readback rests on the store of record: the exact key and the record id each
  occur once in `~/duckbrain/namespaces/memoryfabric/event/2026-12/current.jsonl`.

## Fire 2 — 2026-12-05-19-51-48 re-fire: records-only stand-down (no product delta)

Held at the same tick id, 58 minutes after fire 1. `state.db` shows two distinct
dispatches in one session (`2e2e3aad-192d-4e7e-8eb6-d9571c830a7c`): 19:51:52Z
(fire 1) and 20:50:05Z (this delivery). Fire 1's whole record set is present at the
fetched remote `origin` = `bcb0a95`: MFP-049/050/051 each appear once in
`origin/main:.coding-hermes/board/tasks.jsonl`, the log marker occurs twice, the four
audit events (162-165) are committed, and the fire-1 DuckBrain key occurs once in the
`memoryfabric` store of record.

**Product delta since fire 1's verified tip `5e956d3`: only `tests/test_packaging.py`**
(`bcb0a95`, PEP 639 build-floor test). No `memory_fabric/` source, preset YAML or
runtime dependency changed, so the profile-mount census, the Layer D grading result and
the stock-interpreter refusal that fire 1 measured all still describe this tree. No
re-walk, no install battery, no new rows, no PERF row — nothing a user would notice
moved.

**Disposition.** Records-only receipt appended per the duplicate-delivery rule; no row,
code, config or worktree touched. Board `validate`: OK (41 pre-existing warnings). A
sibling foreman's uncommitted status flips (MFH-011, MFP-046 → complete, events 166-167)
were left unstaged exactly as found.

**Evidence:** `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-05-19-51-48/re-fire-2.log`.
## 2026-12-06 - tick memory-fabric-dogfood-2026-12-06-04-09-14 (fire 1)

Fresh walk of the moved surfaces. Product delta since the last dogfood tick
(fire 2 of 2026-12-05-19-51-48, verified tip bcb0a95): MFP-049/050/051 (that
tick's own findings) fixed and closed, MFP-041 deploy refresh restoring
served-plugin parity, MFP-052 empty-tags refusal, MFP-053 automated
deploy-parity check, RELEASE-002/003/006/008, MFH-009 closed. Walked tree
HEAD 0996ae0.

**Duplicate-delivery census (this fire is the 4th delivery of the tick
label).** Three earlier partial deliveries left DuckBrain records and nothing
else — no board rows (`rows_filed: 0` in 9d03e0f5), no log entries, no
commits: 04:30:14Z (9d03e0f5, git archive e2d91c4 rewalk + battery 161d04b3),
04:36:25Z (821e77d1, that battery collected at dca4a96, act FAIL noted),
05:12:44Z (86399a5b, HEAD 0996ae0 status/parity, battery 7649aa1c launched,
"report incomplete", MCP recall failed). Their agent 7649aa1c was still
holding a live battery; this fire collected it (below) so no agent is
stranded. Because none of them filed the act race they had already measured,
this fire's MFP-054 is the first board artifact for it, not a duplicate.

**1. Deploy parity (MFP-041/MFP-053) verified in real use.**
`python3 scripts/sync_plugin_deploy.py` (read-only verify): status ok, 21/21
files `same`, rc 0. `scripts/check_deploy_parity.sh` — the new MFP-053 host
wrapper — walked all four user paths: happy path rc 0 ("DEPLOY-PARITY OK"),
`--help` rc 0, unknown-arg refusal rc 2 with usage, and injected drift in a
SCRATCH copy (`--deploy-dir`) caught with the exact unequal file named
(`memory_fabric/config.py`) and rc 1. The real deploy was never touched. PASS,
no finding.

**2. CLI surface (incl. the new MFP-052 refusal).** `status`, `config show`,
`config set` (unknown key → CONFIG_KEY_UNKNOWN rc 2; secret-shaped key not
even settable — stronger than the doc's secret-shape refusal), `receipt`
(NO_RECEIPT_SOURCE rc 1, honestly typed), valid `--memory-tags` mints a
nonce, and the new empty-chunk refusal: `--memory-tags ",,project=x"` →
`USAGE` "empty tag entry in ',,project=x'" rc 2. Exit codes match the
README's documented contract exactly. `--fabric-profile review/ops/research`
resolve (status names the missing live config path; `config show` names the
template path — remediation one command away). PASS, no finding.

**3. Live wire + daemon re-derivation after the deploy refresh.** The
README-documented probe
(`python3 scripts/probe_live_wire.py memory-fabric-foreman`) meets its exit
contract: rc 0, status ok, scoped true, mounted 2, prefetch_chars 446, 3.01 s
wall — but its detail[1] still shows the prd-on-load read 500 (below). The
live daemon has MOVED since the 11-30 measurements that filed the MFH rows:
the fabric v1 surface is now version-gated (missing `X-Fabric-Version: 1` →
400 FABRIC_VERSION_MISSING; the plugin client already sends it, client.py:399),
the binding READ verb exists and is fail-closed on unbound sessions, the
generic declared-table PUT is closed (`Table 'fabric_binding' not found`,
namespace reports `tables: []`), and `records:validate` refuses project-less
rows (valid:false, PROJECT_MISSING). Records write through the documented
verb: 201 with record_id, content_hash and full receipt. Re-derived the
pending MFH rows at this surface (throwaway ns mf-dogfood-20261206-0409,
token mfdogfood-live, all five grants rw):

- **MFH-005 still live** (event 194): POST and PUT `/api/fabric/v1/binding`
  with the version header → 404 ROUTE_NOT_FOUND. The write verb is still
  absent; only the failure signature gained the version preflight.
- **MFH-006 premise no longer reproduces** (event 195, stale-task record for
  the foreman): the declared-table path that accepted a project-less binding
  row (201, measured 11-30) is now closed; records:validate refuses
  project-less rows; unbound binding GET is fail-closed. The daemon now
  refuses everything the row demanded — but with no binding write verb
  (MFH-005) the seam cannot be exercised end-to-end. Row left untouched; the
  foreman decides the transition.
- **MFH-010 still live** (event 196): the prd-on-load 500 reproduced inside
  the shipped probe's own detail at HEAD 0996ae0.
- **MFH-012 still live** (event 197): the closed kind enum now also breaks
  the READ direction (GET /api/memories kind filter → 500 "Invalid option").
- **MFP-043 slip-through (2026-12-05 record) still accurate**:
  `/api/fabric/v1/scoped-records` → 404 ROUTE_NOT_FOUND; docs/full-memory-system.md
  honestly discloses the CRUD verbs as CODE-ONLY with "Live proof blocked",
  so this corroborates the disclosed state — no new slip-through record (no
  fix landed, the existing one stands).

**4. NEW ROW MFP-054 — the install leg's real finding.** The bunker battery
(agent c10ae4d5 @ bunker-mvp, qa-20261206T055253Z, 29 rows, sha 5ba1386b)
graded fresh-install OK, lint OK, tests OK (pytest 63 s), chaos-resource
PASS (3 GiB cap), chaos-disconnect INFO — and **ci-pass FAIL (act rc=1)**
while hosted CI is GREEN on the same commits (5× success incl. dca4a96 and
0996ae0). Root cause (ci.log:322-333): the workflow now runs TWO
`actions/setup-python@v5` jobs concurrently (lint-and-test + the new MFP-053
deploy-parity job; `container` has none) and under act they share
`/opt/hostedtoolcache` — both jobs die at the Set up CPython step in the same
second, one with `rm: cannot remove '...__pycache__': Directory not empty`,
the other with `./setup.sh: line 44: cd: bin/: No such file or directory`.
Neither job reaches a product step. Fire 1 of 2026-12-05 graded ci-pass OK
when only one setup-python job existed, so the MFP-053 job introduced the
race. Reproduced on a SECOND independent clean agent this fire (7649aa1c,
qa-20261206T060952Z, same HEAD, errors flipped between jobs — symmetric
race) and a THIRD at dca4a96 (161d04b3, the 04:30 delivery's battery). The
clean-machine CI signal for this repo is now red on every battery and will
mask a real workflow regression when one lands. Fix directions in the row:
serialize the two setup-python jobs in the workflow, or make the harness act
leg toolcache-safe. The sibling battery 7649aa1c was collected by this fire
(rows=29, sha 01f359bb) so its agent is destroyed, not stranded.

**5. Install leg RAN and PASSED its product cells this tick (no
SKIPPED-install-bunker row needed).** See MFP-054 above for the one failing
cell. Battery evidence persisted out-of-tree and hash-verified:
`~/.hermes/qa/evidence/memory-fabric/qa-20261206T055253Z`
(EVIDENCE-ROWS=29, sha256 5ba1386b…) plus the collected sibling run
qa-20261206T060952Z (sha 01f359bb…).

**Perf (Step 2b): nothing a user would notice — no PERF row.** Standalone
CLI `status`: 0.37-0.62 s warm (5 runs), 0.37 s cold; the ~4 s `hermes
memory-fabric status` path is launcher/gateway overhead, not plugin cost.
Probe: 3.01 s. Watchdog without a receipts source fast-fails in 0.10 s with
the honest typed refusal (the fabric exposes no receipts GET route); the
full audit was 7.6-8.5 s in fire 1 and is a background audit, not an
interactive wait.

**Observed, not filed.** (a) The probe's top-level `status: ok` while its
detail[1] records the prd-on-load 500 — the detail is honest and the
mechanism is owned by MFH-010/MFH-012, and the probe's documented exit
contract (mounted ≥ 1, prefetch > 0) was met. (b) `--fabric-profile review`
on a missing live profile: status names the missing path, config show names
the template path, README documents the copy step — remediation one command
away. (c) `config set api_key` refuses as CONFIG_KEY_UNKNOWN (the key is not
settable at all) — stronger than the documented secret-shape refusal.

**Verdict: PROMISING-BUT-ROUGH (🟡) — unchanged from fire 1.** The shipped
scope (install, profiles, CLI, mount/read/prefetch, deploy parity) works in
real use and the MFP-041/MFP-052/MFP-053 landings all held up under fresh
use; the rough half is still the live composition: durable CRUD live-blocked
(disclosed), binding writes impossible (MFH-005), daemon kind enum closed
(MFH-012), and now the QA signal regression (MFP-054).

**Time-to-first-success.** Under a minute for status/config once the plugin
is deployed; the live-wire probe works first try with the documented mint
(one token command + one probe command); the prd mount still never delivers
(fire 1's finding 2, unchanged).

**Memory leg.** DuckBrain key
`/dogfood/2026-12-06/memory-fabric-dogfood-2026-12-06-04-09-14/fire-1`,
namespace `memoryfabric` (fire 1's precedent namespace), record id
`8d720679-4356-4b38-abcd-ab793a694c38`, partition `event/2026-12/`,
committed to git by the CLI. First write attempt landed in the WRONG
namespace (`memory-fabric`, record 01264950-5348-421a-8e3f-3526638cc320)
because the MCP connection's active namespace was sticky — disclosed here,
left in place as a stray record; the canonical key is the memoryfabric one,
verified on disk by exact-key grep and record-id grep (one each). The two
stray `fire-1` key rows in memoryfabric (9d03e0f5, 86399a5b) belong to the
earlier partial deliveries of this tick, not this fire.

**Filed:** MFP-054 (P2, act setup-python race). Evidence appended as audit
events 194-197 (MFH-005, MFH-006, MFH-010, MFH-012). No product code, live
config, or existing row edited. Board `validate`: OK (41 pre-existing
warnings; one transient duplicate event id 193 from a mid-append boardctl
write was renumbered to 194-197, restoring the pre-fire warning count).
## 2026-12-07 - tick memory-fabric-dogfood-2026-12-07-16-09-58 (fire 1)

Fresh walk of the moved surfaces (product delta since the last dogfood walk
0996ae0: durable CRUD MFP-043, profiles MFP-045, retention MFP-046, live
rollout MFP-047, MFH-012 kind-enum fix 542dc29, MFP-054 CI serialization,
MFP-063 denylist ownership, MFP-065 gate annotations, MFH-013 harness; walked
tree HEAD 2faf230, main==origin/main, CI green on the board closeout commit).

**1. Served-session tool surface (NEW finding → MFP-066, slip-through record
2e345c37).** The one real consumer I can be is a live Hermes session, and the
served surface is 4 of the 10 tools plugin.yaml advertises: my session has
fabric_status/mount/unmount/write; tool_search for fabric_remember/update/
forget/recall/budget/reslice returns zero; the serving gateway (pid 2312001)
started 12-05 09:13:55, BEFORE the 12-05 15:16 deploy refresh that landed the
CRUD schemas — file parity is green (sync_plugin_deploy 21/21 same on HEAD
2faf230) but parity cannot see a process snapshot. This is the live WHY behind
the readiness doc's "agent-tool verb leg not independently live-proven": the
docs' primary write verb fabric_remember is unreachable by any agent until the
owner-gated gateway restart. The legacy fabric_write still fail-closes
correctly (unscoped write → quarantined, typed refusal, no traceback). Row
filed via minter (MFP-066, P2 bug) with ACs for a served-surface probe, a
deploy-docs restart note, and the post-restart 10/10 spot proof; classified
criteria-narrow against MFP-041/MFP-053 (they proved file parity, done).

**2. MFH-012 fix verified both legs.** Committed replay probe live GREEN
(probe_record_kind_enum.py, wall 0.56s: lesson/completed/prd → 201 + 200
readbacks; completion → 400 KIND_NOT_IN_ENUM). Leaves the 3 labeled mfh012-
kind-* rows in memory-fabric-foreman (replay-tool design, disclosed). Pin
red/green in a scratch git-archive HEAD tree: test_profiles 37 passed; mutation
dropping 'completed' from review.yaml kinds FAILS
test_shipped_profiles_write_kinds_match_the_documented_policy
(test_profiles.py:465); revert → 37 passed.

**3. Happy path + perf pairs (no rows — attribution, not product cost).**
probe_live_wire.py memory-fabric-foreman: rc 0, scoped, mounted 2, prefetch
2584, wall 0.52s vs the 12-06 fire's 3.01s (remote-bound wait now warm;
bounding pair logged). The prd-on-load read that 500'd on 12-06 now returns
200. CLI status through the hermes launcher: 3.99s cold / 3.94s warm, but bare
`python3 -m memory_fabric.cli status` is 0.36s (0.23s from a fresh install) —
the ~3.6s lives in the Hermes launcher bootstrap, outside this repo, so no
PERF row against memory-fabric.

**4. Install leg.** Bunker arm SKIPPED with fresh evidence: bunker-qa.sh is
refused by the harness lifecycle guard (scan budget exhausted, remote reads at
depth 1) before anything executes — same class as MFP-042 (blocked) and
MFP-061 (pending, routed bunker-ops, review 2026-12-20); receipt material for
those owners, no new row. Local fresh-install arm PASSED: git archive HEAD →
uv sync --extra dev clean → CLI status ok 0.23s in scratch.

**Verdict: PROMISING-BUT-ROUGH (🟡), the rough half moved.** Everything
filed before now holds in real use: parity, CLI contract, enum gate, profile
pins, happy path. The rough half is no longer the daemon — it is DELIVERY TO
THE AGENT: the newest half of the tool surface is sitting in a deploy dir the
serving process never re-read. Time-to-first-success for the documented CRUD
verbs is effectively infinite until the owner restart lands; time-to-first-
success for everything else stays under a minute.

**Records.** DuckBrain slip-through key
/dogfood/slip-through/2026-12-07/mfp-066, namespace memoryfabric, record id
2e345c37-5a2f-4e4e-8539-ddf3b5e7f02b, partition event/2026-12/, verified
on disk (exact-key grep 1, record-id grep 1). Probe-rig disclosure: my env
check echoed the ambient DUCKBRAIN_FABRIC_API_KEY value into terminal output
(shell parameter expansion, operator error — the probes themselves use
--token-file precedence and never print tokens); value not propagated to any
file or row. Board: MFP-066 appended (validate OK, 89 rows, 0 duplicate ids,
0 warnings on the new row); no existing row edited, no event appended.
## 2026-12-08 - tick memory-fabric-dogfood-2026-12-08-10-53-23 (fire 1)

Tick: memory-fabric-dogfood-2026-12-08-10-53-23

Promise: a user installs memory-fabric (source or artifact), activates it as a
Hermes plugin, and their sessions get mounted fabric memory tools that
write/recall through DuckBrain; the CLI audits install/grant/receipt state.

Product tree unchanged since the 2026-12-07 deep walk at 2faf230:
`git diff --name-only 2faf230..f9eb0c75` over product paths is empty (only
board/evidence/log records moved). Verdict for the unchanged surface carries
forward: PROMISING-BUT-ROUGH (🟡), rough half = served-session surface
(MFP-066, in_progress by a foreman worker since 10:44 today).

## What real use showed this fire

1. **CLI surface, installed artifact, honest seat.** Ran the full user flow
   (status, receipt, config show, --memory-tags nonce) from a NEUTRAL cwd on
   the 04:39 fire's wheel-installed venv. All rc 0 except receipt (rc 1,
   typed NO_RECEIPT_SOURCE payload with hint — README documents the typed
   "unavailable"; the non-zero exit on a healthy install is a papercut,
   reported here, not filed). The yaml-parser fail-close (`available:false`,
   "install it with: pip install pyyaml") is documented (README:95-96) and
   typed — designed stdlib-only runtime, not a finding. Rig-fidelity
   disclosure: the first pass ran from the scratch repo root, so `-m`
   shadowed the installed wheel with the checkout (cwd on sys.path); caught
   via module __file__, re-run from /tmp; numbers below are the wheel copy.
   config show's template_path correctly resolves to the wheel's own
   site-packages defaults once the seat is clean.

2. **Perf (Step 2b): nothing a user would notice — no PERF row.** Headline
   CLI ops on the installed artifact, fresh config-root: status 0.12s cold /
   0.08s warm (rc 0), receipt 0.11s cold / 0.07s warm (rc 1). Consistent with
   prior fires (0.08-0.36s bare). No user-noticeable wait exists on this
   surface; profiling not justified.

3. **Install-bunker leg (MFP-061's pending AC) — unblocked and evidenced.**
   bunker-qa.sh status OK (bunker-mvp bunkerd=active docker=yes). The 04:39
   fire (crashed before records) had already launched the fresh battery:
   agent 938bf53c @ bunker-mvp, tested_sha 7e8813f4 (product-identical to
   HEAD), and its collected cells ALL passed — fresh-install OK, lint OK
   (ruff rc=0), tests OK (pytest -x -q rc=0, 876/876), docker/compose N/A,
   target-binding/launch OK. Raw evidence salvaged byte-for-byte (sha256
   bb37f373…fefb2e3) to .coding-hermes/evidence/
   memory-fabric-dogfood-2026-12-08-04-39-06/bunker-qa-evidence.jsonl and
   appended as audit event 260 on MFP-061 (never minted a sibling skip row).
   Teardown: agent gone at TTL (~08:47Z); host census 0 orphan users/homes/
   linger (20 orphan keys across 24 registered agents, per-agent attribution
   unproven from client side). Infra facts for bunker-ops, disclosed here not
   filed on this board: bunker-mvp disk 92% critically-high; bunker-las-01
   still OFFLINE on the GAP-083 port mismatch.

4. **Crashed fire's carried findings filed (MFP-067..070, all P2 docs).**
   The 04:39 fire walked the artifact install path, found four real gaps, and
   died before Step 4 — no row existed (checked: no board row names
   wheel/sdist activation, artifact verification commands, the releases.md
   manifest claim, or the dead MFP-013 worktree path). Filed via minter:
   MFP-067 artifact activation instructions missing (manifest at venv root);
   MFP-068 documented verify/operate commands exist in neither artifact
   (wheel 26 entries, 0 /scripts/; entry_points empty); MFP-069 releases.md
   "cannot be discovered without the manifest" contradicted by measured A/B
   (package-only still constructs provider, status ok; real failure mode =
   absent from plugins list); MFP-070 acceptance-battery.md run block names
   dead path memory-fabric-plugin-MFP-013 (re-verified dead today; 8-passed
   count itself true from fresh clone).

5. **Served-surface probe invalid from this seat — no corroboration claimed.**
   tool_search for fabric_* verbs in THIS lane session returns zero fabric
   tools of any kind; a dogfood lane tick is not a provider-enabled chat
   session, so this seat cannot corroborate or refute MFP-066's 4-of-10
   state. MFP-066 remains in_progress (worker in
   worktrees/memory-fabric-plugin-MFP-066); not touched.

## Verdict

PROMISING-BUT-ROUGH (🟡) unchanged on an unchanged product: the CLI/install
surface is fast (sub-0.15s), typed, and now has a full PASS fresh-install
battery at the current revision; the rough half is still delivery-to-the-agent
(served session surface, MFP-066, actively being worked). Time-to-first-success
for the documented source-checkout path stays under a minute; for artifact
users it is gated by the MFP-067/068 doc gaps.

## Records

Board: MFP-067..070 appended (boardctl create, validate OK, 0 duplicate ids;
42 warnings all pre-existing on legacy MFH rows); audit event 260 on MFP-061;
no existing row edited. Evidence: bunker-qa-evidence.jsonl salvaged into the
committed evidence tree (byte-identical, secret-scan clean). DuckBrain run
key: /dogfood/2026-12-08/memory-fabric-dogfood-2026-12-08-10-53-23, namespace
memoryfabric, record id 08c0501c-4a43-4654-92fa-1a4cabe11820, partition
event/2026-12/current.jsonl, readback verified on disk (key grep 1, record-id
grep 1). Transport: duckbrain remember CLI (no duckbrain MCP toolset in this
session); CLI printed its STALE BUILD banner (dist/ 4624s older than src/) —
transport stamp is the CLI's, not the MCP bridge's. Board commits path-limited: dogfood-log.md, board/tasks.jsonl,
board/events.jsonl, evidence file only — sibling wave artifacts
(waves/*.json, DRIVER-ripg.md) left unstaged.
## 2026-12-09 — fire 1 (tick memory-fabric-dogfood-2026-12-09-05-43-23)

Verdict: 🟡 PROMISING-BUT-ROUGH (unchanged in substance since 12-07: the durable
agent-tool workflow is still unreachable from sessions while the api_server
gateway (pid 2312001, started 2026-12-05 09:13:55) predates the deploy refresh
(2026-12-05 15:16) — MFP-066, owner-gated restart. Everything FILE-side works:
file parity all "same", fresh battery green on a clean machine.)

Tick label: memory-fabric-dogfood-2026-12-09-05-43-23

Promise statement: "A user can install memory-fabric as a Hermes memory provider
from the released wheel, activate it with one config key, and every session then
gets a 10-verb fabric tool surface (remember/update/forget/recall/reslice/budget)
backed by DuckBrain — with deploy-parity and served-surface probes telling the
operator when the served copy has drifted."

Top findings:
1. MFP-071 (NEW, P2): the new served-surface probe silently drops its documented
   gateway-age signal on a multi-gateway host — this host runs TWO Hermes
   gateways (default api_server pid 2312001 + --profile voice pid 1408255), so
   find_gateway_pid() returns None and the live census JSON carries
   gateway_pid/gateway_stale null with no disclosure; the operator also cannot
   tell which gateway the census session ran against, and the shortfall failure
   text never names the restart remediation. Evidence:
   .coding-hermes/evidence/memory-fabric-dogfood-2026-12-09-05-43-23/.
2. Install leg RAN for real (MFP-061 audit event 280): bunker-qa.sh on
   bunker-mvp, agent 0e25d8be, HEAD 2a2863a — fresh-install OK, lint OK, tests
   OK 894/894, chaos-resource PASS; single FAIL = ci-pass, attributed to the
   bunker host's cgroup refusing to start the act container (runc scope create),
   while hosted CI run 48220454765 is green at the same sha — harness/host
   finding, not product. Teardown verified (agent destroyed after a
   live_processes refusal, --force path).
3. Artifact-install walk (README "Activate from an artifact install", MFP-067
   doc) reproduced clean end to end in a scratch HOME: wheel carries
   plugin.yaml + LICENSE, plugin.yaml lands at the venv root exactly as
   documented, `hermes plugins list` shows the user install as "not enabled",
   config set activates it. One rig note, not a finding: re-running
   `hermes plugins list` AFTER `config set memory.provider` shows "enabled" —
   the doc's "not enabled" claim describes the pre-activation resting state and
   holds there.

Perf (step 2b, measured, no PERF row filed): the documented ops run
`bash scripts/check_deploy_parity.sh` (now including the served-surface census)
cost 98.9s; the bare probe `python3 scripts/check_served_surface.py` cost
168.2s cold; the floor is a bare `hermes -z "Reply OK"` session at 55.8s on the
same host. The census cost is the design (only a real session proves the served
surface) and no product-side fix was identified, so the measurement is recorded
here instead of a row. Time-to-first-success for the artifact path: ~4 minutes
of documented steps to a working `status` (scratch HOME), before the served
surface even matters.

Left behind: evidence dir
.coding-hermes/evidence/memory-fabric-dogfood-2026-12-09-05-43-23/ (probe JSON
with the null gateway fields, gateway census with both pids, wrapper output,
battery evidence 27 rows, artifact walkthrough, SHA256SUMS), board row MFP-071,
audit event 280 on MFP-061, DuckBrain run + slip-through records (namespace
memoryfabric). Foreman was not woken (scheduler mutation surface not needed;
MFP-071 dispatches on the next natural foreman tick).
## 2026-12-09 — fire 2 (tick memory-fabric-dogfood-2026-12-09-12-19-23)

Verdict: 🟢 THE DELTA HOLDS — zero new rows. The product moved exactly once since
fire 1 of today (MFP-071 landed as edbd481: gateway-ambiguity disclosure in the
served-surface probe, plus 14 lines of docs/deploy-parity.md §8 and 231 lines of
tests). This fire drove that changed behavior through all three documented entry
points on this host and every documented claim held. The headline promise is
unchanged in substance: file-side and install-side are green, but live sessions
still get 4 of 10 fabric tools (MFP-066, owner-gated gateway restart, blocked).

Tick label: memory-fabric-dogfood-2026-12-09-12-19-23
Delivery census: 1. One agent.turn_context at 07:19:30 local (12:19:30Z), session
a95000bc-0b49-412e-bc94-0b8979427b80, model morph-dsv41flash-1017; one state.db
`messages` stamp at 12:19:29Z in the same session. No duplicate delivery.

Family census (743 projects, paged by 200): memory-fabric-dogfood enabled (this
lane), memory-fabric-foreman enabled (tasks), -pm/-releng/-sync enabled,
memory-fabric-qa enabled=FALSE — auto-parked 2026-12-08T11:03:08Z for a 90.1%
tick failure rate (73/81, window 100). That is a mechanical QA-lane park, not a
target disablement; the governed lane and this lane are enabled, so the walk ran.
Disclosed here rather than read as a family stop.

Boundary + delta. Prior fire measured 2a2863a. `git diff --name-status
2a2863a..origin/main` over product paths = docs/deploy-parity.md,
scripts/check_served_surface.py, tests/test_check_served_surface.py — all from
edbd481. 354eab8 is board-only. Walked at 354eab8 from a fresh clone
(scratch, 0 dirty), on the three documented commands:

1. `python3 scripts/check_served_surface.py` — exit 1, 73.83 s. The two live
   gateways (1408255 --profile voice started 2026-12-01, 2312001 default
   api_server started 2026-12-05 09:13:55) no longer produce a SILENT null:
   gateway_pids [1408255, 2312001], gateway_identities ["pid 1408255: profile
   voice", "pid 2312001: default api_server"], age_notes states "gateway
   discovery ambiguous: 2 processes match 'gateway run' ... gateway-age signal
   skipped — pass --gateway-pid PID to disambiguate", census_gateway_pid 2312001
   / census_gateway_identity "pid 2312001: default api_server", and the shortfall
   payload carries remediation {fix: restart the gateway so it re-snapshots
   provides_tools (docs/deploy-parity.md §8), restart_candidates: both pids}.
   Advertised 10, served 4 (fabric_status/mount/unmount/write), missing 6 —
   the MFP-066 shortfall, unchanged.
2. `python3 scripts/check_served_surface.py --gateway-pid 2312001` — exit 1,
   34.21 s. The escape hatch the age_notes advertises: gateway_pid 2312001
   echoed, gateway_stale true, gateway_start_epoch 1796480035,
   restart_candidates narrowed to that pid. AC4's single-target path works.
3. `bash scripts/check_deploy_parity.sh` — exit 1, 41.86 s. stdout
   "DEPLOY-PARITY OK: deploy copy matches this checkout"; stderr "SERVED-SURFACE
   FAIL ... missing tools are in the report above" followed by the JSON with the
   new remediation block.

Two cosmetic observations, deliberately NOT filed: (a) the wrapper's own
human-readable FAIL line still names no restart step — the remediation lives only
in the trailing JSON, and MFP-071's AC3 wording ("the probe's (or wrapper's)
failure output names the documented fix") is satisfied by the probe payload, so
filing a sibling would re-litigate a judged row; the phrase "in the report above"
while the report prints below it is residue for a polish pass. (b) docs §8 says
gateway_identities carry "`--profile <name>`"; live strings read "profile voice".

Perf (step 2b, measured, no PERF row): 73.83 s bare probe (first run this fire),
41.86 s wrapper (file parity + second census), 34.21 s --gateway-pid (third
census) — all at or below the prior fire's 98.9 s / 168.2 s and above the 55.8 s
bare-session floor. The census cost IS the design (only a real session proves the
served surface), no regression appeared, and nothing here is slow enough that a
user would change behavior. No profile taken because no number justified one.

Install leg RAN for real (MFP-061 gets audit event 283 — boardctl minted 282 from the
pre-354eab8 board, which the foreman's RELEASE-009 create already owned, so the rebase
renumbered this fire's event to 283): `bunker-qa.sh status` →
bunker-mvp bunkerd=active docker=yes act=no uidmap=yes. A first launch with
BUNKER_QA_PROJECT_IDENTITY=memory-fabric was refused before any cell —
TARGET-INVALID, bare lane name vs origin-remote identity memory-fabric-plugin
(cheap, fail-closed, recorded). Relaunched with the resolved identity → agent
088b2253 @ bunker-mvp, ttl 4h, ledger
/tmp/bunker-qa-evidence-20261209T122609Z-402398.jsonl, every product cell
carrying tested_sha 354eab8; completion marker ~/qa-run.finished present (empty),
CELLS-DONE in ~/qa-run.log. 31 cells = 17 OK / 1 PASS / 2 FAIL / 2 UNVERIFIED /
2 SKIPPED / 4 N/A / 2 INFO / 1 WARN. Install claim: fresh-install OK (fresh venv
on a host that never saw the repo), lint OK (ruff rc=0), tests OK 904/904,
chaos-resource PASS (3 GiB cap). FAILs are harness class: ci-pass FAIL / ci-act
UNVERIFIED because act's container could not start (runc create failed, unable to
apply cgroup configuration, unable to start unit docker-15a1de94…scope) while the
agent-host native pytest returned rc=0 and hosted GitHub Actions run 48293271037
is success at the same sha; destroy-verify FAIL inside the battery (destroy
refused, live_processes: one sshd notty under uid 1909 left by this fire's own
inspection). chaos-corruption UNVERIFIED / chaos-errorpath INFO because no start
command exists (library shape); docker-deploy and chaos-shutdown SKIPPED by the
live-controller safety gate. TEARDOWN VERIFIED: `bunker destroy 088b2253 --force`
succeeded, `bunker list --status all | grep -c 088b2253` = 0, `bunker info
088b2253` = not_found.

Records this fire: evidence dir
.coding-hermes/evidence/memory-fabric-dogfood-2026-12-09-12-19-23/ (walk.md,
probe-live/probe-gwpid JSON+time, check-deploy-parity out/err/time, both launch
logs, collect log, battery-ledger-raw.jsonl, battery-tally.txt, SHA256SUMS);
board audit event 283 on MFP-061 (install evidence for the skip row, tasks.jsonl
untouched); DuckBrain record under memoryfabric/dogfood. No code, no row status,
no visibility or credential change. Pending inventory unchanged: MFP-061,
RELEASE-009, INT-GITREINS-002; blocked MFP-017, MFP-066, MFP-067, MFP-068,
MFP-069, MFH-013, MFP-042, RELEASE-001. No wave composed (WAVE_BUDGET 2 unused:
this lane files findings, it does not dispatch).

## 2026-12-09 — fire 1 (tick memory-fabric-dogfood-2026-12-09-18-46-37) — README CLI block walk; 2 rows (P2 recurrence + P3)

Verdict: 🟡 PROMISING-BUT-ROUGH — unchanged in substance. Product delta since fire 2 of
tick 2026-12-09-12-19-23 (354eab8 → 5a43ab6) is ZERO on product paths (three intervening
commits are board/releng records). This fire therefore did not re-run the probes or the
31-cell bunker battery fire 2 already ran against byte-identical code; it walked the one
documented surface neither fire of today had touched — the README **CLI block** — entirely
read-only, with every write confined to a scratch config root.

Top findings:
1. MFP-036-R2 (NEW, P2, RECURRENCE of the complete MFP-036): the README's documented
   `hermes memory-fabric --memory-tags project=…,mode=…` form (README CLI block line 213,
   no trailing subcommand) exits 0 after 54.55 s having started a full interactive Hermes
   chat session — "Available Tools" banner, "Welcome…", model line glm-5.3-flash — printing
   no JSON and writing no nonce, with stderr only "Warning: Input is not a terminal".
   The same argv plus a trailing `status` prints the nonce JSON and writes the 0600 pending
   file, and the standalone `python -m memory_fabric.cli` form does too in 0.17 s. MFP-036's
   fix and its AC3 pinned the WITH-subcommand shape; the doc's shape was never covered.
   `hermes memory-fabric --bogus-flag status` does exit 2 with launcher usage, so this is
   specific to the flag being consumed before plugin dispatch, not a generic unknown flag.
2. MFP-072 (NEW, P3): an explicit `--config-root` labels its values `settings_source:
   file-config-root` unconditionally (cli.py:260 class attribute + cli.py:420 overwrite),
   so a root holding zero files reports file-config-root for a base_url that is the manifest
   default — and `config show` prints that label beside `config_error: profile config not
   found` in the same payload. The default root (profile present, no settings.json) reports
   manifest-defaults. Tests only pin the label after a write-then-read cycle.

Contract checks that PASSED (recorded, no rows): one JSON object per command; rc 0 success /
1 typed refusal (`receipt` NO_RECEIPT_SOURCE) / 2 arguments refused (unknown key, invalid
value); `--profile coding` refused with exactly the documented `hermes profile create …`
message; `--fabric-profile` resolves under --config-root; `status` provably never probes the
network (base_url pointed at 10.255.255.1 → still ok in 2.61 s).

Observed, deliberately NOT filed: `config set layer.L2-project.ceiling 1100` on a root
without coding.yaml exits 1 CONFIG_NOT_FOUND while the adjacent `base_url` example exits 0 —
the refusal carries a copy-pasteable `cp <template> <coding.yaml>` hint, so it is a doc
ordering nit, not a defect.

Perf (step 2b, measured, no PERF row): `hermes memory-fabric status` 2.626 / 2.765 / 2.771 s
warm, 2.62 s on a fresh root; `config show` 2.69 / 3.12 s; `receipt` 3.54 / 3.57 s; launcher
floor `hermes --version` 0.42–0.51 s; plugin-only floor `python -m memory_fabric.cli status`
0.16–0.18 s. So ~2.2–2.4 s of the 2.6 s is Hermes launcher/plugin-dispatch import cost, not
plugin work; nothing is slow enough that a user would change behaviour and the excess is not
this repo's to fix. The one wait a user feels is the misroute (54.55 s + a paid session),
filed inside MFP-036-R2 rather than as a perf claim.

Install leg: NOT re-run this fire (host receipt added 19:06Z: `bunker-qa.sh status` ->
bunkerd=active docker=yes act=no uidmap=yes, rc 0 — the leg COULD have run). Fire 2 of today
ran the full 31-cell bunker battery at
354eab8 (fresh-install OK, lint OK, tests 904/904, chaos-resource PASS; teardown verified) and
product code is byte-identical since; MFP-061 remains the open SKIPPED-install-bunker row.
Re-running a battery over unchanged code would be a duplicate, not a fresh pass — so no
install-green claim is made for this tick and the skip row stands unmodified.

Records this fire: evidence dir .coding-hermes/evidence/memory-fabric-dogfood-2026-12-09-18-46-37/
(walk.md, 18 raw command records, bogus-flag out/err, tags-with-status out/err, SHA256SUMS);
board rows MFP-036-R2 + MFP-072 (pending, P2/P3); DuckBrain record under memoryfabric/dogfood.
No code, no row status change, no visibility or credential change. Pending inventory after
this fire: MFP-036-R2, MFP-072, MFP-061, INT-GITREINS-002, RELEASE-009, RELEASE-010.

## 2026-12-10 — fire 1 (tick memory-fabric-dogfood-2026-12-10-04-01-38) — preload seeder walked; 3 rows (1×P2 + 2×P3)

Verdict: 🟡 PROMISING-BUT-ROUGH on the seeder surface, with one value-breaking seam. Product
paths are byte-identical to the last fire (5a43ab6..9eab792 over `. ':!.coding-hermes'` is empty),
so this fire did not re-walk the README CLI block or the served-session surface; it walked the one
documented surface no prior entry mentions — the preload seeder `scripts/preload_projects.py`
(`docs/preload-taxonomy.md`) — read-only, no token, no `--apply`.

Top finding:
1. MFP-073 (NEW, P2): the seeder writes LANE-SLUG namespaces (auger-foreman, crier-qa,
   memory-fabric-foreman, …) while every session grades to the project FAMILY namespace through the
   live profile's 728-entry `projects:` alias map (config.py:78 rule; controller.py:949-956 applies
   it; live entry memory-fabric-foreman→memory-fabric at coding.yaml:514). 31/31 units and 123/123
   planned records land outside read scope. Deployed store corroborates: zero `/fabric/scoped/*`
   keys in the family namespaces memory-fabric/crier/auger/duckbrain/code-factory, while the lane
   namespaces hold 32/28/29/27/4. MFP-044 AC7 could not catch it — it proves recall by querying the
   SAME namespace the seeder wrote. docs §3.1 states the opposite example ("memory-fabric-foreman →
   itself").
2. MFP-074 (NEW, P3): manifest `docs` lists all candidates (duckbrain-qa 71, task-router-qa 69)
   while the seeded prd record indexes `documents[:10]` (preload_projects.py:552); neither artifact
   carries an indexed/available pair.
3. MFP-075 (NEW, P3): a hand-written completed row using the key `commit` is refused as "completed
   row without a commit" — the seeder reads `commit_hash` (:488, :738) and neither the message nor
   docs §4 names the field. Renaming the key seeds the row immediately.

Contract checks that PASSED (recorded, no rows): exit codes 0/2/3 on all eight documented refusals
(usage×2 rc 2, token×3 rc 3, bare invocation rc 0 dry-run, system-python rc 0, bad manifest dir
rc 0 with the parent created); the denylist contract verified end to end on a probe repo — a
fake `sk-…` in a completed row's title gives rc 4, status denylist_failed, finding
"denied content rule at offset 486 (secret-looking token)", and the token appears 0 times in stdout,
stderr and manifest; idempotent 60-row-bounded planning; 169 exclusions all "workdir is not a real
repository" as docs §3 requires.

Observed, deliberately NOT filed: refusal strings live on stdout for rc 3; `--help` prints bare
flags with no per-flag help (the docstring is collapsed into one paragraph); a git-worktree workdir
(`.git` as a FILE) is excluded with reason "workdir is not a real repository" (it is also under
`.hermes`, so the path denylist would exclude it anyway) — classification nit, not a defect.

Writer/reader arms NOT walked: `--apply` and `--verify` need a DuckBrain token; none was minted or
supplied, so the write and recall legs are UNVERIFIED this fire by construction and the seam proof
is plan/grade-level plus the deployed-store key census.

Perf (step 2b, measured, no PERF row): documented dry-run over the whole fleet 0.96 / 0.89 / 0.91 s
warm (maxrss ≈74 MB), 0.98 s on the first run in a different interpreter, covering 31 projects /
123 planned writes / 72 refusals / 170 exclusions. Nothing on this surface is slow enough that a
user would change behaviour; no profiler was justified.

Install leg: RUN this tick (not inherited, not skipped) — `bunker-qa.sh status` 04:12Z
`bunkerd=active docker=yes act=no uidmap=yes` rc 0, then `bunker-qa.sh run`: agent 5c70a7f4 on
bunker-mvp, 28 cells all carrying tested_sha=9eab79230f; fresh-install OK (memory-fabric-0.1.0 in a
py3.12 venv beside hermes-agent-0.19.0), lint OK (ruff rc 0), tests OK (904/904), chaos-resource PASS
(3G cap). Two FAILs, both harness-side and recorded as receipts: ci-pass (runc/cgroup refused the
act container — same cell class as MFP-054, new mechanism, noted there) and destroy-verify (teardown
leak: destroy refused while an agent sshd session lived; `bunker destroy --force` recovery run,
bunker-destroy-force.log). MFP-061 got a premise-check note: its spawn failure did not reproduce.

Records this fire: evidence dir .coding-hermes/evidence/memory-fabric-dogfood-2026-12-10-04-01-38/
(walk.md, manifest-run1..3.json, seam-proof.txt, probe-lane-scope-*.out, probe repro + probe repo
script, bunker-qa-run.log, bunker-qa-evidence.jsonl, bunker-destroy-force.log); board rows MFP-073
+ MFP-074 + MFP-075 (pending), notes on MFP-054 and MFP-061; DuckBrain record
memoryfabric /dogfood/2026-12-10/memory-fabric-dogfood-2026-12-10-04-01-38 (id
adaae2e9-68ce-48f4-9564-6e584a4e72e1, read back once on event/2026-12/current.jsonl).
Teardown leak recovered after the run: `bunker destroy 5c70a7f4 --server bunker-mvp --force`
completed (EXIT=0, ssh key removed) after the harness's own destroy refused on a live agent sshd
session — bunker-destroy-force.log carries both. No code, no row status change, no visibility or credential change.
Pending inventory after this fire: MFP-073, MFP-074, MFP-075, MFP-036-R2, MFP-072, MFP-061,
INT-GITREINS-002, RELEASE-009, RELEASE-010.

## 2026-12-10 — fire 1 (tick memory-fabric-dogfood-2026-12-10-16-42-43) — live-wire writer arm + served tools + fresh install battery; 2 rows (2×P3)

Verdict: 🟡 WORKS ON THE WIRE, STILL DELIVERS NOTHING TO A REAL SESSION. Product paths are
byte-identical to the 2026-12-10-04-01-38 battery tree (`git diff --name-only 9eab79230f..HEAD`
= 48 files, all under `.coding-hermes/`), so this fire did not re-walk the seeder. It walked the
one arm every prior fire left UNVERIFIED by construction — the live-wire WRITER path — with an
existing token (`~/.config/duckbrain/mf-probe-rw-token.json`, nothing minted), plus the four
fabric tools actually served to a live session, plus a fresh bunker install battery.

Top findings:
1. MFP-076 (NEW, P3): README:183/202 and the probe docstring promise that `--bootstrap` gives a
   freshly provisioned namespace "real content for the read mount to return". Measured: the
   bootstrap writes kind=raw_note under a hard-coded id (`mfh009-mint-probe-lesson`,
   probe_live_wire.py:104) while both shipped L2 rules select only `last_n_completed:5` and
   `kind:prd` (coding.yaml:32-33) — the same command's read detail says "matched kind=completed 4,
   kept 4". The re-run is a silent no-op: the stored row still carries 2026-12-06T02:14:36.890Z
   after two 2026-12-10 bootstraps, and the JSON names no record id and no created/unchanged
   flag. The positive prefetch (2584 chars) comes from records that were already in the namespace.
2. MFP-077 (NEW, P3): on an unscoped session fabric_mount ("mounts refused"), fabric_unmount
   ("unmount refused") and fabric_write ("write quarantined") state the refusal but never the
   cause, while fabric_status in the same process returns
   `unscoped_reason: "identity grade '' is not declared/verified"`. Three of four served tools
   withhold the diagnosis their sibling already computed.

Contract checks that PASSED (recorded, no rows): `python -m memory_fabric.cli status` rc 0 and
`hermes memory-fabric status` rc 0 with the SAME JSON object (no MFP-027 deploy lag); lane tag
arrival consumer leg — `MEMORY_FABRIC_TAGS='project=memory-fabric,mode=lane,grade=declared'`
gives scoped=true grade=declared, unset gives scoped=false with the typed reason; a layer-C
`.memory-fabric.tags` (project+mode, no env) still grades unscoped with "no lane tags" — the lane
path reads env/host tags, as docs/tag-arrival.md states.

Still zero memory in a real session (receipt, NOT a row): this api_server lane session reports
unscoped on all four fabric tools because MEMORY_FABRIC_TAGS is absent from the scheduler-spawned
environment 9 days after MFH-011 closed. That is MFH-013's blocked premise (cross-board
SCHED-GAP-17126).

Perf (step 2b, measured, no PERF row): wire mount+read 0.17/0.18/0.21 s warm, 0.30 s cold with a
bootstrap write, maxrss ~28 MB; direct CLI status 0.12-0.13 s. `hermes memory-fabric status` costs
3.77/4.71 s and ~155 MB RSS, but ~3.6 s is Hermes launcher boot, not plugin work — a launcher
number, not this project's finding. Nothing on this surface is slow enough that a user would
change behaviour; no profiler was justified.

Install leg: RUN this tick, not inherited. `bunker-qa.sh status` 16:56:41Z `bunkerd=active
docker=yes act=no uidmap=yes` rc 0; launch 16:57:25Z agent 05db0783 on bunker-mvp; collect
17:06:31Z (31 evidence rows: 17 OK / 5 N/A / 2 SKIPPED by the live-host safety gate / 1 PASS /
2 INFO / 1 WARN / 1 UNVERIFIED / 2 FAIL). Product scope all green on a clean machine:
fresh-install OK, lint OK (ruff rc 0), tests OK (904/904), chaos-resource PASS (3G cap). Two
harness-side FAILs, receipts not rows: ci-pass dies in runc cgroup scope creation
(`unable to start unit docker-<id>.scope`) while native `pytest -x -q` is rc 0 — the MFP-054 cell
class; destroy-verify leaked agent 05db0783 (destroy rc 1 ×3), recovered with
`bunker destroy 05db0783 --server bunker-mvp --force` (EXIT 0, SSH key removed) — the same
teardown-leak class as the 04:01 fire, now on two consecutive batteries.

Lane hygiene disclosed, not filed: the lane brief's "Target workdir /home/kara/wojons/memory-fabric"
does not exist (scheduler row: stand-in + /home/kara/memory-fabric-plugin). And
`.coding-hermes/evidence/memory-fabric-dogfood-2026-12-10-10-36-29/` is an untracked, unrecorded
fire (4 probe outputs at 10:39Z, no log entry, no commit, no rows) — left untouched.

Records this fire: evidence dir .coding-hermes/evidence/memory-fabric-dogfood-2026-12-10-16-42-43/
(walk.md, 01-census.tsv, 02-cli-status.json, 03-lane-scope-noenv.json, 04-lane-scope-env.json,
05-layerC-scratch.json, 06-wire-bootstrap.json + .time, 07-wire-warm.txt,
08-store-bootstrap-row.json, 09-mount-details.txt, 10-mcp-refusals.md, 11-perf.txt,
12-install-battery-cells.tsv); board rows MFP-076 + MFP-077 (pending) with task_created events
290/291; durable battery copy ~/.hermes/qa/evidence/memory-fabric/qa-20261210T170631Z/
(SHA256 d32cdc4b…). No code change, no existing row edited, no visibility or credential change,
nothing minted.
Pending inventory after this fire: MFP-076, MFP-077, MFP-073, MFP-074, MFP-075, MFP-036-R2,
MFP-072, MFP-061, INT-GITREINS-002, RELEASE-009, RELEASE-010.
