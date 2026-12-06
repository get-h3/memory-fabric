# MFP-059 — the pilot battery's own control rows

Addresses the MFP-048 finding 5 / Re-test B residue: the pilot battery's control
records (`mfp047-*` ids, content labelled `pilot round-trip control`) were left
in every pilot namespace, where the audit's grep matched 54 lines in
`chd-foreman` alone. Two things changed:

1. the rows the historical runs left behind are deleted, per row, with read-back
   proof (this document), and
2. `scripts/pilot_rollout.py` now deletes the rows each lane's legs create and
   fails the lane when any pilot-prefixed residue survives (`AC5c`).

Run date: 2026-12-06 (UTC). Daemon: `http://127.0.0.1:3000` (already running; it
was never restarted, stopped or reconfigured). Tokens were read at runtime from
`~/.hermes/cache/scratch/mfp047-{read-,}tok-<namespace>.json` and are never
printed here.

## Which routes, and why

| purpose | route | why |
| --- | --- | --- |
| enumerate | `GET /api/memories?namespace=<ns>&prefix=/fabric/scoped/&limit=1000` (paged) | the residue IS memory rows: a scoped record is stored append-only, one row per revision, all under the deterministic key `/fabric/scoped/<record id>` |
| delete | `DELETE /api/memories/<row-id>?namespace=<ns>` → `204`, followed by `GET /api/memories/<row-id>` → `404 NOT_FOUND` | this is the row-level removal; the row id is a uuid, so the delete is addressed at the exact row we listed |
| **not** used | `DELETE /api/fabric/v1/scoped-records/<id>` | it only appends the record's next revision as a tombstone. The AC5 leg had already forgotten the record, so this route answers `410 RECORD_DELETED` forever while the rows the grep sees stay in place |

Row deletion in duckbrain is itself a tombstone append: the newest row per id
wins and tombstoned ids drop out of listings (`__rn = 1 AND action !=
'tombstone'`), so "removed" here means "not readable and not listed", while the
JSONL history stays append-only. Absence is therefore proven twice per row —
`GET` on the row id, and a re-listing of the key prefix.

The token used is the lane's **read** token: the `--fabric-writer` preset's
`tableGrants` map excludes `memories`, so it is the no-table-map principal that
the memories surface admits (verified live: 204s below).

## BEFORE

Counted with the prefix rule the task specifies — ids starting `mfp047-` or
`mfp055-`. Example ids: `mfp047-crud-chd-20261206t152551z`,
`mfp047-crud-memory-fabric-20261206t153044z`, plus two older probes named
`mfp047-raw-probe-1` (memory-fabric-foreman) and `mfp047-diag-probe`
(auger-foreman) — see "The two odd ids" below.

| namespace | pilot records | pilot rows | audit grep lines |
| --- | --- | --- | --- |
| memory-fabric-foreman | 22 | 66 | 63 |
| code-factory-pm | 21 | 63 | 63 |
| chd-foreman | 21 | 63 | 63 |
| eduos-dexdat-com-co-foreman | 21 | 63 | 63 |
| auger-foreman | 22 | 64 | 63 |
| **total** | **107** | **319** | **315** |

"pilot rows" counts memory rows; each record left three (rev 1, rev 2, and the
AC5 forget revision), one record left a single diagnostic row. The audit's 54
matching lines in `chd-foreman` were taken at commit `cdcc448`; more battery
runs have happened since, which is why this census reads 63 — the residue grew,
it never shrank.

## Removal receipts

`DELETE /api/memories/<row-id>` answered **204 for every row**, and the
follow-up `GET` on that row id answered **404 NOT_FOUND** for every row. Nothing
failed, nothing is still listed.

