# MFP-044 — project preload: evidence

Row: **MFP-044 — Preload every active project with kind-classified, idempotent
memory and a coverage manifest.**
Branch `wt/MFP-044`, base `origin/main` @ `b6f2ec5`. Measured 2026-12-06
(~09:50–09:55 UTC). Live target: DuckBrain daemon `http://127.0.0.1:3000`
(pid 3184570, restarted 01:41 local, `/health` 200).

The prior `honest-block-draft-2026-12-06/` next to this file is **superseded**.
Its premise — that the server cannot store a lifecycle kind — was false: the
live `src/fabric/record-validation.ts::FABRIC_KINDS` accepts
`lesson, completed, prd`; the plugin's own six-kind mirror was the stale side.
That mirror is fixed here, so the deliverable is a working seeder.

## Deliverables

| artifact | what it is |
|---|---|
| `docs/preload-taxonomy.md` | normative taxonomy (8 fields, kind vocabulary, unclassified rule, active-project derivation, denylist, idempotency contract, modes, exit codes, measured facts) |
| `scripts/preload_projects.py` | the seeder: `--dry-run` (default) / `--apply` / `--verify` |
| `tests/test_preload_projects.py` | 36 offline tests, AC→test map in the module docstring |
| `memory_fabric/record_contract.py` | `RECORD_KINDS` widened to the server's nine + `LIFECYCLE_RECORD_KINDS` (fixes blocker #1: `controller.py` refused `completed`/`prd`/`lesson` pre-wire) |
| `memory_fabric/defaults/{coding,ops,research,review}.yaml` | lifecycle kinds added to each preset's `write.kinds` (fixes blocker #2), each lane keeping its own character |
| `docs/profiles.md`, `DRIVER.md`, `README.md`, `docs/full-memory-system.md` | the six-kind claims corrected; README's "daemon has no `lesson` kind" corrected |
| `docs/evidence/MFP-044/*.json` | the run artifacts below |

## Active-project set (AC2)

Reconciled from the scheduler registry (`~/.hermes/coding-hermes/scheduler.db`):

```
743 registry rows
265 enabled
217 excluded (214 lanes whose workdir is not a git repository — the
            ~/.hermes/sync-workdirs/* stand-ins — plus 3 denylisted
            .hermes/stand-in repositories)
 48 lanes grouped by RESOLVED workdir  ->  23 repositories
 23/23 have a JSONL board with >=1 completed row
```

Every exclusion is listed in `coverage-manifest.json` `excluded[]` with its
reason (`workdir is not a real repository`, `denylisted workdir path`,
`denylisted project name`). Nothing disappears silently, and 214 + 3 + 48 = 265
reconciles exactly.

## Per-AC

**AC1 — taxonomy normative in docs and code; unknown kind stored as
`unclassified`, never inferred.**
`docs/preload-taxonomy.md` §1–§2; `scripts/preload_projects.py`
`PreloadRecord` (kind, domain, source, status, revision, effective_at,
supersedes, owner — field order pinned), `classify()` / `store_kind()`.
Tests: `test_taxonomy_declares_the_eight_fields_in_order`,
`test_taxonomy_kinds_are_the_store_enum_plus_unclassified`,
`test_unknown_kind_is_stored_as_unclassified_never_inferred`,
`test_plan_never_promotes_prose_into_a_kind`, `test_normative_doc_matches_the_code`
(the last one reads the doc and asserts it names the same fields, the same kind
block, the unclassified rule, and the corrected files).
Live: `unknown-kind-probe.json` — declared `spec_packet` → classification
`unclassified` → wire kind `raw_note` → read back
`content_kind=unclassified, kind_hint=spec_packet, revision=1`.
Live counter-proof: `wire-refusal-probe.json` — posting `kind=spec_packet`
straight at the wire is refused `400 KIND_NOT_IN_ENUM`, which is why
classification must happen before the write.

**AC2 — derived from real repositories with ≥1 completed row; stand-ins and
fixtures excluded by name and path.**
`discover_projects()` rejects non-repositories, `.hermes`/`stand-in`/
`sync-workdirs`/`scratch`/`tests`/`fixtures` paths, stand-in/fixture names, then
requires `.coding-hermes/board/tasks.jsonl` with a `complete|completed|done` row;
lanes sharing one workdir collapse to one project (canonical name = shortest lane
name) and a namespace collision is an exclusion, not a silent overwrite.
Tests: `test_discovery_excludes_non_repositories_standins_and_empty_boards`,
`test_discovery_dedupes_lanes_sharing_one_workdir_and_skips_unverified_rows`,
`test_discovery_excludes_a_namespace_collision`. Artifact: the `excluded[]` list
in `coverage-manifest.json`.

