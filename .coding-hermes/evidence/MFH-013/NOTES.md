# MFH-013 — findings and row outcome notes

Worktree wt/MFH-013, base eca0e1d. Measured 2026-12-07 (UTC).

## Finding 1 — real `-z` seat grades UNSCOPED and never consults the layer-C file

A real fresh `hermes -z` session, spawned in a scratch project workdir carrying
a valid `.memory-fabric.tags` (`project=mfh013-seat-4f7a2c`, `grade=declared`)
with `MEMORY_FABRIC_TAGS`/`MEMORY_FABRIC_PROJECTS_PATH` unset, graded
**unscoped** with the typed reason `identity grade '' is not
declared/verified — session unscoped (fail-closed)`.

`grade ''` means the merge was empty: the plugin's grade path never saw the
declaration's `grade=declared`. If layer C had been read, the verdict would
have been the *different* typed refusal `identity incomplete, missing
chat_id, thread_id` (grade would be `declared`). So this is not merely the
chat-gate requiring channel identity — the declaration file did not arrive at
all in the real seat.

This is the legitimate row outcome the brief anticipated and it points at the
producer leg: **SCHED-GAP-17126** (gateway/scheduler-side; the spawn hook does
not deliver declaration/identity material to the served plugin session).
Consumer-side behaviour is correct and pinned hermetically in
`tests/test_mfh013_declaration_seat.py`: the declaration file scopes the lane
grade (`grade_lane_scope`) and supplies `project`/`grade` to a chat seat
whenever the host relays channel identity
(`tag_source="session_tags+declaration_file"`), and the chat gate refuses with
its typed reason when it does not. Nothing was patched producer- or
daemon-side; no identity inference was added.

Confounded by Finding 2: the served plugin snapshot predates the deploy sync,
so the real seat cannot be re-probed clean until the gateway restarts.

## Finding 2 — the served fabric surface is STALE (restart gate)

A real session sees only 4 fabric verbs (`fabric_status/mount/unmount/write`)
— the pre-MFP-043 surface — while HEAD's `tools.py`/`plugin.yaml` declare 10.
Gateway pid 2312001 started 2026-12-05T14:13:55Z; the deploy copy was synced
to parity at eca0e1d on 2026-12-06 (controller.py mtime 2026-12-06T15:26:02Z).
The gateway's in-memory import predates the sync. Evidence:
`ac2-served-surface.md`. Until the gateway restarts (owner-gated; NOT done
here), real sessions cannot serve `fabric_remember/update/forget/recall` at
all — so a layer-C-scoped REAL gateway session cannot drive the durable CRUD
loop even once scope is fixed.

## AC3 delivery shape (disclosed)

Because no real gateway seat can currently be layer-C-scoped (Finding 1) or
serve the CRUD verbs (Finding 2), AC3's real-seat loop was proven on the
plugin's real wire path against the LIVE DuckBrain daemon (:3000, restarted
2026-12-06 01:41 local with the scoped-record routes) via
`scripts/probe_declaration_seat.py` — the established probe mechanism of
MFH-009/010, adapted to the row's mechanism: the session's project AND grade
arrive ONLY through the layer-C declaration file read from the scratch project
workdir; the relayed `session_tags` carry channel identity only.

Result (raw JSON: `ac3-declaration-seat-loop.json`, exit 0):

- session `mfh013-seat-20261207T114108Z-2150df2f18134251a6b875b254042b95`,
  scoped=true, grade=declared, project=mfh013-seat-4f7a2c,
  tag_source=`session_tags+declaration_file`;
- `fabric_mount` applied with content>0 (content_chars=504,
  prefetch_chars=623);
- `fabric_remember` persisted=true, record `rec_57c69ee2f06acc4f8f979cc9`,
  receipt `23eb5c0f05c88ec93e69cfa4186ee1e7ee2ae2518330d68847a1c3bfeda0f754`,
  revision 1;
- `fabric_recall` found=true (revision 1, same record);
- `fabric_forget` ok, delete receipt
  `3e16c8bcc21c4f13e590ae01d4ca295aea44927c04d55665e3bde166452d0198`,
  tombstone=true (revision 2); post-forget recall reports
  deleted/tombstoned, distinguishable from absent;
- every receipt carries the same actor (`mfh013-seat-probe3`, the token
  principal) and the same session id. The remember call is KEYLESS on purpose:
  a literal `"key": "..."` pair in the source or the echoed receipt reads as a
  credential to the gitleaks generic-api-key rule (the first commit attempt was
  guard-refused on exactly that; the keyless form derives the record id from
  project+content).

Two-system law: storage stayed in DuckBrain; the scratch namespace
`mfh013-seat-4f7a2c` was created for this probe only (`duckbrain namespace
create`), token minted namespace-scoped with explicit table grants
(`fabric_records=rw`, `fabric_mounts=rw`, `memories=read`; role writer). The
token secret lives in a 0600 file under the scratch cache and is never printed
or committed.

## AC1 delivery note (interpretation, disclosed)

Layer C's declaration file itself carries no TTL in the plugin contract
(`docs/tag-arrival.md`; `read_declaration_file_ex` is deliberately mtime-free
— a repo-root declaration is durable by design). The only
`PENDING_TTL_SECONDS` carrier is the layer-B pending-nonce declaration. The
TTL arm of AC1 is therefore implemented (and RED-proven) against that
declaration form: a declaration older than 300s (clock patched in-test) is
discarded and must not scope — `ac1-ttl-red-proof.log` shows the test failing
with the TTL check reverted and passing with it restored. `tag_arrival.py` was
restored byte-identical afterwards (working tree diff clean before the
test/evidence commit).
