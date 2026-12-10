# Walk — memory-fabric dogfood, tick memory-fabric-dogfood-2026-12-10-04-01-38 (fire 1)

HEAD under test: 9eab79230f1b8a3e23814d778c1c300336e119da (= origin/main at fetch time).
Product-path diff since the previous dogfood walk (5a43ab6..9eab792, `. ':!.coding-hermes'`): EMPTY.
Lane census: 743 scheduler rows over two pages (500 + 243, no duplicate names);
memory-fabric-dogfood enabled=true; governing lane memory-fabric-foreman enabled=true
(admission_mode=tasks). memory-fabric-qa is parked mechanically: enabled=false,
disabled_reason "failure rate 90.1% (73/81 ticks, window 100, threshold 0.90)",
disabled_at "2026-12-08T11:03:08Z" — a satellite auto-park, not a target disablement;
no QA product walk was taken from it this fire.

Fresh surface this fire: the documented preload seeder `scripts/preload_projects.py`
(`docs/preload-taxonomy.md`). No prior entry in `.coding-hermes/dogfood-log.md` mentions
it (grep 'preload' → zero hits), so the loop walked it as a user would, read-only.

## Arm 1 — documented seeder, dry-run over the whole fleet

    .venv/bin/python scripts/preload_projects.py --dry-run --manifest manifest-runN.json

- 3 runs, rc 0: wall 0.96 s / 0.89 s / 0.91 s, maxrss 73.8 / 74.2 / 74.4 MB (dryrun-run*.err).
- stdout summary (one compact JSON object):
  {"created": 0, "denylist_findings": 0, "duplicates": null, "excluded": 170, "mode": "dry-run",
   "planned_writes": 123, "projects": 31, "recall_found": 0, "refusals": 72, "revised": 0, "status": "ok"}
- manifest: totals {projects 31, planned_writes 123, refusals 72, excluded 170, empty_projects 0},
  duplicates_measured=false (no token supplied), with_docs=true, records_per_project=3.
- exclusion reasons: 169 × "workdir is not a real repository", 1 × "denylisted workdir path
  (stand-in/sync/fixture)" — consistent with docs §3 (workdir must contain .git).
- refusals: 72, all "completed row without a commit" (monitoring-foreman 58, task-router-qa 7,
  auger-foreman 2, bunker-qa 2, voice-mode-foreman 2, warpfs-qa 1).

## Arm 2 — documented modes and exit codes (no token, no writes)

| probe | command | rc | observed |
|---|---|---|---|
| apply without token | `--apply` | 3 | "preload: --apply requires --token-file" |
| verify without token | `--verify` | 3 | "preload: --verify requires --token-file" |
| unreadable token file | `--apply --token-file /nonexistent/tok.json` | 3 | "preload: token file unreadable or invalid" |
| two modes | `--dry-run --apply` | 2 | argparse refusal |
| unknown flag | `--bogus` | 2 | argparse refusal |
| bare invocation | (no args) | 0 | dry-run manifest printed to stdout |
| system python3 | `python3 scripts/preload_projects.py --dry-run --limit-projects 2` | 0 | 0.98 s, same shape |
| bad manifest dir | `--manifest /home/kara/does-not-exist-dir/m.json` | 0 | parent directory created, file written |

All eight match docs §7. The three rc-3 messages print on stdout, not stderr — recorded, not filed.

## Arm 3 — the denylist contract (content hit among PLANNED records)

Probe repo `/home/kara/mfp-probe-dogfood` (git init, one commit, one completed board row) and a
SYNTHETIC three-column registry (`name, workdir, enabled`) at `registry-probe.db`, because the live
`~/.hermes/coding-hermes/scheduler.db` is 19 GB and copying it is not a user action.

- CONTROL (clean title): rc 0, planned_writes 2 (`preload:GAP-001`, `preload:documents`), refusals 0.
- TREATMENT (title carries a fake `sk-…` token): rc 4, stdout status=denylist_failed,
  denylist_findings 1, finding = {board_id GAP-001, namespace mfp-probe,
  reason "denied content rule at offset 486 (secret-looking token)", record_id …}.
- The planted token appears 0 times in stdout, stderr and the manifest (grep count 0 × 3).
- docs §5 governs this path; it holds exactly as written (no row filed).

Probe-author friction found here and filed as MFP-075: a hand-written row using the key `commit`
is refused as "completed row without a commit"; the seeder reads `commit_hash`
(scripts/preload_projects.py:488, :738) and neither the message nor docs §4 names the field.
Renaming the key made the same row seed immediately.

