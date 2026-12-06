# MFP-056: pilot T0 completed window

Lane and namespace: `memory-fabric-foreman`. Rule from the shipped coding profile:
`recent-5: {on: project_load, take: "last_n_completed:5", from: L2-project}`.
The measurement used a temporary copy of that profile, with aliases cleared so
that the injected lane name remained the namespace, separate existing read and
fabric-writer credentials, and `duckbrain_read.max_records: 100` instead of
its shipped value of 50. No live profile or daemon configuration was changed.
The temporary profile was removed after the test. The provider initialized a
scoped, declared test session using the real fabric wire; this was not a
scheduler-spawned lane session.

Before: a direct authenticated GET `/api/memories?namespace=memory-fabric-foreman&limit=5`
returned five items. The base implementation rendered these unfiltered; its
detail, reconstructed from the actual response and its pre-change formatting,
was `duckbrain read ok: GET /api/memories (5 record(s), 5 content line(s), limit=5)`.
This is a direct-read reconstruction, not an observed old-code mount. None of
MFH-006, MFH-010 or MFP-044 appeared in its rendered bytes.

After: the modified provider's real T0 `recent-5` mount was `applied`, with
`duckbrain read ok: GET /api/memories (kind-filtered, window=62, matched kind=completed 3, kept 3, limit=5)`.
The request's configured wire limit was 80 (`min(5 * 16, 100)`); the server
returned 62 items. Mount content was 3,995 characters, of which 1,200 were
served under the profile ceiling. The three completed envelopes held board IDs
MFH-006, MFH-010 and MFP-044. All three IDs occur in this repository's
`.coding-hermes/board/tasks.jsonl`. The actual served tail and the provider's
empty-query prefetch both contained MFP-044, including the completed-kind
marker in the served tail. Other IDs mentioned within records are not counted as
completed board IDs.

A read-only limit-200 census placed these three completed envelopes at positions
59, 60 and 61 of 62. Therefore the shipped `max_records: 50` is insufficient
for this particular current namespace: it will still return an honestly empty
completed slice, not the demonstrated result. An earlier live run with the
shipped cap and an 8x/40-item window observed exactly that empty result
(`window=40`, `matched=0`, `kept=0`). Increasing the bounded window through
profile configuration is necessary here; the change does not guarantee a match
when completed records lie beyond the configured cap. No profile deployment is
claimed.

## Inspection and scope

The probe stored before, full-mount and served-tail bytes in scratch files,
then ran the following (matching tokens only, not full record bodies):

    grep -oE '"kind"[[:space:]]*:[[:space:]]*"completed"|MFP-044|MFH-006|MFH-010' <before> <after> <served>

The before file produced no matches; the after file produced all three IDs and
three `"kind":"completed"` markers; the served file produced MFP-044 and a
completed marker. A board-file search confirmed each ID. Authentication values
were loaded from the two specified existing JSON files at runtime and were not
printed. The daemon was neither restarted nor reconfigured. This test creates
normal fabric session binding/mount/receipt state; it does not create or modify
memory records. Results are point-in-time and bounded, not a fleet-wide claim.
