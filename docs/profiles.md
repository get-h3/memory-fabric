# Selectable memory profiles (MFP-045)

Named presets, per-lane and per-call assignment, and agent reslice. A profile
is a validated YAML preset in the live config root (`~/.hermes/memory-fabric/`,
never the plugin tree); selecting one chooses **which layers/rules/budgets
mount inside the graded project scope — never the scope itself**.

## The named preset set

Four presets ship in `memory_fabric/defaults/` (copy them into the live config
root; the plugin never reads its own package tree):

| profile    | configured layers                            | write policy kinds                          | budgets (layer/total chars) |
|------------|----------------------------------------------|---------------------------------------------|-----------------------------|
| `coding`   | project kinds + spec packets + MEMORY.md     | all nine record kinds                       | 4000 / 8000                 |
| `review`   | review findings + task diff + REVIEW.md      | concept, config, raw_note, lesson, completed | 2000 / 4000                |
| `ops`      | recent ops events + runbooks + OPS.md        | event, config, raw_note, lesson, completed  | 2000 / 4000                 |
| `research` | research notes + briefs + RESEARCH.md        | concept, raw_note, lesson, completed, prd   | 3000 / 6000                 |

The writable-kind lists are a SUBSET of the daemon's closed record-kind enum —
`person, event, concept, message, config, raw_note, lesson, completed, prd`
(mirrored in `memory_fabric/record_contract.py`; the lifecycle triple is what
lets a lane record a finished board row, the lesson it produced, or a
source-document index — see `docs/preload-taxonomy.md`). A profile may only
narrow that enum, never widen it; a kind outside it is refused pre-wire with
`KIND_NOT_IN_ENUM`.

Every preset declares `layers`, `rules`, `budgets`, `triggers` and `write`
policy, and every preset is validated at load. `load_profile_registry()` loads
and validates **every** `<name>.yaml` in the config root and fails closed on
any invalid file or any `lane_profiles` entry naming an undeclared profile —
a half-validated preset set never serves a session.

## Precedence (explicit, tested)

```
call request  >  lane mapping  >  default profile
```

- **Call request**: the `profile` kwarg on `initialize()` / the provider
  constructor names the preset directly. An unknown or invalid name fails
  closed (unscoped session, actionable `config_error`, zero provider I/O) —
  never a silent fallback.
- **Lane mapping**: the DEFAULT profile's `lane_profiles:` map assigns a
  profile to a scheduler lane id. The raw graded lane id is matched first,
  the canonical project family (after the `projects:` alias map) second; the
  first mapped id wins. Only the default profile's map drives selection.