## Arm 4 — writer/reader namespace seam (the finding of this fire)

The seeder's manifest namespace for every unit is the LANE SLUG (auger-foreman, crier-qa,
memory-fabric-foreman, code-factory-qa, …). Driven through the product's own loader and
canonicaliser on the LIVE profile:

    canonical_project_values({'project': lane}, load_profile('coding').projects)['project']

returns the FAMILY namespace for 31/31 units and differs from the seeder's namespace in 31/31
cases — 123/123 planned records affected (seam-proof.txt). Live profile entry at
`~/.hermes/memory-fabric/coding.yaml:514` maps "memory-fabric-foreman" → "memory-fabric";
shipped template has the same at `memory_fabric/defaults/coding.yaml:519`; the rule is stated at
`memory_fabric/config.py:78` and applied at `memory_fabric/controller.py:949-956`.

Reader leg, live:

    MEMORY_FABRIC_TAGS='project=memory-fabric,mode=lane,grade=declared' \
      .venv/bin/python scripts/probe_lane_scope.py memory-fabric
    → rc 0, scoped true, project memory-fabric, grade declared, mounted 0
      (zero_mount_reason: grant unverified while MFH-009 is open)

    .venv/bin/python scripts/probe_lane_scope.py memory-fabric
    → rc 0, scoped false, unscoped_reason "no lane tags…"

So the project a session is scoped to reads `memory-fabric`, while this repository's seeded records
sit under `memory-fabric-foreman`. MFP-044 AC7 could not catch this: it proves recall by querying
the SAME namespace the seeder wrote. Filed as MFP-073.

## Arm 5 — manifest docs column vs the seeded document record

Per-project `docs` lists every candidate document (duckbrain-qa 71, task-router-qa 69,
doc-writer-ops 54, crier-qa 34, warpfs-qa 28) while `plan_docs_record` indexes `documents[:10]`
(scripts/preload_projects.py:552), matching docs §4 "up to ten". Neither artifact carries an
indexed/available pair. Filed as MFP-074 (P3).

## Verification contract NOT walked

`--apply` and `--verify` require a DuckBrain token. No credential was minted and none was supplied;
`mounted=0` on the reader probe because the namespace grant is unverified while MFH-009 is open.
The write leg and the recall leg are therefore UNVERIFIED this fire by construction, and the seam
claim above is a plan/grade-level proof, not a live unreadable-record proof.

## Performance (step 2b)

Headline operation = the documented `--dry-run` over the whole fleet: warm 0.89–0.96 s (3 runs),
0.98 s on the first run in a different interpreter, peak RSS ≈ 74 MB, 31 projects / 123 planned
writes / 72 refusals / 170 exclusions. No operation in this surface is slow enough that a user
would change behaviour; no PERF row filed and no profiler was justified.

## Install leg

`~/.hermes/scripts/bunker-qa.sh status` at 04:12Z: `bunkerd=active docker=yes act=no uidmap=yes`,
rc 0 — the leg COULD run, so it was launched on this tick's tree, not skipped and not inherited
from the previous fire. Result appended in `bunker-qa-run.log` / `bunker-qa-evidence.jsonl`.

## Arm 4b — deployed-state corroboration (added after the row was filed)

The daemon's own store shows where previous preload `--apply` runs actually landed. Distinct
`/fabric/scoped/<id>` keys per namespace:

    for ns in ...; do grep -rho '"/fabric/scoped/[^"]*"' ~/duckbrain/namespaces/$ns | sort -u | wc -l; done

| namespace | scoped keys | total rows |
|---|---|---|
| memory-fabric-foreman | 32 | (lane) |
| auger-foreman | 28 | (lane) |
| chd-foreman | 29 | (lane) |
| code-factory-pm | 27 | (lane) |
| crier-qa / task-router-qa / warpfs-qa / muster-foreman / monitoring-foreman | 4 each | (lane) |
| memory-fabric (FAMILY) | 0 | 79 |
| crier (FAMILY) | 0 | 3349 |
| auger (FAMILY) | 0 | 13357 |
| duckbrain (FAMILY) | 0 | 2119 |
| code-factory (FAMILY) | 0 | 2167 |

So the mismatch is not only in the dry-run plan: the seeded records are deployed under lane
namespaces, and the family namespaces that a graded session reads carry none of them.

## Redaction note

The denylist probe used a fake token of the shape `s`+`k-`+`PROBE…`; the persisted probe script
constructs the literal at runtime so no secret-shaped string is stored in this repository. The probe
outputs and the manifest record the token only as an offset and a hash.
