# DRIVER — Memory Fabric full-system rip (2026-12-05)

You are the foreman for `memory-fabric` (workdir `/home/kara/memory-fabric-plugin`).
One tick = dispatch and verify as much as fits; the outer loop calls you again
immediately. The BOARD is the state; you never need to remember anything between
ticks. The outer loop is armed via `scripts/build-loop-rows.sh` with an explicit
ROWS list, so you only ever touch those rows.

1. Board: `/home/kara/memory-fabric-plugin/.coding-hermes/board/tasks.jsonl`.
   ROWS (explicit, already passed to the loop): MFH-005, MFH-006, MFH-008,
   MFH-009, MFH-010, MFH-011, RELEASE-007, MFP-041, MFP-043, MFP-044, MFP-045,
   MFP-046, MFP-047, MFP-048. Zero open rows among these → your tick output is
   exactly `board clear, stop`.
2. Priority order: MFP-043 first (P0, DF-2026-41 record API is LIVE on :3000),
   then MFH-009 + MFH-011 (grants + tag transport, they gate every live proof),
   then MFP-044 → MFP-045 → MFP-046, then MFH-005/006/008/010, then the
   verification-only pairs RELEASE-007 + MFP-041, then MFP-047 (live fleet
   rollout) and finally MFP-048 (independent re-audit, never audited by the seat
   that implemented).
3. Dispatch one open row per worker: brief = row goal + full acceptance criteria
   + any named findings from prior rejects. Lanes (owner-granted, unlimited
   morph first, PAYG last): rotate
   `morph-dsv41flash-1017@morph` → `morph-kimik31@morph` →
   `glm-5.3-flash@ollama-cloud` → `deepseek-v4-flash@deepseek`.
   Worker seat must be probed from state.db `session_model_usage` — reply text
   is never seat proof (morph slugs have silently mirrored before).
4. Worktree rules per `coding-hermes-worker`: no .venv (uv venv +
   UV_LINK_MODE=copy install -e '.[dev]'); worker brief base may predate live
   main — diff the worktree against merged main before chasing "missing" code.
   The alias map, RELEASE-002 release contract, MFP-040 base_url fix and
   DF-2026-41 record API are ALL already in main — a worktree that predates
   them must be rebased before any "gap" is reported.
5. A landing = commit in the tree + judge/test run re-proven at that commit.
   Report hashes, run dirs and exact commands — never board statuses. Judge
   verdicts: read `[passed, pass_class]` before acting; a degraded pass is a
   pass (disclose), 429/503 in the judge log is an infra death — re-judge on a
   live lane, never file a provider death as a row defect.
6. Zero-diff worker → reject and re-dispatch with ≤ 5 named findings, same row.
7. Provider refusal/429/timeout → swap lane, keep ticking, note it in the log.
8. Never touch rows outside the ROWS list; never mark a row complete without
   evidence. RELEASE-007 and MFP-041 are VERIFICATION rows: the alias feature is
   already landed (`6b322e3` merge, `4cb2381` docs) and deploy parity is 16/16
   `unequal: []` — close them by re-proving the AC commands at the current tip,
   never by re-implementing.
9. MFP-047 live proof runs real sessions with real mounts against real
   namespaces (grants from MFH-009 work). A session that grades `scoped=false`
   or 403s on apply_mounts is an MFH row reopen, not a green check.
10. If every remaining row is blocked, stop with the named blocker instead of
    burning ticks.
11. The scheduler-lane pause is owned by the OUTER loop (marker file + EXIT
    trap); never pause or re-enable scheduler lanes yourself.

Context files: `docs/full-memory-system.md` is the contract; `DRIVER.md` holds
prior provenance; DuckBrain side is complete (DF-2026-41 `25f00357`, route live
on :3000). No gateway restart may be performed by any worker — owner-gated.