- **Default profile**: `coding` (or the constructor's `profile=`).

Selection runs **after** identity grading and never re-grades it. A call or a
lane mapping can only choose the selection within the declared preset set; the
project namespace, the declared read scope and the write target come from the
graded tags alone (`fabric_status` reports `profile` and `profile_source`:
`call` | `lane` | `default`).

## Budgets (fail-closed at load)

```yaml
budgets:
  max_layer_ceiling_chars: 4000   # every layer ceiling must be <= this
  max_total_ceiling_chars: 8000   # the ceiling SUM must be <= this
```

Overflow refuses the WHOLE profile with an actionable error naming the layer,
the value and the cap. A total cap over an uncapped layer is unprovable and
also refuses the profile. A mis-budgeted preset never mounts.

## Write policy (enforced before any wire I/O)

```yaml
write:
  default: allow                  # allow | quarantine (mutations only)
  kinds: [concept, config]        # narrows the store's record-kind enum
  max_record_bytes: 4096          # may only TIGHTEN the global canonical cap
```

- `default: quarantine` refuses every mutating CRUD verb
  (`WRITE_QUARANTINED_BY_PROFILE`); reads are unaffected.
- A `kind` outside `kinds` is refused `KIND_NOT_WRITABLE_BY_PROFILE` naming
  the allowed set.
- Content over `max_record_bytes` is refused `SIZE_OVER_PROFILE_CAP`.
- Absent keys keep the pre-MFP-045 behaviour; a profile may only tighten the
  global contract, never widen it. All refusals happen with zero wire I/O.

## Agent reslice

`fabric_reslice` is the documented reslice tool (typed schema in
`memory_fabric/tools.py`, mirrored in `plugin.yaml`'s `provides_tools`):

- **Authorized**: a scoped session reslicing a uri it already has mounted.
  The replacement rides ONE wire transaction (new slice row + unmount of the
  old + the signed release delta).
- **Refused with zero wire I/O**: unscoped sessions, and undeclared or
  unmounted uris (fail-closed).

## Live smoke

Against the granted pilot namespace (`fabric-pilot`; MFH-009 covers further
grants):

All four presets use the same whole-kind wildcard URI; narrowing happens in
rule takes, not in the URI. Measured live against the granted pilot namespace
(`fabric-pilot`) at tree 3ea2971 (2026-12-05, foreman probe: one process
initialized all four presets with a verified scoped tag set — `project`,
`grade=verified`, `chat_id`, `thread_id` — separate session ids, read-only
`GET /api/memories`):

| Profile | DuckBrain layer | Recent slice | served_chars | Other T0 slice (`kind:`) | served_chars |
|---------|-----------------|--------------|--------------|--------------------------|--------------|
| coding | `L2-project` | `last_n_completed:5` | **519** | `kind:prd` | 0 (http 500) |
| review | `L2-review` | `last_n_completed:5` | **519** | `kind:review` | 0 (http 500) |
| ops | `L2-ops` | `last_n_completed:3` | **308** | `kind:runbook` | 0 (http 500) |
| research | `L2-research` | `last_n_completed:5` | **519** | `kind:brief` | 0 (http 500) |

Every preset's DuckBrain layer serves content on the pilot namespace. The
`kind:` slices all failed with an HTTP 500 from the live `/api/memories` domain
filter enum (`"Invalid option: expected one of "person"|"event"|"concept"|"message"|"config"|"raw_note"`)
at the time of that measurement — a daemon-side gap owned by MFH-010, not a
preset or client defect: the request is well-formed and the failure is the
typed degraded state, never silent. That measurement is historical: the
daemon's RECORD-kind enum now also accepts `lesson`, `completed` and `prd`
(measured 2026-12-06 on the restarted daemon, mirrored in
`memory_fabric/record_contract.py`). The `/api/memories` DOMAIN filter is a
separate surface; a `kind:` slice that still 500s is measured again by
`scripts/probe_lane_scope.py`, and the preload reads back through keyword
`?contains=` (which performs no enum validation) rather than assuming the
domain filter caught up.

`last_n_completed` is a bounded recent read, not a server-side completion
filter; `kind:` is sent as a DuckBrain domain filter. Content depends on the
pilot's records and grants. The diff/spec connector and on-mention file layers
are conditional and are not established as serving by this census.

1. Copy the presets into a config root and point the provider at it with the
   wire credential env var set (`DUCKBRAIN_FABRIC_API_KEY`).
2. Initialize one session with the default profile (`coding`) and one with
   `profile="review"`, using the SAME full tag set from `docs/tag-arrival.md`
   Layer D — `project`, `grade=declared`, `chat_id` and `thread_id`
   (`grade_session_tags` requires both identity keys; project-only tags grade
   the session unscoped and mount nothing).
3. `fabric_status` reports `profile: coding` vs `profile: review`, and the
   mount tables show their respective layer IDs and rule slices under the SAME
   `fabric-pilot` wildcard URI. Check `served_chars > 0` for each preset;
   an applied row alone is not evidence of content.

If the live grants refuse a second profile's mount, the hermetic AC5 proof
(`tests/test_profiles.py::test_two_profiles_same_lane_different_mounts_same_namespace`)
is the delivered evidence and the live-leg limitation is disclosed in the
task summary — live output is never invented.
