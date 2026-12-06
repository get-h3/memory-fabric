# MFH-009 — per-project mint + live wire evidence (2026-12-06)

This dispatch used the authorized addendum-5 explicit grant form and minted a
NEW production token named `mf-probe-rw`; it did not reuse `mf-probe` or the
older `mf-probe-live-1217`. The secret remains only in
`/home/kara/.config/duckbrain/mf-probe-rw-token.json`, mode 600, outside the
repository. Redacted readback showed roles `["writer"]`, namespaces
`["memory-fabric-foreman"]`, rw grants for `fabric_binding`, `fabric_mounts`,
`fabric_receipts`, `fabric_records`, and `memories`, and expiry 2027-01-05.
No token value was printed or committed.

## AC1 — measured RED

    cd /home/kara/worktrees/memory-fabric-plugin-MFH-009 && grep -c 'no grant for namespace' .coding-hermes/evidence/dogfood-2026-12-02-11-26-56-fire1/probe-live-wire.log

Exit 0; output `4`. The dated evidence log was read, not modified.

## Bootstrap and AC2 — live GREEN

The `--bootstrap` run used the new explicit-grant token and wrote the authorized
record with `kind=raw_note`, source `MFH-009`, project and project_ns
`memory-fabric-foreman`. The daemon's closed enum still has no lifecycle
`lesson` kind; that separate gap is named MFH-012 and no board row was edited.

The literal acceptance invocation was then run without any environment override:

    cd /home/kara/worktrees/memory-fabric-plugin-MFH-009 && python3 scripts/probe_live_wire.py memory-fabric-foreman

Exit 0. Key JSON fields from the final run:

    status=ok
    namespace=memory-fabric-foreman
    scoped=true
    grade=declared
    mounted=2
    mounts=2
    prefetch_chars=446
    session_id=mfh009-probe-20261206T021835Z-31c73ba4b5514df580655d31b6b2db98

One mount served the real bootstrap content (`content_chars=324`,
`served_chars=324`); prefetch returned 446 characters. The other applied mount
carried a live read-detail HTTP 500 for its wildcard-kind read. The acceptance
signals are nevertheless measured on the real daemon and real namespace, not a
mock: a scoped session applied mounts and prefetched nonempty real content.

## AC3 — both documented mint forms verified

    cd /home/kara/worktrees/memory-fabric-plugin-MFH-009 && grep -n 'fabric-writer' README.md

Exit 0; line 132 contains the exact required preset mint command:

    duckbrain token create --name=mf-probe --fabric-writer --namespace=memory-fabric-foreman --expires-in=30d --json

README documents the `mf-probe` preset, including its missing `memories` grant
(MFH-008), and the authorized `mf-probe-rw` explicit-grant mint as the working
read+write path. The two `duckbrain token list --json | jq -e ...` verification
commands printed in README were both executed and exited 0. The preset readback
showed four rw fabric grants; `mf-probe-rw` showed those four plus `memories=rw`,
with the exact namespace and writer role in both cases.

## AC4 — isolated mint contract

An isolated mode-600 copy of the live daemon auth store was constructed at
`/tmp/mfh009-auth.json`. The literal command succeeded (exit 0):

    DUCKBRAIN_AUTH_FILE=/tmp/mfh009-auth.json duckbrain token create --name=mfh009-probe --fabric-writer --namespace=memory-fabric-foreman --expires-in=30d --json

Its one JSON line was captured privately and checked with `jq -e`; redacted for
this note:

    {"token":"***","tokenFile":"***","name":"mfh009-probe","roles":["writer"],"namespaces":["memory-fabric-foreman"],"tableGrants":{"fabric_mounts":"rw","fabric_receipts":"rw","fabric_records":"rw","fabric_binding":"rw"},"expiresAt":"2027-01-05T02:14:10.564Z"}

The throwaway admin store and captured mint output were deleted after the proof.
The production store was not used for this contract mint.

## Tests and gates

- RED proof against the saved pre-change probe: 15 failed, 1 passed, proving the
  new tests distinguish the old argument/API shape. The fixed file was restored.
- Targeted hermetic probe tests: 16 passed; HTTP/provider behavior is mocked.
- Full suite: `.venv/bin/python -m pytest -q` -> 760 passed in 55.28s, exit 0.
- `.venv/bin/ruff check .` -> All checks passed, exit 0.
- `.venv/bin/ruff format --check .` -> 85 files already formatted, exit 0.
- `git diff --check` -> exit 0.

No board or wave file was edited, no token/auth file is inside the repository,
and nothing was pushed or merged.
