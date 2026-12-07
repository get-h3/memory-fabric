# MFP-066 evidence — served-session tool surface vs deployed plugin (2026-12-07)

Tick: memory-fabric-dogfood-2026-12-07-16-09-58 (dogfood lane, read-only on code/board
except this new row + records). Walked tree: HEAD 2faf230e52e29aa41e03fcd53b543abb65c0756a
(main == origin/main at probe time).

## The census

| Surface | Measured | Source |
|---|---|---|
| plugin.yaml `provides_tools` (repo AND deploy copy, byte-equal) | 10 tools: fabric_status, fabric_mount, fabric_unmount, fabric_reslice, fabric_write, fabric_remember, fabric_update, fabric_forget, fabric_recall, fabric_budget | `sync_plugin_deploy.py` verify: status ok, 21/21 files same, unequal [] on HEAD 2faf230 |
| Deploy-dir file freshness | plugin.yaml mtime 2026-12-05 15:16:50; flat tools.py mtime 2026-12-05 15:16 (MFP-041 refresh) | stat on ~/.hermes/plugins/memory-fabric/ |
| Serving gateway process | pid 2312001, started Sat Dec 5 09:13:55 2026, listening 127.0.0.1:8642 | ss -tlnp + ps -o lstart -p 2312001 |
| Session-visible fabric tools (this api_server session, live) | exactly 4: fabric_status, fabric_mount, fabric_unmount, fabric_write | session toolset census |
| Deferred-tool catalog matches for fabric_remember/update/forget/recall/budget/reslice | 0 matches | tool_search "fabric remember update forget recall budget reslice" |

Timeline: gateway start (12-05 09:13:55) < deploy refresh landing the CRUD schemas
(12-05 15:16) < CRUD/profile/retention feature commits (12-05 11:57–15:08, MFP-043/045/046)
< this tick (12-07 16:09). The gateway serves the plugin-tool snapshot taken at process
start, so the 6 new verbs have been unreachable by every live session for ~2 days despite
green file parity.

## Real-use confirmation

- `fabric_status` from the live session: works; correctly reports unscoped fail-closed
  (identity grade '' not declared → session unscoped).
- `fabric_write` from the live session (unscoped): status quarantined, ok:false,
  "session unscoped — write quarantined (fail-closed)". Legacy surface functions.
- `fabric_remember` etc.: not callable from any session — absent from the served toolset.
- docs/full-memory-system.md (§2 capability table, corrected 2026-12-06) already flags the
  agent-tool verb leg as "still not independently live-proven (MFP-062)"; this census is
  the live WHY: the verbs exist in code and plugin.yaml but the serving process predates
  them.

## Separation from neighboring rows

- MFP-027 / MFP-027-R2 / MFP-041: deploy-copy FILE drift — fixed; parity green today.
- MFP-053: CI wiring of the file-parity check — green; cannot detect this class.
- MFH-013: seat-proof leg, blocked partly on the same owner-gated gateway restart; does
  not own served-surface detection or the deploy-docs restart note.
- This row owns: detection mechanism (served-surface probe) + docs (restart requirement)
  + post-restart 10/10 spot proof.

## Companion measurements this tick (no rows; receipt only)

- MFH-012 fix verified live: `probe_record_kind_enum.py --namespace memory-fabric-foreman
  --token-file ~/.config/duckbrain/mf-probe-rw-token.json` → GREEN (201/201/201 creates,
  200/200/200 readbacks, completion → 400 KIND_NOT_IN_ENUM), wall 0.56s. Leaves the 3
  labeled mfh012-kind-* probe rows in memory-fabric-foreman (committed replay-tool design).
  Probe token value accidentally echoed to terminal output by the operator's shell
  expansion during env check (probe-rig error, not product behavior; token not propagated
  to any file).
- MFH-012 pin red/green: scratch git-archive HEAD tree + uv sync: test_profiles 37 passed;
  mutation (drop 'completed' from review.yaml write kinds) → test_shipped_profiles_write_
  kinds_match_the_documented_policy FAILED (test_profiles.py:465); reverted → 37 passed.
- Happy-path perf pairs: probe_live_wire.py 0.52s wall (prior fire 3.01s — remote-bound
  wait now warm; bounding pair logged, no row). CLI status via hermes launcher 3.99s cold
  / 3.94s warm vs bare `python3 -m memory_fabric.cli status` 0.36s (and 0.23s in the fresh
  scratch install) — ~3.6s lives in the Hermes launcher, not this product; attribution
  outside repo, no row. prd-on-load read that 500'd in the 12-06 fire now returns 200.
- Install-bunker leg: SKIPPED — `bunker-qa.sh status` refused by the harness lifecycle
  guard ("scan budget exhausted (remote reads at depth 1)"), nothing executed. Same class
  as MFP-042 (blocked) / MFP-061 (pending, routed bunker-ops, review 2026-12-20); receipt
  for those owners, no new row. Local fresh-install arm PASSED: git archive HEAD → uv
  sync --extra dev clean → CLI status ok 0.23s.
