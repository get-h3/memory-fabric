# Dogfood walk — memory-fabric — tick memory-fabric-dogfood-2026-12-10-16-42-43

Tree: /home/kara/memory-fabric-plugin, HEAD 11394a1 (branch main, dirty: untracked
DRIVER-ripg.md + the unrecorded evidence dir of tick ...10-36-29, both pre-existing).
Product paths byte-identical to the battery-tested tree 9eab79230f:
`git diff --name-only 9eab79230f..HEAD` = 48 files, every one under `.coding-hermes/`.
Live daemon: DuckBrain :3000. Credentials: existing token files only; nothing minted.

## Preflight / lane topology

Scheduler census (2000-row request returned 500 of 743; the family below was fully covered):

    01-census.tsv
    memory-fabric-dogfood   /home/kara/.hermes/stand-in/dogfood/memory-fabric   enabled
    memory-fabric-foreman   /home/kara/memory-fabric-plugin                     enabled (governing lane)
    memory-fabric-pm        .../stand-in/pm-lane/memory-fabric                  enabled
    memory-fabric-qa        .../stand-in/pm/memory-fabric     DISABLED: "failure rate 90.1% (73/81 ticks, window 100, threshold 0.90)"
    memory-fabric-releng    .../stand-in/releng-lane/memory-fabric              enabled
    memory-fabric-sync      .../sync-workdirs/memory-fabric-sync                enabled

The lane prompt's "Target workdir: /home/kara/wojons/memory-fabric" does not exist; the
scheduler row's workdir is the stand-in and the product checkout is /home/kara/memory-fabric-plugin.
Reported as a prompt defect (not a row, per references/stand-in-lane-topology.md).

Board canonical copy: /home/kara/memory-fabric-plugin/.coding-hermes/board/ (git-backed; the
stand-in's `.coding-hermes/board` is a symlink to it). 102 rows / 9 pending before this fire.

Records-honesty note: `.coding-hermes/evidence/memory-fabric-dogfood-2026-12-10-10-36-29/` is
untracked and unrecorded — a fire at 10:39Z ran `probe_live_wire.py` (4 probe outputs on disk)
but produced no dogfood-log entry, no commit and no rows. Left untouched; disclosed here.

## Surfaces walked this fire (fresh: no prior entry uses them together)

1. `python -m memory_fabric.cli status` (direct CLI) — rc 0, one JSON object
   (02-cli-status.json). `hermes memory-fabric status` (documented launcher form) — rc 0,
   same object, so no MFP-027-class deploy lag.
2. Lane tag arrival, consumer leg: probe_lane_scope with and without MEMORY_FABRIC_TAGS
   (03/04). Unset -> scoped=false "no lane tags"; set -> scoped=true grade=declared.
   Layer C alone (`.memory-fabric.tags` = project+mode in a scratch cwd, env unset) -> still
   scoped=false "no lane tags" (05) — the lane grade path reads env/host tags, not the file.
3. Live-wire writer arm (previously UNVERIFIED by construction — no token): 
   `probe_live_wire.py --bootstrap memory-fabric-foreman` rc 0, 0.30 s, mounted=2,
   prefetch 2584 chars (06), plus the stored record read back on disk (08).
4. Live-wire reader timing, 3 warm runs (07) and CLI status timing (11).
5. The four fabric tools actually served to a live session: status / mount / unmount / write,
   verbatim refusals (10).
6. Install leg: FRESH bunker battery this tick (below).

## Findings filed (2 rows)

- MFP-076 (P3): README's fresh-namespace bootstrap cannot supply mount content. --bootstrap
  writes kind=raw_note under a hard-coded id while the shipped L2 rules select only
  last_n_completed / kind:prd; a re-run is a silent no-op (row timestamp still
  2026-12-06T02:14:36.890Z after two 2026-12-10 runs).
- MFP-077 (P3): fabric_mount/unmount/write refusals carry no cause or remedy on an unscoped
  session while fabric_status names it; three tools disagree with the fourth.

## Measured, deliberately NOT filed

- Memory delivered to a real lane session: still ZERO. This session's four fabric tools all
  report unscoped because MEMORY_FABRIC_TAGS is absent from the scheduler-spawned environment
  9 days after MFH-011 closed. That is MFH-013's blocked premise (cross-board
  SCHED-GAP-17126) — receipt, not a new row.
- Perf (step 2b): wire mount+read 0.17/0.18/0.21 s warm, 0.30 s cold with a bootstrap write,
  maxrss ~28 MB; direct CLI status 0.12-0.13 s. `hermes memory-fabric status` costs 3.77/4.71 s
  wall and ~155 MB RSS, but ~3.6 s of that is Hermes launcher boot, not plugin work — a
  launcher number, not a memory-fabric PERF row. Nothing here is slow enough that a user
  would change behaviour, so no profiler was run.
- Install battery FAILs are harness-side, not product: ci-pass fails in runc cgroup scope
  creation (`unable to start unit docker-<id>.scope`) with the native host `pytest -x -q`
  rc 0 — the MFP-054 cell class; destroy-verify leaked agent 05db0783 (destroy rc 1 x3),
  recovered with `bunker destroy 05db0783 --server bunker-mvp --force` (EXIT 0, SSH key
  removed). Both are receipts for the owning class, not product rows.

## Install leg (fresh, not inherited)

`bash bunker-qa.sh status` 16:56:41Z -> `bunkerd=active docker=yes act=no uidmap=yes` rc 0.
Launch 16:57:25Z -> agent 05db0783 on bunker-mvp. Collect 17:06:31Z -> 26 agent rows,
31 evidence rows total; tally: 17 OK, 5 N/A, 2 SKIPPED (safety gate: controller is the live
Hermes host), 1 PASS, 2 INFO, 1 WARN, 1 UNVERIFIED, 2 FAIL.
Per-cell, product scope:
  fresh-install OK  (pip install into a py3.12 venv on the agent)
  lint          OK  (ruff check . rc 0)
  tests         OK  (pytest -x -q rc 0, 904/904)
  chaos-resource PASS (survives 3G ulimit cap)
  ci-pass       FAIL (harness: runc/cgroup scope; native pytest rc 0)
  ci-act        UNVERIFIED
  destroy-verify FAIL (teardown leak; recovered by hand, above)
Evidence: .coding-hermes/evidence/.../12-install-battery-cells.tsv and the durable copy
~/.hermes/qa/evidence/memory-fabric/qa-20261210T170631Z/ (EVIDENCE-SHA256 d32cdc4b...).

## Boundaries (what this fire does NOT prove)

- The writer arm was exercised through the shipped probe script, not through a user CLI verb;
  `fabric_remember`/`fabric_write` on a SCOPED session remain unexercised (the served copy in
  a live session is unscoped, and the plugin's own tools refuse before any wire call).
- The fresh-namespace premise of MFP-076 is argued from the shipped rules + the read detail of
  the same command, not from a namespace provisioned today: no new namespace/token was created.
- Bunker host state after the manual destroy was not re-verified beyond the destroy receipt.