**AC3 — dry-run manifest per project: namespace, workdir, completed rows, docs,
planned writes, duplicates, refusals.**
`coverage-manifest.json` (`mode=dry-run`, 91 KB) carries exactly those keys per
`projects[]` entry plus `duplicates_measured=false` / `duplicates=null` when no
token was supplied — a guess is never printed. Totals: 23 projects, 92 planned
writes, 12 refusals, 0 denylist findings.
Test: `test_cli_dry_run_manifest_has_no_mutation` runs the real CLI against a
synthetic registry over real `git init` repositories and asserts the manifest and
that nothing was written.

**AC4 — every active project with a completed row has a non-empty namespace and
a `kind=completed` record traceable to a board id and a commit.**
`verify-run-log.json`: 92 record read-backs over 23 distinct namespaces, all
`source_hash_matches=true`, kinds `{completed, prd}`; every `completed` record
carries its `board_id` and `commit` in the stored content (see
`live-probe-chd-foreman.json` for one full example). Namespaces are non-empty and
derived from the project name (`namespace_for`, fail-closed against the daemon's
`NAMESPACE_PATTERN`).

**AC5 — idempotent by content hash; a second run writes 0 duplicates; a changed
source adds a revision.**
- `run-log-apply.json` — first bulk run: `created=88, duplicates=4` (the 4 are the
  records created seconds earlier by the single-project live probe — proof that
  the read-before-write adopts what is already there).
- `run-log-rerun.json` — the immediate second run: `created=0, duplicates=92`.
- `revision-probe.json` — same record, changed source:
  `PATCH expected_revision=2 -> revision 3, supersedes 2`,
  read back `revision=3, source_hash_match=true` (an earlier step had already
  taken it 1 → 2, `supersedes 1`).
Tests: `test_apply_is_idempotent_by_content_hash`,
`test_apply_changed_source_adds_a_revision_not_a_duplicate`,
`test_apply_adopts_a_409_record_exists_as_a_duplicate`,
`test_apply_does_not_swallow_other_wire_refusals`.
Note: the wire answers an identical create replay with `409 RECORD_EXISTS` (not a
200 replay), measured — so idempotency is read-then-write plus content hash, and
the 409 is adopted by re-reading rather than surfaced as an error.

**AC6 — no fixture, scratch artifact, secret or unverified claim is seeded; a
denylist check fails the run.**
Denylist over paths, names and content (`sk-…`, `AKIA…`, `api_key=…`,
`x-api-key:`, private-key markers, bearer tokens); a refusal names the rule and
the offset, never the matched token.
- Live failure: `denylist-refusal-manifest.json` — a scratch repo under
  `/mnt/ssd/tmp/…` with a completed row titled `… sk-live-… ` → the 1-project run
  printed `status=denylist_failed`, `denylist_findings=1` and **exited 4** with
  nothing written.
- Unverified claims are refused as data: `refusals[]` in the manifest lists the
  12 rows that had no commit or a commit absent from the repository
  (e.g. `task-router-qa` `README-*` rows, `chd-foreman` `RELEASE-002`).
- A document index carries paths, SHA-256 and sizes only — never document prose
  (see "Disclosures" for why this changed during the row).
Tests: `test_denied_path_covers_fixtures_scratch_and_standins`,
`test_denied_path_allows_real_project_documents`,
`test_denied_name_excludes_standins_and_fixtures`,
`test_denied_content_names_the_rule_and_never_echoes_the_secret`,
`test_denylist_findings_fail_the_run_before_any_write`.

