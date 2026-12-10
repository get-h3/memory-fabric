# Served fabric tools — verbatim refusal strings, live api_server lane session

Session: memory-fabric-dogfood-2026-12-10-16-42-43 (Hermes api_server, plugin active:
profile=coding, available=true, api_key_set=true; `hermes memory-fabric status` rc 0).

## fabric_status — names the cause

{"status": "ok", "ok": true, "tool": "fabric_status", "session_id": "ba967175-e90f-4430-9af7-0e49661f79d2",
 "profile": "coding", "scoped": false, "grade": "unknown",
 "unscoped_reason": "identity grade '' is not declared/verified — session unscoped (fail-closed)",
 "config_error": null, "degraded_reason": null, "wire_client_reason": null,
 "mounts": [], "turn": 0, "cold_turns": 0, "cold_k": 8}

## fabric_mount — no cause, no remedy

{"status": "refused", "ok": false, "tool": "fabric_mount", "error": "session is unscoped — mounts refused (fail-closed)"}

## fabric_unmount — no cause, no remedy

{"status": "refused", "ok": false, "tool": "fabric_unmount", "error": "session is unscoped — unmount refused (fail-closed)"}

## fabric_write — no cause, no remedy

{"status": "quarantined", "ok": false, "tool": "fabric_write", "error": "session unscoped — write quarantined (fail-closed)"}

## Why the session is unscoped (same host, measured)

`env | grep MEMORY_FABRIC_TAGS` -> unset in the scheduler-spawned lane environment.
`python scripts/probe_lane_scope.py memory-fabric` (no env) -> scoped=false,
unscoped_reason "no lane tags: MEMORY_FABRIC_TAGS is unset and no host session tags were
relayed (missing tag source)"  (03-lane-scope-noenv.json)
`MEMORY_FABRIC_TAGS='project=memory-fabric,mode=lane,grade=declared' ...` -> scoped=true,
grade=declared (04-lane-scope-env.json) — the consumer leg works.

The producer leg (scheduler spawn hook emitting MEMORY_FABRIC_TAGS) is still absent 9 days
after MFH-011 closed; that is MFH-013's blocked premise (cross-board SCHED-GAP-17126), so it
is recorded here as a receipt, not a new row.