| namespace | attempted | deleted (204) | absent after (404) | failed | still present | rows after |
| --- | --- | --- | --- | --- | --- | --- |
| memory-fabric-foreman | 66 | 66 | 66 | 0 | 0 | 0 |
| code-factory-pm | 63 | 63 | 63 | 0 | 0 | 0 |
| chd-foreman | 63 | 63 | 63 | 0 | 0 | 0 |
| eduos-dexdat-com-co-foreman | 63 | 63 | 63 | 0 | 0 | 0 |
| auger-foreman | 61 + 3 | 64 | 64 | 0 | 0 | 0 |
| **total** | **319** | **319** | **319** | **0** | **0** | **0** |

`auger-foreman` was cleaned in two steps: a 3-row pilot on one record first
(`mfp047-crud-auger-20261206t120438z`, rows `774a9ca6-…`, `7779a024-…`,
`32a4aab6-…`, all 204 → 404) to prove the route on live data before touching the
rest, then the remaining 61 rows. The 3 trial rows are included in the 319.

Sample receipt (chd-foreman, first rows of the run):

```json
{"delete_status": 204, "read_after_status": 404, "read_after_code": "NOT_FOUND",
 "record_id": "mfp047-crud-chd-20261206t152551z",
 "row_id": "ff977d16-de58-4678-a9a1-4b3ff97c2b6d"}
```

### The two odd ids

`mfp047-raw-probe-1` (3 rows) and `mfp047-diag-probe` (1 row) match the prefix
rule and carry `source: "MFP-047"`, but neither name appears anywhere in this
repository or in `/home/kara/memory-fabric-plugin` — they are not written by the
current legs. They are early MFP-047 manual probes, in scope by the prefix rule,
so they were removed like the rest (204 → 404, receipts above). Recorded here so
nobody later thinks the battery produced them.

## AFTER

The audit's grep, repeated verbatim (`scripts/pilot_rollout.py` and
`~/.hermes/cache/scratch/mfp059-grep.py` do the same thing):

```bash
for ns in memory-fabric-foreman code-factory-pm chd-foreman \
          eduos-dexdat-com-co-foreman auger-foreman; do
  curl -sS -H "x-api-key: $(jq -r .token ~/.hermes/cache/scratch/mfp047-read-tok-$ns.json)" \
    "http://127.0.0.1:3000/api/memories?namespace=$ns&limit=200" \
  | jq -r '.items[].content' | grep -Eic 'pilot round-trip control|mfp047-crud'
done
```

```
memory-fabric-foreman            items= 8  audit_grep_lines= 0  prefix_rows= 0
code-factory-pm                  items= 4  audit_grep_lines= 0  prefix_rows= 0
chd-foreman                      items= 4  audit_grep_lines= 0  prefix_rows= 0
eduos-dexdat-com-co-foreman      items= 4  audit_grep_lines= 0  prefix_rows= 0
auger-foreman                    items= 4  audit_grep_lines= 0  prefix_rows= 0
```

The rows that remain are the namespaces' real records (8 product rows in
memory-fabric-foreman, 4 in each other lane) — no non-pilot row was touched:
memory-fabric-foreman went 74 → 8 items, exactly the 66 residue rows; the other
lanes went 67 → 4 (63 rows) and auger 65 → 4. A second, independent check:
`GET /api/memories?namespace=<ns>&prefix=/fabric/scoped/` returns **no
pilot-prefixed key** in any of the five namespaces.

## The battery now cleans up after itself

`scripts/pilot_rollout.py` gained:

* `MemoryRowClient` — the row-level surface (`list_rows` / `delete_row` /
  `read_row`), documented with the reason the fabric scoped-record DELETE cannot
  do this job;
* `cleanup_target_ids(record_id, budget)` — the ids a lane is *provably* known to
  have persisted: the CRUD record always, a budget-leg arm only when it reports
  `persisted: true` (a refused write leaves no row, and deleting a row that never
  existed proves nothing);
* `cleanup_created_rows(client, namespace, record_ids)` — deletes the rows of
  those ids, proves each one absent, then rescans the namespace for **any**
  pilot-prefixed record and reports the survivors as `residual_ids`;
