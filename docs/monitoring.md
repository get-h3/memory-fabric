# Ossification watchdog (MFP-009)

Day-one audit over **two inputs only**:

1. **Change events** — `duckbrain.change.v1` row-change events from
   `GET <base>/api/ns/<namespace>/changes` (Server-Sent Events).
2. **Fabric receipts** — the mount/evict receipts the controller emits per turn.

The watchdog is plugin-side, read-only analysis. It opens no storage, keeps no
ledger, writes no log file and invents no endpoint: it reads a window that the
caller already made fetchable, and it fails closed when either input class is
missing. Storage, retention and event fanout remain DuckBrain's job (DF-2026-32/33).

Layout:

| piece | what it is |
|---|---|
| `memory_fabric/monitoring.py` | pure analysis: `analyze(changes, receipts, *, thresholds=...) -> Verdict`, plus `human_summary(verdict)` and `unavailable_verdict(reason)`. No I/O, no clock, no module-level mutable state. |
| `scripts/memory_fabric_watchdog.py` | the audit CLI: fetches the two inputs, calls `analyze`, prints the verdict. **Checkout-only** — ships in neither the wheel nor the sdist; running it requires a git clone of this repository (https://github.com/get-h3/memory-fabric). |

## Signals

| signal | meaning | healthy denominator |
|---|---|---|
| `pin_accretion_rate` | pin-bearing mount deltas ÷ mount deltas that carried a `pinned` flag | `pin_rated_deltas` |
| `pin_net_growth` | pin-bearing deltas − pin-release deltas (`pin_growth_trend` = growing/flat/shrinking) | — |
| `pin_unknown_deltas` | mount deltas with no pin flag — counted as **unknown**, never as unpinned | — |
| `unscoped_write_count` / `unscoped_write_rate` | writes with no scoped identity (blank `session_id`) or a quarantine marker, over all write attempts | `write_attempts` |
| `unclassified_write_count` | writes with no scope columns at all — unknown, not scoped | — |
| `supersession_count` / `supersession_rate` | restatement/supersession evidence: receipts whose `trigger` is exactly `T7`/`reslice`, or a row carrying an explicit `supersedes`/`superseded_by` | `supersession_denominator` = receipts + mount-row change events |
| `receipt_gap_count` | explicit gaps (`receipt_gap`, `expected_turn` mismatch) + sessions that changed mounts and were never receipted | — |
| `unknown_trigger_counts` / `unknown_event_count` | names the window could not classify — reported, never reclassified | — |

Window metadata (`window`) carries first/last `ts`, first/last `cursor`, turn
range, per-table/per-op/per-trigger counts and the mount tables consulted.
Every denominator is echoed in `denominators` so a rate can always be re-derived.

## Thresholds

`Thresholds` is a frozen dataclass; the shipped defaults live in
`DEFAULT_THRESHOLDS` and nothing mutates them. Pass a different instance to
change policy — the module holds no configuration state.

| field | default |
|---|---|
| `pin_accretion_rate` | `0.5` |
| `pin_net_growth` | `3` |
| `unscoped_write_rate` / `unscoped_write_count` | `0.00` / `1` (any unscoped write alarms) |
| `supersession_rate` / `supersession_count` | `0.20` / `3` |
| `receipt_gap_count` | `1` |
| `min_change_events` / `min_receipts` | `1` / `1` |

An out-of-range value (rate outside `0..1`, a count below `1`) raises
`ValueError` at construction: fail closed, never a silent clamp.

## Verdict

```json
{
  "healthy": false,
  "status": "insufficient_evidence",
  "reasons": ["insufficient evidence: ...", "alarm: ..."],
  "signals": {"pin_accretion_rate": null, "...": "..."},
  "window": {"changes_count": 0, "...": "..."},
  "denominators": {"change_events": 0, "receipts": 0, "...": "..."}
}
```

`status` is one of `healthy`, `alarm`, `insufficient_evidence`, `degraded` (an
input URL was unavailable) or `invalid_input`. **Absence is never health**: a
required input class that is missing, an empty window, or a rate with no
denominator yields `insufficient_evidence` with a `null` rate — not a healthy
zero. An alarm observed on partial evidence is reported in `reasons`, but the
status stays non-healthy.

## CLI

Checkout-only: the watchdog CLI ships in neither the wheel nor the sdist —
these commands require a git clone of this repository
(https://github.com/get-h3/memory-fabric).

```bash
export DUCKBRAIN_FABRIC_API_KEY=...            # sent as the x-api-key header
export MEMORY_FABRIC_BASE_URL=http://127.0.0.1:3000   # optional, this is the default

# receipts from an export (JSONL or a JSON array)
python3 scripts/memory_fabric_watchdog.py \
  --namespace my-project \
  --receipts-file /var/tmp/fabric-receipts.jsonl \
  --limit 500 --timeout 15

# receipts from a URL you already run (the CLI invents no fabric route)
python3 scripts/memory_fabric_watchdog.py \
  --namespace my-project --receipts-url https://fabric.example/receipts.json

# resume a feed from a known cursor
python3 scripts/memory_fabric_watchdog.py --namespace my-project \
  --receipts-file receipts.jsonl --cursor dbch1.01J...
```

| flag | default | notes |
|---|---|---|
| `--namespace` | `$MEMORY_FABRIC_NAMESPACE` | required |
| `--limit` | `200` | client-side cap on collected change events; the route grammar has no limit parameter |
| `--cursor` | — | opaque `dbch1.*` cursor (Last-Event-ID replay) |
| `--timeout` | `10` | per-read socket timeout, seconds; feed establishment is floored at 30s and a ready-but-quiet window exits after a 2s idle grace (see below) |
| `--base-url` | `$MEMORY_FABRIC_BASE_URL` or `http://127.0.0.1:3000` | |
| `--receipts-file` | — | JSONL, or a JSON array/`{"receipts": [...]}` |
| `--receipts-url` | — | must return receipts JSON; a 404/outage is a degraded verdict |

### Receipt ledger shapes (the real file)

DuckBrain keeps one global receipts ledger at
`/home/kara/duckbrain/namespaces/.fabric-receipts/fabric-receipts.jsonl`
(`project_ns` is a column, not a directory — MFH-007). Each line is an
**envelope**: `stored_at`, `receipt_key`, `observation_hash`,
`idempotency_key`, and the receipt payload under `receipt{}`:

```json
{"stored_at":"...","receipt_key":"...","observation_hash":"...","idempotency_key":"...","receipt":{"session_id":"...","turn":1,"trigger":"T0","mounted":[],"evicted":[],"engine_calls":[]}}
```

The watchdog unwraps `receipt{}` before reading fields, so the live ledger
links sessions and its mount deltas count. A bare (unwrapped) receipt is
still accepted. A receipts source that contains rows but exposes **no**
session identity on any row is refused with `invalid_input` and exit `3`:
"receipts counted, zero sessions linked" is never reported as health.

One machine-readable JSON verdict goes to **stdout**; a concise human summary
goes to **stderr**. Real failures (`invalid_input`, `degraded`) print a line
containing `MEMORY_FABRIC_WATCHDOG_ERROR`; threshold alarms use
`MEMORY_FABRIC_WATCHDOG_ALARM`; a legitimate `insufficient_evidence` non-verdict
uses `MEMORY_FABRIC_WATCHDOG_INSUFFICIENT` — never the ERROR marker, so
`hermes logs errors` does not alarm on every quiet window. A degraded/partial
window is flagged with `MEMORY_FABRIC_WATCHDOG_NOTE`.

### Feed establishment and wall time (MFP-039)

The change feed is a long-lived SSE stream: the daemon answers with one
`duckbrain.ready.v1` frame (measured first-frame latency 5.5-13s on a healthy
local daemon) and then only heartbeats; it never closes. The read is therefore
bounded by evidence, not by the socket timeout:

1. **Establishment** (connect + response headers + ready frame): budget
   `max(--timeout, 30s)`. The daemon flushes headers with the first body chunk,
   so this floor covers the opener call too — a tightened `--timeout` can no
   longer misclassify a healthy quiet daemon as `invalid_input`/TimeoutError.
   A timeout in this phase means the backend is genuinely unservable and stays
   `invalid_input`.
2. **Ready seen, zero change events**: the change leg is PRESENT-but-empty and
   waiting longer adds no evidence, so the read stops after
   `min(--timeout, 2s)` of silence (an absolute deadline — heartbeats cannot
   stretch it).
3. **Change events flowing**: the per-read `--timeout` applies, as before.

Every successful read records its receipt in the verdict at
`window.changes_feed`: `present`, `ready_frame_seen`, `change_leg`
(`present` / `present-but-empty` / `no-ready-frame`), `change_events_received`,
`quiet`, `ttfb_seconds`, `elapsed_seconds`, `establish_budget_seconds` and
`idle_grace_seconds`.

### Exit codes

| code | status | marker | meaning |
|---|---|---|---|
| `0` | `healthy` | — | both input classes present, denominators populated, no threshold fired |
| `2` | `alarm` | `MEMORY_FABRIC_WATCHDOG_ALARM` | the window is evidenced and a default/custom threshold fired |
| `3` | `insufficient_evidence` | `MEMORY_FABRIC_WATCHDOG_INSUFFICIENT` | the inputs were read but the window cannot prove health (e.g. a quiet namespace: ready frame seen, zero change events) — a non-verdict, not an error |
| `3` | `degraded` | `MEMORY_FABRIC_WATCHDOG_ERROR` | an input URL was unavailable (e.g. receipts URL 404/outage) |
| `3` | `invalid_input` | `MEMORY_FABRIC_WATCHDOG_ERROR` | missing receipts source, missing credential, unreadable file, unreachable backend, malformed frame/argument |

`3` deliberately covers bad usage too: argparse is overridden so a typo can never
be confused with the `2` alarm.

Credentials come from the environment only — never a flag, because flags land in
`ps`. No credential value is echoed into the verdict.

## Tests

```bash
python3 -m pytest tests/test_monitoring.py tests/test_watchdog_feed.py -q
ruff check .
```

The suite is hermetic: the change feed and receipts URL are driven through an
injected opener, so no test opens a socket. `tests/test_watchdog_feed.py`
reproduces the live wire shape (ready frame, then heartbeats, then a socket
timeout) to pin the MFP-039 classification and wall-time contract.
