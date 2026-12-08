# Records-only receipt — tick memory-fabric-dogfood-2026-12-07-22-23-35 (fire 1)

Classification: RECORDS-ONLY. Product tree unchanged since the same-day earlier fire
(memory-fabric-dogfood-2026-12-07-16-09-58, walked at 2faf230): `git diff --name-only
2faf230..7e8813f` over product paths (memory_fabric/, tests/, profiles/, plugin.yaml,
scripts/, pyproject.toml) is EMPTY. The raw delta is records + releng only:
.coding-hermes/board/*, .coding-hermes/dogfood-log.md, .coding-hermes/evidence/MFP-066/*,
docs/release-readiness.md. Zero rows filed; no existing row edited; no event appended.

## AC-pin decay on MFP-066 (the one row the earlier fires filed; now in_progress)

- Serving gateway: pid 2312001 STILL `started Sat Dec  5 09:13:55 2026` (ps -o pid,lstart -p 2312001) — never restarted; MFP-066 premise intact.
- This session's served fabric tools: 4 legacy verbs (fabric_status/mount/unmount/write); `tool_search` for "fabric remember update forget recall budget reslice" → 0 matches in both queries. Unchanged from the filed census.
- File parity at HEAD: `python3 scripts/sync_plugin_deploy.py` → status "ok", 21/21 files "same", "unequal": [], "missing_deploy_parts": [], "extras": [].

## Install leg

- Bunker arm SKIPPED (not silent): `bash ~/.hermes/scripts/bunker-qa.sh --project memory-fabric --install` was REFUSED by the harness lifecycle guard before anything executed: "Blocked: the lifecycle guard could not scan this command or referenced script: the scan budget was exhausted (remote reads at depth 1)." Identical class to the prior fire's fresh evidence (same day). Owner rows: MFP-061 (pending, routed bunker-ops) and MFP-042 (blocked) own this cell class — receipt material for them, no new row.
- Local fresh-install arm PASSED: `git archive HEAD | tar -x` into /home/kara/.hermes/cache/scratch/mf-df-2026-12-07-22-23-35; `uv sync --extra dev --quiet` 1.026s (all wheels cached); `.venv/bin/python3 -m memory_fabric.cli status` rc 0, JSON status payload, enabled true.

## Perf (Step 2b) — no user-noticeable cost; no PERF rows filed

- CLI status (fresh install scratch venv): 0.289s cold / 0.151s warm (prior fire: 0.23s from fresh install, 0.36s warm — same class).
- Happy path wire probe at HEAD: `.venv/bin/python3 scripts/probe_live_wire.py memory-fabric-foreman` → rc 0, scoped:true, grade declared, mounts 2, prefetch 2584 chars, wall 0.394s warm (prior fire 0.52s — same class, remote-bound wait warm both).
- Everything above is sub-second; nothing a real user would notice as slow. Filing a PERF row here would devalue real ones.

## Board state observed (not modified)

- Board 89 rows: 83 complete, 4 blocked (MFP-017, RELEASE-001, MFP-042, MFH-013), 1 pending (MFP-061), 1 in_progress (MFP-066).
- Foreman wave manifest memory-fabric-foreman-2026-12-07-22-08-12 (present in workdir, dispatched_at 2026-12-07T22:35:00Z) dispatched a worker on MFP-066 into /home/kara/worktrees/memory-fabric-plugin-MFP-066 (base 7e8813f). The dirty .coding-hermes/board/tasks.jsonl, events.jsonl and untracked wave manifest + DRIVER-ripg.md belong to that wave and were left untouched by this lane.
- Scheduler family census: memory-fabric-foreman enabled, memory-fabric-dogfood enabled; memory-fabric-qa disabled (not probed, not owed).