* the lane record gains `cleanup: {records, rows_seen, attempted, deleted,
  absent_after, failed[], residual_ids[], ok}` and the check `ac5c_cleanup`
  feeds `pass`; the report gains a top-level `cleanup_residue` map (alias →
  residual ids), so a caller can see the answer without walking every lane.

A run of the battery against the cleaned store, `docs/evidence/MFP-059/pilot-report.json`:

```
{"alias": "chd", "pass": true, "checks": {"ac2_tag": true, ..., "ac5c_cleanup": true}}
```

the per-lane cleanup block for `chd` as written by that run:

```json
{"namespace": "chd-foreman",
 "records": ["mfp047-crud-chd-20261206t155701z"],
 "rows_seen": 3, "attempted": 3, "deleted": 3, "absent_after": 3,
 "failed": [], "residual_ids": [], "ok": true}
```

and its top-level answer, `cleanup_residue` — what a repeat of the audit's grep
would find per lane after the run:

```json
{"auger": [], "chd": [], "code-factory": [], "eduos": [], "memory-fabric": []}
```

All five lanes reported `ok: true`, `residual_ids: []`, and all five lanes
passed; the audit grep re-run after that battery run is the AFTER table above —
0 lines everywhere. The run wrote its control rows, cleaned them, and left the
store exactly as it found it (8/4/4/4/4 items before and after).

## The gate is not vacuous (live negative control)

A cleanup that can only ever say "ok" would be worthless. `~/.hermes/cache/scratch/mfp059-negctl.py`
creates one real pilot-prefixed record in `chd-foreman` and drives the helper:

```
create: 201 record_id: mfp047-negctl-20261206t155159z-d3666bdd revision: 1
scan-with-residue: ok= False residual_ids= ['mfp047-negctl-20261206t155159z-d3666bdd']
cleanup: attempted= 1 deleted= 1 absent_after= 1 failed= [] ok= True residual_ids= []
rows-after: 0
pilot-prefixed rows still listed: 0
```

Residue present → `ok: false` and the id named; cleanup → `ok: true`, and the
control row is gone from the store afterwards. Had the historical residue still
been there, every lane's `ac5c_cleanup` would have failed this way.

## Unit tests

`tests/test_pilot_cleanup.py` (8 tests, fake row client — no daemon, no socket;
`tests/conftest.py` arms a network audit hook for exactly that):

* deletes exactly the rows of the ids it was handed, leaves a sibling record in
  place and reports it in `residual_ids` (`ok: false`);
* a second pass over that id clears the namespace (`residual_ids: []`,
  `ok: true`);
* a delete that answers 500 is reported (`kind: delete`, `status: 500`) **and**
  the surviving row is reported as `read-after` + residual — a 204 is not
  absence;
* a record whose rows are all gone does not fail (`attempted: 0`, `ok: true`) —
  a refused write must not look like a failed cleanup;
* only `mfp047-`/`mfp055-` records count as residue: `/fabric/scoped/release-007-control`
  and product rows are neither residual nor targeted;
* `cleanup_target_ids` includes a budget arm only when it reported `persisted`.

Red proof: with `scripts/pilot_rollout.py` reverted to `5dd95b2` (tests kept),
all 8 tests fail — the helpers do not exist in the pre-fix tree.

## Residuals / honesty

* Nothing failed to delete: 319/319 rows went 204 → 404, zero residual ids.
* The two probe ids could not be attributed to a current leg; they were removed
  under the task's prefix rule and are named above.
* The battery's cleanup deletes only ids its own legs persisted **in the run that
  just happened**; historical residue in a lane is reported as `residual_ids`
  (and fails `pass`) rather than being swept silently — that is deliberate: the
  audit's complaint was invisible accumulation, and a run that silently deletes
  someone else's rows would be a worse defect.
* `chd`'s pre-cleanup grep count here is 63, not the audit's 54, because more
  battery runs happened between the audit commit and this cleanup. The residue
  never shrank on its own; that is the finding.
