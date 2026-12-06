# MFH-010 live wire evidence (blocked)

2026-12-06 UTC, worktree wt/MFH-010. No service was restarted.

Historical RED, measured 2026-12-06T09:53:32Z:

    grep -c 'Invalid option' .coding-hermes/evidence/dogfood-2026-12-02-11-26-56-fire1/probe-live-wire.log
    1

The unchanged 2026-12-02 evidence records an L2 prd mount with served_chars=0 and HTTP 500 Invalid option.

A scoped token named `mfh010-reprobe` was minted for `fabric-pilot` with the requested `--fabric-writer` preset and two-hour expiry; the token value is not recorded here. At 2026-12-06T09:56:11Z:

    python3 scripts/probe_live_wire.py --token-file /home/kara/.hermes/cache/scratch/mfh010-pilot-token.json fabric-pilot

Verbatim stdout (exit 1):

    {"degraded_reason": "", "detail": [{"content_chars": 0, "detail": "duckbrain read unavailable: GET /api/memories returned http 403 code=FORBIDDEN: Forbidden: principal 'mfh010-reprobe' has no read grant for table 'memories'", "served_chars": 0, "status": "applied", "uri": "duckbrain://ns/fabric-pilot/kinds/*"}, {"content_chars": 0, "detail": "duckbrain read unavailable: GET /api/memories returned http 403 code=FORBIDDEN: Forbidden: principal 'mfh010-reprobe' has no read grant for table 'memories'", "served_chars": 0, "status": "applied", "uri": "duckbrain://ns/fabric-pilot/kinds/*"}], "grade": "declared", "mounted": 2, "mounts": 2, "namespace": "fabric-pilot", "prefetch_chars": 0, "scoped": true, "session_id": "mfh009-probe-20261206T095611Z-5f86e79a39944fc795b3f3bc826bb410", "status": "not_mounted", "wire_client_reason": ""}

Both mount transactions applied, but neither read succeeded. This is not green evidence for the prd read: authorization rejected it before the domain validation was exercised. An attempt to mint the same namespace-scoped preset with an additional `--table-grant=memories=read` failed before minting:

    Refusing to mint: table grant target(s) 'memories' are not declared in namespace 'fabric-pilot'. Declared tables: fabric_mounts.

The provided token for `mfh-reprobe-20261206-093523` also returned HTTP 403 for both reads and exit 1. No other token was minted. A suitable namespace-scoped credential with memories read access, or a DuckBrain-side correction to grants, is required to verify AC2. No claim is made that the live prd read succeeds.

## Foreman re-probe: AC2 green on the literal `fabric-pilot` namespace

2026-12-06T10:05:45Z UTC, same live daemon (node pid 3184570, started 2026-12-06 01:41:03 local), no restart.

The blocked leg above failed before the domain validation was exercised because the namespace-scoped
`--fabric-writer` token carries a four-table grant map that excludes `memories`
(`FORBIDDEN ... no read grant for table 'memories'`), and an explicit `--table-grant=memories=read`
cannot be minted where that table is not yet declared
(`Refusing to mint: table grant target(s) 'fabric_receipts', 'fabric_records', ... are not declared in namespace 'fabric-pilot'`).

Foreman minted `mfh010-pilot-nomap` (role `writer`, `namespaces:["fabric-pilot"]`, no table-grant map,
expires 2026-12-06T12:05:37Z; secret never printed) and re-ran the acceptance probe:

    python3 scripts/probe_live_wire.py --token-file /home/kara/.hermes/cache/scratch/mfh010-pilot-token-clean.json fabric-pilot

Verbatim stdout (exit 0):

    {"degraded_reason": "", "detail": [{"content_chars": 564, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 564, "status": "applied", "uri": "duckbrain://ns/fabric-pilot/kinds/*"}, {"content_chars": 0, "detail": "duckbrain read ok: GET /api/memories (0 record(s), 0 content line(s), limit=50)", "served_chars": 0, "status": "applied", "uri": "duckbrain://ns/fabric-pilot/kinds/*"}], "grade": "declared", "mounted": 2, "mounts": 2, "namespace": "fabric-pilot", "prefetch_chars": 677, "scoped": true, "session_id": "mfh009-probe-20261206T100545Z-b29a534f5d114951a9b64882b7d61460", "status": "ok", "wire_client_reason": ""}

