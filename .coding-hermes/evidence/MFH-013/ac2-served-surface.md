# MFH-013 AC2 — real-session seat proof: served surface + restart gate

Measured 2026-12-07T11:1xZ (UTC), worktree wt/MFH-013 at base eca0e1d.

## Session under probe

- Spawn mechanism: one real fresh one-shot session, `hermes -z "<probe>"`, cwd
  = scratch project workdir `/home/kara/.hermes/cache/scratch/mfh013-seat-4f7a2c`
  carrying ONLY a `.memory-fabric.tags` declaration file:
  `project=mfh013-seat-4f7a2c / mode=lane / grade=declared`.
- No `MEMORY_FABRIC_TAGS` and no `MEMORY_FABRIC_PROJECTS_PATH` in the child env
  (`env -u` both). Raw transcript: `ac2-real-session-probe.log`.
- Served session id: `local-da3569dce771b243d2f720325e004b0cbb571edcf147b2d62cd2b4c6b6fdc014`.

## Served fabric tool surface (verbatim from the probe reply)

    fabric_status, fabric_mount, fabric_unmount, fabric_write   (4 verbs)

HEAD surface (`memory_fabric/tools.py::tool_names()`, = `provides_tools` in
plugin.yaml, parity-tested):

    fabric_status, fabric_mount, fabric_unmount, fabric_reslice, fabric_write,
    fabric_remember, fabric_update, fabric_forget, fabric_recall, fabric_budget  (10 verbs)

**The served surface does NOT equal HEAD's surface: it is stale** — it is the
pre-MFP-043 4-verb surface (no `fabric_reslice`, no durable CRUD, no budget).

## RESTART GATE (named, per AC2 FAILIF)

- Gateway process: `hermes gateway run`, pid 2312001, started
  **2026-12-05 09:13:55 local (America/Bogota, -05) = 2026-12-05T14:13:55Z**
  (`ps -o lstart= -p 2312001`; UTC conversion `date -u -d @1796480035`).
- Deployed plugin copy at `/home/kara/.hermes/plugins/memory-fabric` was synced
  to HEAD parity AFTER that: `scripts/check_deploy_parity.sh` re-run at
  2026-12-07T11:12Z → `DEPLOY-PARITY OK: deploy copy matches this checkout
  (eca0e1d)`; on-disk mtimes: `controller.py` 2026-12-06 10:26 local
  (= 2026-12-06T15:26:02Z), `tag_arrival.py` 2026-12-05 15:15 local.
- **The gateway process predates the deploy sync by ~25 hours.** The plugin
  module the gateway imported at start is the pre-sync snapshot, and that is
  exactly what the probe's 4-verb surface shows. The full 10-verb HEAD surface
  (and any layer-C seat behaviour of the current tree) cannot be served by any
  real session until the gateway process is restarted. No restart was
  performed in this row — the gateway is shared fleet infrastructure and
  restarting it is owner-gated.

## Seat grade in the real session (verbatim)

    {"status": "ok", "ok": true, "tool": "fabric_status", "scoped": false,
     "grade": "unknown",
     "unscoped_reason": "identity grade '' is not declared/verified — session unscoped (fail-closed)"}

Note the reason shape: `grade ''` — the merge arrived EMPTY. A declaration
file that had been read would have supplied `grade=declared` and the chat gate
would then report `identity incomplete, missing chat_id, thread_id` instead.
So in this real session the layer-C file was not consulted at all (cwd-relay +
stale served snapshot are the candidate causes; the served copy predates the
parity sync, so which of the two dominates cannot be separated until the
gateway restart gate above is cleared). Finding recorded in `NOTES.md` →
SCHED-GAP-17126. No identity was minted to force a scoped verdict.
