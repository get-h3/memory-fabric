# MFP-064 — the CRUD AC ledger records the proven live round trip

Row: **MFP-064**. Date: 2026-12-06. Worktree
`/home/kara/worktrees/memory-fabric-MFP-064` (branch `wt/MFP-064`, base `902cc8d`).
File changed: `tests/test_durable_crud.py` (module docstring + one test comment) and
this evidence file. No product code, no test behaviour, no assertion or fixture
touched. No daemon restart, no token mint, no live record written or read by this
row.

Method: read every claim in the file that asserts something about LIVE state (as
opposed to what the plugin does), then check it against
`docs/evidence/MFP-047/live-rollout.md` and `docs/evidence/MFP-047/pilot-report.json`
at this commit. Only claims an artifact in this repository contradicts were changed,
and each change is dated and cited.

## 1. The stale claim (before)

`tests/test_durable_crud.py:15-16` at base `902cc8d` — the AC coverage map's AC5 row:

```
  AC5 live round trip ........................... NOT HERE (live :3000 predates
                                                  the route — reported, never faked)
```

That was accurate when written. The MFP-043 landing narrative carries the same
observation with its date — the daemon then running (started 2026-12-01 02:02)
answered `404 ROUTE_NOT_FOUND` on `/api/fabric/v1/scoped-records`
(`docs/full-memory-system.md:168-173`, under the `Landing (2026-12-05)` heading).
MFP-062 already flagged this exact pair of lines as stale and left it for a row like
this one (`docs/evidence/MFP-062/gap-table.md:82-84`).

## 2. The change (after)

Line 9 of the docstring now announces the map's currency, and the AC5 row reads:

```
  AC5 live round trip ........................... WIRE PROVEN 2026-12-06 (note below);
                                                  agent-tool verb leg NOT proven here
```

The old text is **kept verbatim** directly under the map (indented as a quote, with
its MFP-043 landing date), followed by this supersession paragraph:

> AC5 history, kept because it explains why this file has no live test. As landed
> for MFP-043 (2026-12-05) the line read: *…NOT HERE…*
>
> That was true at landing: the daemon then running answered `404 ROUTE_NOT_FOUND`
> on `/api/fabric/v1/scoped-records`, so there was nothing honest to observe against
> it. It is no longer true. **Superseded 2026-12-06 (MFP-064):** a live battery drove
> the full round trip on five lane namespaces — create 201 -> read 200 -> update 200
> -> forget 200 -> read-after-forget 410 — against a daemon that serves the route.
>
> What that proves, and what it does not: the battery drives the scoped-record route
> with raw `urllib`, so the WIRE leg is live-proven. The AGENT-TOOL leg —
> `fabric_remember` / `fabric_update` / `fabric_forget` driven by a live agent
> session through this plugin — is still *not* live-proven, and nothing in this file
> claims it: the tests below exercise the tool verbs against a recording or scripted
> client, never against :3000.

Nothing was deleted: the "NOT HERE" text remains in the file as history, with its
date and the note that supersedes it.

## 3. Citation

- `docs/evidence/MFP-047/live-rollout.md:34` — the memory-fabric lane's ladder:
  `CRUD: create=201 rev1 → read=200 rev1 → update=200 rev2 → forget=200 rev3 →
  read-after-forget=410`. The other four lanes are identical at lines **51**
  (code-factory), **68** (chd), **85** (eduos), **102** (auger).
- `docs/evidence/MFP-047/live-rollout.md:6` — `Overall: **PASS** — 5/5 pilots green.`
- `docs/evidence/MFP-047/pilot-report.json` — `generated_at
  2026-12-06T13:06:31+00:00`, six `"pass": true` fields (one overall + one per
  pilot).
- `scripts/pilot_rollout.py:772-834` — the ladder as executed: `wire("POST",
  "/scoped-records", …)` → `wire("GET", …)` → `wire("PATCH", …)` → `wire("DELETE",
  …)` → `wire("GET", …)`. `scripts/pilot_rollout.py:27` states why the battery uses
  raw `urllib`: "so a 410/404 can never be mistaken for a 200".

## 4. Second edit — the ROUTE_NOT_FOUND comment

