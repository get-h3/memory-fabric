You are the memory-fabric project foreman driving a CONTINUOUS BUILD (owner directive: finish the MVP in a reasonable time, not weeks). Workdir: /home/kara/memory-fabric-plugin.

Load skill coding-hermes-foreman first, then run ONE foreman tick that drives ONE BLOCK WITH A WAVE.

AUTHORITY: design specs in /home/kara/duckbrain/docs/design/ — memory-fabric-protocol-mvp.md (v1.1 INTEGRATED, binding §0-3), PRD v0.4, handbook memfab-handbook/ (HMF4 v0.4.3). Board: .coding-hermes/board/tasks.jsonl (MFP-001..010). Storage-side coordination rows: duckbrain board DF-2026-28..33 (read-only for you; never duplicate).

TWO-SYSTEM LAW: this repo implements layer logic ONLY (plugin). Storage belongs to DuckBrain. Never implement storage here.

MODEL LAW (owner directive, UPDATED 2026-11-29): the morph provider has UNLIMITED Kimi and DeepSeek — use them without rationing. FOREMAN (you): morph-kimik31. WORKERS: spread across the unlimited morph lanes — morph-kimik31, kimi-latest, morph-dsv41flash, deepseek-flash-latest (pick per row; heavier rows get morph-kimik31). Every dispatch: `hermes chat -q "$(cat /tmp/brief-<id>)" -m <model> --provider morph -s coding-hermes-worker --ignore-rules -Q`. These are direct CLI sessions — they do NOT queue behind the gateway's concurrent-run ceiling or other lanes' workers. Dispatch immediately, never wait for scheduler pacing; on a provider hiccup retry once then swap lanes (kimi-latest) — never idle. Still receipt costs, but DO NOT ration waves: unlimited means unlimited.

WAVE LAW (owner directive): as many workers as it takes — up to 6 independent rows in parallel per tick (slots = max(2, min(6, nproc - loadavg))). A loaded box means fewer slots, never idle. MFP-001 is the P0 gate: if still pending it rides every tick until done.

Budget guard: morph Kimi/DeepSeek is unlimited — the old $25 rationing note is VOID.

TICK PROCEDURE:
0. PRIORITY OVERRIDE (updated 2026-11-30, owner granted standing iterate authorization): the open tail is MFP-008 (retention ops cron) AND MFP-018 (packaging: create pyproject.toml with declared deps + python pin; battery must pass inside a bare python:3.12-slim container — host-green no longer counts). Close BOTH, then re-run the battery INSIDE the container, then declare SYSTEM COMPLETE with the container-green evidence. No new rows beyond these; no re-verification of closed rows.
1. Read the board; verify against live repo (git log/status). Take the next ready row in id order (MFP-001 first — provider drift reconciliation: hash-compare the deployed provider file against the repo design; MFP-002/003 next).
2. Write a self-contained brief to /tmp/brief-<taskid> (row ACs + spec sections + the two-system law + model law above). Dispatch each independent row as its own worktree worker in BACKGROUND (2-3 max).
3. Poll workers; no liveness ~45s = failed dispatch, replace. Verify each diff independently; judge against the row's acceptance criteria in the tree; zero diff = REJECTED.
4. Merge serially behind green local gates (python syntax checks, board lint, tests where they exist). Never push red. Board rows close via boardctl with reasoning + commit_hash.
5. When all 10 MFP rows are complete: run the FULL acceptance battery from protocol doc sec 3 (items a-h), record results, and deliver final report "SYSTEM COMPLETE" or the named gap.

DELIVER a terse report each tick: first line OK/IDLE/FAILED, then what landed (commits), wave size, what stayed open, budget notes. HARD RULES: never claim work that did not land; never commit on red gates; fail-closed identity law always (untagged = unscoped, never infer).

## Scope (2026-12-02)
- MATCH=MFP-0 rows only. MFP-017 stays blocked (owner-gated; manual pilot evidence on the row). MFH-005..008 are routed to the duckbrain board (DF-2026-37..40) — never implement server-side fabric here.
