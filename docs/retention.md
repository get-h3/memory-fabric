# Retention and record scale (MFP-046)

Record-scale and retention governance for the Memory Fabric plugin:
per-record/per-kind/per-project byte caps, per-key revision caps, retention
classes with TTL, tombstone-vs-hard-delete policy, namespace caps and the
read-only `fabric_budget` tool.

**Two-system law:** storage of record is **DuckBrain**. This plugin owns
*policy* only — it refuses bad writes before any wire I/O, computes
compaction proposals, and emits receipts. It never persists records in a
plugin-local database and never deletes anything: every compaction/TTL
outcome is a proposal or a dry-run plan that only the store can execute.

All policy lives in `memory_fabric/retention.py` (pure, deterministic, no
I/O). Every refusal and proposal carries a machine-readable `reason` code
plus a human string; fail-closed means an unknown retention class, an
unknown record kind or an ambiguous policy is a typed refusal, never an
inferred default that deletes.

## Retention classes and storage cost

Three classes, with plugin defaults (overridable per project):

| class       | default TTL | storage cost |
|-------------|-------------|--------------|
| `ephemeral` | 7 days      | short-lived working notes; expected to be compacted or tombstoned within days — cheapest class to keep, most expensive to hoard |
| `working`   | 90 days     | active project memory; kept for a quarter, then compaction candidates — moderate storage cost |
| `durable`   | none        | long-lived facts and decisions; no TTL expiry, pays full storage until an explicit, receipted forget — the most expensive class to keep |

The storage cost column is the policy object's own `storage_cost` string, so
this table cannot drift from the code (a test asserts the equality).

Per-project overrides (`ProjectOverride` in `retention.py`, validated
fail-closed at policy build) can retune a class TTL, the per-record cap, the
per-key revision cap, per-kind caps and the namespace soft/hard caps for one
namespace. An override naming an unknown class or kind refuses the whole
policy (`PolicyError`).

**A record cannot silently change class through update.** `fabric_update`
with a `retention_class` is refused `RETENTION_CLASS_CHANGE_REFUSED` unless
the caller proves the current class (from a prior recall) matches; the field
is never sent to the store on update. Changing class is a deliberate
forget + remember — both receipted.

## Caps (enforced pre-wire)

- **Per-record** (`SIZE_OVER_CAP`): canonical request bytes over the cap
  (default 64 KiB, the store's own measure) refuse before any wire call; the
  refusal carries `cap` and `record_bytes`. Exactly-at-cap is allowed.
- **Per-kind** (`KIND_SIZE_OVER_CAP`): an optional per-kind cap, same
  pre-wire enforcement.
- **Namespace soft/hard** (`NAMESPACE_SOFT_CAP` / `NAMESPACE_HARD_CAP`):
  usage at the soft cap emits a **warning plus a compaction proposal**;
  usage at the hard cap additionally refuses new writes. Both edges emit the
  warning and the proposal — silent deletion is never an outcome.

## Revision caps and compaction

Each key keeps at most `max_revisions` revisions (default 5). Compaction
happens **only** through the explicit, receipted policy
`revision-cap:oldest-non-pinned-first`: `select_compaction` proposes the
oldest non-pinned revisions until the key is under cap. Pinned revisions are
never selected — when pins alone keep the key over cap the proposal carries a
`REVISION_CAP_PINNED` warning instead of touching them. A proposal is never
an execution.

## TTL: dry run by default

`plan_ttl` evaluates record ages against the class TTLs and returns a
**plan**. The default is a dry run: every expired record gets a receipt
naming the record, its class and the policy (`ttl:<class>`), and **zero
deletions** happen. Deletion requires explicit configuration
(`enforce=True`) and still only produces the receipt set for the store to
execute. Rows with an unknown class or a missing/ambiguous timestamp are
refused (`RETENTION_CLASS_UNKNOWN` / `TTL_RECORD_INVALID`) — age and class
are never guessed.

## Tombstone vs hard delete

Soft-delete (tombstone) is the default everywhere: `fabric_forget` tombstones,
and TTL plans default to tombstone. Hard delete requires a typed
`OwnerApproval` — an explicit owner-policy flag with a **named source**, never
an environment guess. Without one, `HARD_DELETE_REFUSED`
(`OWNER_POLICY_REQUIRED`) is the answer, pre-wire, and TTL plans fall back to
the tombstone. With one, the approval's source rides the delete request so
the store's policy gate can audit who approved; execution stays server-side.

## `fabric_budget` (read-only)

`fabric_budget` reports the per-record, per-kind and per-project caps from the
same policy object the write path enforces, plus the class table and the
per-key revision cap. The plugin stores nothing, so usage figures
(`record_bytes`, `project_bytes`, `kind_bytes`) are caller-supplied. With no
usage supplied the report gives the caps with `usage_source: "none"`,
`measured: false`, `used_bytes`/`remaining_bytes` as `null` and a
`usage_source_detail` naming the missing surface: **unmeasured is not zero**.
No usage counter exists to wire yet — DuckBrain's fabric API
(`mounts`/`records`/`receipts`/`binding`/`scoped-records`) serves no
per-namespace byte total, so a real source is server-side (owner) work.
Invalid usage (unknown keys, negative counts, unknown kinds) is a typed
refusal. The tool performs no wire I/O, no mounts and no writes, and refuses
unscoped sessions and undeclared projects fail-closed.