**AC7 — per-project keyword recall returns a seeded record, with query,
namespace, record id and score.**
`recall-evidence.json`: **23/23 projects found**, each entry carrying `query`
(the project's first planned board id), `namespace`, `record_id`, `memory_id`,
`score`, `hits`, `found` — e.g. `chd-foreman` / `CHD-028` /
`rec_e9fabcd9f3402f574ab06293` / score `0.9582662169472196`.
Tests: `test_verify_reports_record_and_recall_evidence`,
`test_verify_flags_a_missing_recall_match`.

**AC8 — coverage manifest and run log committed; intentionally empty projects
listed with a reason.**
Committed under `docs/evidence/MFP-044/`. No project is empty here
(`empty_projects=0`) because every one of the 23 repositories already had ≥1
completed row; the excluded 217 carry reasons instead, and the code path that
lists a planned-but-empty project with a reason is covered by
`test_manifest_lists_empty_projects_with_a_reason`.

**AC9 — full plugin suite passes.** See Gates.

## Live probe (before the bulk apply)

```
POST http://127.0.0.1:3000/api/fabric/v1/scoped-records
  project_ns=chd-foreman, id=rec_e9fabcd9f3402f574ab06293, kind=completed
-> 201 revision 1, read-back source_hash match
```
First record: namespace `chd-foreman`, record `rec_e9fabcd9f3402f574ab06293`,
board `CHD-028`, commit `082211b3257df82c49309d0bdcd3d0056d1d54f5`.
Recall: `?namespace=chd-foreman&contains=CHD-028` → 1 hit,
memory `f300ece8-09d9-45d0-a0e0-dfc1cf662603`, score `0.9582662169472196`.
Then 3 more records for that project (2 completed + 1 doc index), all revision 1,
then the 22 remaining projects in the bulk apply.

## Refusal paths exercised (not just unit-tested)

| path | trigger | observed |
|---|---|---|
| denylist | secret-looking title in a fixture repository | `status=denylist_failed`, `denylist_findings=1`, **exit 4**, 0 writes |
| missing token | `--apply` with no `--token-file` | **exit 3**, no wire call |
| unknown kind (wire) | `kind=spec_packet` posted directly | `400 KIND_NOT_IN_ENUM`, message lists the nine legal kinds |
| unknown kind (seeder) | board row declaring `spec_packet` | stored `kind=raw_note`, content `kind=unclassified`, hint preserved |
| duplicate run | immediate re-run of `--apply` | **exit 0**, `created=0, duplicates=92` |
| unverified row | completed row without a resolvable commit | refused with a named reason in `refusals[]`, never written |

## Gates (in this worktree, at the committed tree)

```
$ .venv/bin/python -m pytest -q
816 passed in 58.56s                                 # exit 0

$ .venv/bin/python -m ruff check .
All checks passed!                                   # exit 0

$ .venv/bin/python -m ruff format --check .
96 files already formatted                           # exit 0

$ mypy .
Success: no issues found in 69 source files         # exit 0

$ npx --no-install pyright scripts/preload_projects.py tests/test_preload_projects.py
0 errors, 1 warning (pytest unresolved: the checker env is not the runtime env)
```

The GitReins pre-commit guard (Tier 1) ran the same battery on the staged index
and passed: `secrets` clean (gitleaks + builtin cross-check), `lint` ok,
`tests (full)` ok, `static_analysis` ok. Three guard findings were real and were
fixed rather than suppressed:

- the script carried three `# noqa: E402` line suppressions of a gated rule
  (the repo's lint baseline forbids that) — the runtime imports moved into
  `_contract()` / `_wire()` accessors, with a `TYPE_CHECKING` import for the one
  annotation name;
- `mypy` refused `scripts/preload_projects.py` as "found twice under different
  module names" once a test imported it — `scripts/__init__.py` makes the
  package name single-valued (packaging unaffected: `packages.find` includes
  only `memory_fabric*`);
- `pyright` rejected the tests' duck-typed writer stand-in against the concrete
  `ScopedWriter` — the planner functions are now typed against a `Writer`
  protocol that the live adapter satisfies.

## Commit

`wt/MFP-044` — code commit `f4656c4` (this evidence file is the same commit;
the follow-up commit records the guard-fix gate run verbatim).

## Disclosures / deliberately not done

- **No service was restarted**, no gateway/systemd unit touched, and the main
  clone `/home/kara/memory-fabric-plugin` was never written to. No push, no
  merge (worktree rules).
- **Token**: minted `mfp044-apply-20261206` (role `writer`, 23 namespaces,
  `fabric_records|fabric_mounts|fabric_receipts|fabric_binding = rw`,
  `memories = read`, expires `2026-12-06T11:51:39Z`) into scratch JSON, never
  committed. The first mint ran with `--json`, whose stdout (containing the
  token) landed once in a tool result; it was re-minted with `--replace`
  immediately, and no token value appears in this repository or in the
  committed artifacts. The foreman's `mfh-reprobe-*` token was not used.
- **Probe residue**: namespace `mfp044-probe` holds two probe records
  (`rec_mfp044_live_probe` at revision 2 from the earlier session probe, and
  `rec_mfp044_unknown_kind_probe` at revision 3). It is a scratch namespace, not
  a project namespace; the 23 project namespaces hold only preload records.
- **Doc index carries no prose.** During the row the index included the first
  five markdown headings; on real data that hit the denylist for a healthy repo
  (`crier`'s `docs/federated-peer-auth.md` has a heading
  `-> -----BEGIN PRIVATE KEY-----   (PKCS#8)`, a runbook example, not a live
  key) and failed the whole run. The index now stores path + SHA-256 + size only,
  which is what the taxonomy claims it is. The crier heading is reported here as
  a documentation-hygiene finding, not silenced by weakening the denylist.
- **AC5's revision leg is proven live on the probe record**, not on a project
  row: a project row's content hash only changes when its board row changes, and
  rewriting a live board to demo it would be manufacturing evidence. The
  incremental path is additionally covered by two offline tests.
- **Canonical project naming**: for repositories shared by several lanes the
  canonical name is the shortest lane name (`memory-fabric` style single-lane
  repos are unaffected). One consequence worth naming: the scheduler repository
  `/home/kara/coding-hermes-scheduler/coding-herms-scheduler` is seeded under the
  lane name `doc-writer-ops` because that is the shortest lane pointing at it.
  The rule is documented in `docs/preload-taxonomy.md` §3.
- **Not seeded, by design**: test fixtures, scratch output, stand-in boards,
  document bodies, secrets, and any board row whose commit cannot be verified.