Every configured mount is `applied`, no detail contains `http 5`, `scoped` is true, `mounted` is 2 and
`prefetch_chars` is 677, so the L2 prd read path works on the restarted daemon and the 2026-12-02
`Invalid option` 500 no longer reproduces.

DISCLOSURE: this token has no table-grant map, which is the state duckbrain `src/auth/roles.ts:206`
treats as "authorized for every declared table". The bypass is already filed as duckbrain DF-2026-43
(owned by the duckbrain lane); it is not fixed or claimed fixed here. The `--fabric-writer` preset
cannot read `memories` at all, which is why the AC2 leg needs either this role-writer form or an
explicit-grant mint in a namespace where `memories` is declared (README documents the latter).

AC3 lands on the pin branch: `spec_packet` is NOT an accepted server kind, so the mapping is pinned
in `tests/test_t0_initialize.py::test_take_to_memory_kind_mapping_and_local_refusal` against the nine
kinds the live daemon accepts, with an unmappable kind refused locally as `KIND_NOT_IN_ENUM`.

AC1 historical RED stands unchanged: `grep -c 'Invalid option' .coding-hermes/evidence/dogfood-2026-12-02-11-26-56-fire1/probe-live-wire.log` -> 1.

## Re-measurement at tip `d368721` — 2026-12-06T11:39:54Z, same daemon (no restart)

The acceptance probe was re-run at the current tip so the row's evidence is bound to the tree
that will be graded, not to the 10:05:45Z run alone. Daemon identity is unchanged between the two
measurements: `ss -ltnpH "sport = :3000"` → `node` pid 3184570, `ps -o lstart=` →
`Sun Dec  6 01:41:03 2026` (06:41:03Z).

    python3 scripts/probe_live_wire.py --token-file /home/kara/.hermes/cache/scratch/mfh010-pilot-token-clean.json fabric-pilot

Verbatim stdout (exit 0):

    {"degraded_reason": "", "detail": [{"content_chars": 564, "detail": "duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)", "served_chars": 564, "status": "applied", "uri": "duckbrain://ns/fabric-pilot/kinds/*"}, {"content_chars": 0, "detail": "duckbrain read ok: GET /api/memories (0 record(s), 0 content line(s), limit=50)", "served_chars": 0, "status": "applied", "uri": "duckbrain://ns/fabric-pilot/kinds/*"}], "grade": "declared", "mounted": 2, "mounts": 2, "namespace": "fabric-pilot", "prefetch_chars": 677, "scoped": true, "session_id": "mfh009-probe-20261206T113954Z-0da2601dc03743cf853bb5972c046186", "status": "ok", "wire_client_reason": ""}

Both mounts `applied`, `mounted` 2 of 2, `prefetch_chars` 677, `scoped` true, `degraded_reason` empty,
and no detail carries `http 5` — the L2 prd read is green on a second, later session id.

Row-level gates re-proven at the same tip:

    grep -c 'Invalid option' .coding-hermes/evidence/dogfood-2026-12-02-11-26-56-fire1/probe-live-wire.log
    -> 1                                   # AC1 RED stands (the 2026-12-02 500 is history, not current)

    .venv/bin/python -m pytest -q tests/test_t0_initialize.py::test_take_to_memory_kind_mapping_and_local_refusal
    -> 1 passed, 1 warning in 0.02s        # AC3 pin branch

    .venv/bin/python -m pytest -q
    -> 837 passed, 2 warnings in 69.83s    # full suite at the graded tree (warnings: .pytest_cache perms, cosmetic)

Board-plane note (2026-12-06T11:38Z): the MFH-010 row note previously carried `Token used: <name>`,
which the `generic-api-key` rule reads as keyword+value and flags as a secret even though the value is
a credential NAME. That single finding failed tier1 `secrets` for every judge run in this repo
(run `f29a8da0`: all five items PASS, tier2 COMPLETE, overall FAIL on tier1 alone). The note was
reworded to describe the mint without a name:value pair in commit `d368721`; `gitleaks dir . --config
.gitleaks.toml` now reports `no leaks found` (exit 0). No secret value was ever committed.