`tests/test_durable_crud.py` (in `test_wire_recall_maps_absent_tombstone_and_route_missing`)
read:

```
    # 404 ROUTE_NOT_FOUND -> the deployment blocker, never "no record"
```

"the deployment blocker" is a present-tense state designation, and the pilot
disproves it as of 2026-12-06: the live `:3000` daemon serves the route. The
underlying claim is a *classification rule* (a route-missing daemon must never read
as "no record") and it is still right, so the rule is kept and only the state
framing is corrected:

```
    # 404 ROUTE_NOT_FOUND -> a route-missing daemon, never "no record". This is a
    # classification rule, not a live-state claim: the live :3000 daemon has served
    # the route since 2026-12-06 (docs/evidence/MFP-047/live-rollout.md:34).
```

Comment only — the test body, the scripted 404 payload and every assertion are
unchanged.

## 5. Claims checked and left alone

One line per claim examined and deliberately not edited:

- **Module header (lines 3-7)**: "These tests prove the plugin half: the contract
  fields, the local pre-checks … the wire shapes of `/api/fabric/v1/scoped-records`."
  Claims *shapes*, not liveness — the pilot proves the live wire but this sentence
  never denied it. Left alone.
- **AC1/AC2/AC3/AC4/AC6/AC7/AC8 rows of the map**: each names the tests that cover
  it; none makes a claim about deployed state. Left alone.
- **AC9 row** (`suite-wide + docs/full-memory-system.md`): the docs it names were
  corrected by MFP-062; no claim here is contradicted. Left alone.
- **`test_deprecated_write_never_claims_ok_without_persisting`** — the comment `# stub:
  always unavailable` describes a fixture, not the daemon. Left alone.
- **The three `http://127.0.0.1:3000/...` assertions (lines 556, 608 and 637 of the
  edited file)**: they pin the URL the *client* composes, against the route constant
  the product uses (`memory_fabric/record_contract.py:33::SCOPED_RECORDS_ROUTE`), and
  the pilot exercised that same path live. Not a live-state claim. Left alone.
- **`test_wire_recall_maps_absent_tombstone_and_route_missing` behaviour**: 200 →
  record, 404 `RECORD_NOT_FOUND` → absent, 410 `RECORD_DELETED` → absent+tombstone
  with revision, 404 `ROUTE_NOT_FOUND` → `WireUnavailable`. Every one of those
  branches is still the correct contract (the pilot observed 410 `RECORD_DELETED` on
  the read-after-forget leg, `live-rollout.md:34`). Only the comment above it changed.
- **`_ScopedRefusalWire` / `_ScriptedExchange` / `_wire` helper docstrings**: describe
  the harness. Left alone.
- **`test_server_side_size_refusal_is_reported_as_a_refusal` (MFP-055)**: its claim is
  about the two-layer cap, which MFP-055 proved live
  (`docs/evidence/MFP-055/budget-enforcement.md`); nothing in MFP-047 contradicts it.
  Left alone.

Out of scope for this row, listed so the foreman can file them:
`memory_fabric/client.py:294-296` ("a daemon that predates this route") keeps the
same stale framing; MFP-062 examined it and deliberately kept it because the
fail-closed rule is correct (`docs/evidence/MFP-062/gap-table.md:87-90`). Docs under
`.coding-hermes/` are append-only history and were not touched.

## 6. Gates

```
$ .venv/bin/python -m pytest -q
871 passed in 62.89s (0:01:02)

$ .venv/bin/python -m ruff check .
All checks passed!

$ .venv/bin/python -m ruff format --check .
113 files already formatted
```

The suite result is unchanged from base (871 at MFP-063's landing), which is the
point of a docs-only row: the test-file diff is 2 hunks, neither of them code, plus
this evidence file.

Citation check (run at this commit): `docs/evidence/MFP-047/live-rollout.md`,
`docs/evidence/MFP-047/pilot-report.json`, `scripts/pilot_rollout.py`,
`docs/full-memory-system.md` and `docs/evidence/MFP-062/gap-table.md` all exist; each
`file:line` anchor named above was matched by content (`grep -n` on the quoted
string).
