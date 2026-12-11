# Preload taxonomy — normative (MFP-044)

This document is the design authority for what a project preload may record and
how. It is normative: `scripts/preload_projects.py` implements exactly this, and
`tests/test_preload_projects.py` asserts the parts that can be checked offline.
If the code and this document disagree, the code is wrong.

Storage stays DuckBrain's (two-system law): the preload seeds records through the
plugin's own scoped-record client (`POST|GET|PATCH /api/fabric/v1/scoped-records`)
and keeps **no** plugin-local database, manifest cache or index. The manifest and
run log are evidence artifacts, not a source of truth.

## 1. The taxonomy (the eight mandatory fields)

Every seeded record carries these fields. Five describe provenance, three
describe the record's lifecycle. Field order is part of the contract
(`PreloadRecord.__dataclass_fields__`).

| field          | meaning                                                                     |
|----------------|-----------------------------------------------------------------------------|
| `kind`         | classification from the closed vocabulary in §2, or `unclassified`          |
| `domain`       | classification dimension; the preload always writes `lifecycle`             |
| `source`       | where the fact came from: `board:<board path>#<board id>` or `docs:index`   |
| `status`       | `verified` only. There is no other value: an unverifiable fact is refused    |
| `revision`     | 1 on create, +1 per accepted update; owned by the store                      |
| `effective_at` | when the fact became true (the board row's `updated_at`), `""` if unknown   |
| `supersedes`   | the revision this one replaces, `""` on revision 1                           |
| `owner`        | who owns the fact (`coding-hermes-foreman` for a fleet board row)            |

`status = verified` has a precise meaning here: **the board row is completed AND
its cited commit exists in that repository**. A row without an id, without a
commit, or whose commit does not resolve is refused with the reason spelled out
in the manifest — it is never written with a weaker status.

## 2. Kind vocabulary and the unclassified rule

The wire's closed kind enum is:

```
person, event, concept, message, config, raw_note, lesson, completed, prd
```

mirrored in `memory_fabric/record_contract.py::RECORD_KINDS` (mirror source:
DuckBrain `src/fabric/record-validation.ts::FABRIC_KINDS`, measured live on the
restarted 2026-12-06 daemon). The taxonomy uses the same vocabulary plus one
value that is deliberately NOT a store kind:

| taxonomy kind | stored wire kind | when                                                        |
|---------------|------------------|-------------------------------------------------------------|
| `completed`   | `completed`      | a board row with status complete/completed/done              |
| `lesson`      | `lesson`         | a fact recorded as a lesson (reserved; the seeder does not invent one) |
| `prd`         | `prd`            | the per-project source-document index (§4)                   |
| `unclassified`| `raw_note`       | the source declared a kind outside the enum, or none at all  |

Rules:

- **Kind is never inferred from prose.** `classify()` reads an explicit declared
  value only. A missing value defaults to `completed` *for a completed board row*
  (that is the row's own status, not an inference from its title) and anything
  outside the enum becomes `unclassified`.
- `unclassified` is stored under `raw_note` so an unknown declared kind can never
  be promoted into a semantic one. The record's content still says
  `"kind": "unclassified"`, and the original declared value is kept in the
  content hash payload (`kind_hint`) so a later reclassification changes the
  content hash and produces a revision instead of a silent overwrite.
- A kind outside the enum is also refused by the store (`KIND_NOT_IN_ENUM`), so
  the seeder must classify before it writes — the wire is not the discriminator.

`domain` is a different dimension. A DuckBrain memory row's *domain* filter
(`GET /api/memories?domain=`) is a separate six-value surface; the record kind
becomes the memory row's domain inside the store. The preload therefore reads
records back through keyword recall (`?contains=`, §6), which performs no domain
enum validation.

## 3. The active-project set

A project is ACTIVE for preload when the scheduler registry row satisfies all of:

1. `enabled = 1` and `workdir` is non-empty;
2. the workdir resolves to a directory containing `.git` (a real repository);
3. the workdir's project name and path pass the denylist (§5);
4. the workdir contains `.coding-hermes/board/tasks.jsonl` — a JSONL board. A
   markdown-only board is not parsed;
5. that board contains at least one row with status `complete`, `completed` or
   `done`.

Lanes are grouped by RESOLVED workdir: many scheduler rows share one repository
(ten `speclang-*` lanes point at one checkout), and one repository is one preload
unit. The canonical project name is the shortest lane name in the group; the
fabric namespace is derived from it (§3.1) and every other lane in the group
inherits it, so the same workdir can never be seeded twice under two namespaces.

If two DIFFERENT workdirs derive the same namespace, the first (by resolved path)
claims it and the other is excluded with a `namespace collision` reason. The
manifest lists every exclusion with its reason — nothing disappears silently.

### 3.1 Namespace derivation

The scheduler's `namespace_id` column is not a fabric namespace. The coding
profile's `projects` alias map is the namespace authority: the seeder loads the
profile and applies the reader's `canonical_project_values` to the selected
lane name. For example, `memory-fabric-foreman` → `memory-fabric`. An unmapped
lane retains its exact name; no family is inferred from its spelling.

A namespace outside `^[a-z0-9][a-z0-9_-]{0,127}$` is excluded rather than
rewritten into a namespace different from the reader's. A missing or invalid
profile fails discovery closed.

## 4. What gets seeded

Per active project, at most `--records-per-project` (default 3) completed board
rows plus one document-index record:

- **Completed rows** — newest first by `updated_at`, skipping rows without an id,
  without a commit in the `commit_hash` field, or whose commit does not resolve
  in that repository. The seeder does not read a `commit` field as an alias.
  The scan is bounded (60 rows) so one 1,500-row board cannot dominate a run.
- **Document index** (`kind = prd`) — one record listing up to ten project
  documents (`README.md` + top-level `docs/*.md`, denied paths excluded) with
  each file's relative path, SHA-256 and byte size. It is an index of verified
  bytes, never a copy of the document body, so a doc full of unverified prose
  cannot become a "verified" memory — and a heading that happens to contain a
  key-shaped string cannot fail a whole run. The record body includes
  `docs_total` (all discovered candidate documents) and `docs_indexed` (the
  number successfully read into `documents`). Only the first ten candidates
  are attempted; unreadable candidates are omitted. Both counts contribute to
  the source hash so a changed count produces a revision.

Not seeded, deliberately: test fixtures, scratch output, stand-in boards, doc
bodies, secrets (any hit is a hard failure, §5), and any board row whose commit
cannot be verified. A row's prose `title` is carried as data, not as a claim.

## 5. The denylist (a failure, not a filter line)

The seeder refuses a location or a content match before any wire call:

- **Paths**: the system temp ROOT — the root-level spelling (`/tmp/...`,
  `/temp/...`) and the directory the OS actually resolves for temp
  (`tempfile.gettempdir()`, i.e. `TMPDIR`; `/mnt/ssd/tmp` on the dev host,
  `/tmp` in a CI container) — and any component in `tmp`-adjacent or fixture
  naming: `.hermes`, `scratch`, `evidence`, `tests`, `test`, `fixtures`,
  `fixture`, `stand-in`, `standins`, `sync-workdirs`, `node_modules`, `.venv`,
  `venv`.
  The only exemption from the temp-root rule is **ownership**, never a name: a
  caller that owns a subtree hands that root to the seeder explicitly (a pytest
  run passing its own basetemp), and the production entry point hands nothing.
  A directory that merely carries a `pytest-of-*` component is scratch like any
  other (MFP-063; `docs/evidence/MFP-063/denylist-ownership.md`).
- **Names**: `stand-in`, `standin`, `fixture`, `scratch`, `smoke-test`, `dummy`.
- **Content**: secret-looking tokens (`sk-…`, `AKIA…`, `api_key=`/`api-key:`,
  `x-api-key:`, `BEGIN … PRIVATE KEY`, `bearer <token>`).

A hit among PLANNED records ends the run with exit code 4 before any write, and
the manifest lists the finding. The finding names the RULE and the offset, never
the matched token — a refusal that echoes the secret is a second leak.

## 6. Idempotency and incrementality (content hash, measured)

- Identity: `record_id = sha256(namespace + "|" + key + "|" + content)[:24]`-style
  derivation in `memory_fabric.record_contract.derive_record_id`; the caller `key`
  is `preload:<board id>` (or `preload:documents`), so a board row keeps one
  identity across runs.
- Content hash: `source_hash = sha256(canonical_json(source payload))`, where the
  payload holds the fact's substance (project, board id, commit, title,
  classification, declared kind hint). Revision bookkeeping is NOT part of it.
- Every run reads each planned record before writing anything:
  - absent → `POST` (create, revision 1);
  - present with the same `source_hash` → **duplicate**, nothing written;
  - present with a different `source_hash` → `PATCH` with `expected_revision` and
    `supersedes = <old revision>`, i.e. a new revision, never a second record.
- Measured 2026-12-06 on the live daemon: replaying a byte-identical create — even
  with an explicit `Idempotency-Key` — answers `409 RECORD_EXISTS`, not a 200
  replay. The client treats 409 as a refusal (never retried), so the seeder
  adopts that answer by re-reading the record and comparing hashes. Idempotency
  here is therefore **read-then-write plus content hash**, and the wire's
  idempotency key is a second line of defence, not the mechanism.
- `--apply` is safe to re-run: run 2 reports `duplicates = planned`, `created = 0`.

## 7. Modes, artifacts and exit codes

| mode        | writes | needs a token | produces                                             |
|-------------|--------|---------------|------------------------------------------------------|
| `--dry-run` (default) | no | optional (read-only duplicate census) | coverage manifest |
| `--apply`   | yes    | yes           | manifest + run log                                   |
| `--verify`  | no     | yes           | per-record read-back + per-project keyword recall     |

Artifacts:

- **Coverage manifest** (`--manifest PATH`) — per project: namespace, workdir,
  completed-row count, `docs` (all candidate paths), `docs_total` (their count),
  `docs_indexed` (the count in the planned document-index record, or zero if no
  record is planned), planned writes (key, record id, board id, commit,
  kind, store kind, source hash), duplicates, refusals; plus the excluded list
  with reasons, the totals, and `duplicates_measured` (false when no token was
  supplied, in which case `duplicates` is `null`, never a guess).
- **Run log** (`--run-log PATH`) — mode, timings, every action (created /
  revised / duplicate-skipped) with its record id and revision, denylist
  findings, and the transform's status. Never contains the token.
- **Recall evidence** (`--recall-out PATH`) — for each project: query,
  namespace, record id, memory id, score and hit count.

Exit codes:

| code | meaning                                                                |
|------|------------------------------------------------------------------------|
| 0    | success (dry-run planned, apply completed, verify found everything)    |
| 1    | registry unreadable, malformed board, or a wire failure                |
| 2    | usage error                                                            |
| 3    | `--apply`/`--verify` without a usable token file                       |
| 4    | denylist finding among planned records (nothing written)               |
| 5    | verification failed: a record is missing/mismatched or recall found none |

## 8. Verification contract (AC7)

`--verify` re-derives the same plan from the registry (same inputs, same ids),
reads every record back and asserts the stored `source_hash` and `kind`, then
runs ONE keyword recall per project:

```
GET /api/memories?namespace=<ns>&contains=<first planned board id>&limit=5
```

and matches the hit whose `key` is `/fabric/scoped/<record_id>`. The recall
evidence records `query`, `namespace`, `record_id`, `memory_id`, `score`, `hits`
and `found`. This requires a token with a `memories` table grant (READ is
enough) — the `--fabric-writer` preset does NOT carry it, so a preload token is
minted as `--role=writer` with explicit `fabric_records/fabric_mounts/
fabric_receipts = rw` plus `memories = read`.

## 9. Measured live facts this design rests on (2026-12-06)

- Daemon `:3000` restarted 2026-12-06 01:41 local (pid 3184570), `/health` 200.
- Scoped-record create with `kind=completed` → `201`, revision 1, `persisted:
  true`; `PATCH` with `expected_revision=1` → `200`, revision 2,
  `supersedes: 1`; both revisions persist as distinct memory rows under the same
  `/fabric/scoped/<id>` key and retrieval returns the max revision.
- Identical create replay → `409 RECORD_EXISTS` (see §6).
- `GET /api/memories?contains=<term>` → `200` with `snippet`; `?q=` → `200` with
  a semantic `score`.
- An unknown kind (`spec_packet`) → `400 KIND_NOT_IN_ENUM`.
