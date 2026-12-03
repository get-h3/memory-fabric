"""Ossification watchdog analysis — change events + receipts ONLY (MFP-009).

Layer/consumer logic only (two-system law): this module stores nothing, opens
no socket, and reads nothing but the data its caller already fetched. DuckBrain
owns the rows, the receipt ledger and the event fanout; this module owns the
*reading of them*.

Inputs (wire-shaped, additive-tolerant, never invented)
-------------------------------------------------------
``changes``
    ``duckbrain.change.v1`` row-change events as served by
    ``GET /api/ns/:ns/changes`` (protocol doc sec 1 observability). The
    minimum this module reads from one event is ``{table, op, row|record}``
    plus the optional ``cursor``/``ts``. Real v1 frames carry ``version``,
    ``cursor``, ``namespace``, ``table``, ``op``, ``row``, ``position``,
    ``committedAt``, ``tombstone``, ``schemaVersion`` and ``key``; the CLI
    attaches ``type: duckbrain.change.v1``. Extra fields are ignored, never
    required, and nothing is ever derived from a field the wire did not send.

``receipts``
    Fabric receipt records shaped at minimum
    ``{session_id, turn, trigger, mounted[], evicted[]}`` plus additive fields
    (``pack_hash``, ``evicted_chars``, ``hold_ms``, guard markers). A
    ``mounted``/``evicted`` entry is either a URI string (this plugin's
    controller shape — no pin flag, therefore UNKNOWN pin status, never
    "unpinned") or a mapping that may carry ``pinned``.

What is never consulted: no mount-table dump, no ledger file, no local state,
no clock. Anything the inputs do not carry is reported as UNKNOWN — never as a
healthy zero (PRD v0.4 anti-ossification guards: denominators must be honest;
absence of data is never healthy).

Verdict contract
----------------
:func:`analyze` returns a :class:`Verdict` carrying ``healthy``, ``status``,
``reasons``, ``signals``, ``window`` and ``denominators``. ``healthy`` is only
ever True when BOTH input classes are present AND both alarm denominators are
populated AND no threshold alarm fired. Missing inputs and ambiguous
denominators produce a typed non-healthy verdict (``insufficient_evidence`` or
``invalid_input``), never a guessed 0.

Thresholds are a frozen :class:`Thresholds` value passed by the caller; the
module ships one immutable default and keeps no mutable module state.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from types import MappingProxyType
from typing import Any, Dict, List, Optional, Tuple, TypeGuard

CHANGE_EVENT_TYPE = "duckbrain.change.v1"

# Verdict statuses (closed set).
STATUS_HEALTHY = "healthy"
STATUS_ALARM = "alarm"
STATUS_INSUFFICIENT = "insufficient_evidence"
STATUS_INVALID = "invalid_input"
STATUS_DEGRADED = "degraded"

# A row change is a WRITE when it inserts or updates; a delete is a removal and
# is never counted as an unscoped write (it is counted as a mount release when
# the row is a mount row).
WRITE_OPS = frozenset({"insert", "update"})

# Declared fabric tables (protocol doc sec 1.1). A row that LOOKS like a mount
# row is treated as one on any table — the event names the table, the row names
# the shape; neither is inferred.
MOUNT_TABLES = frozenset({"fabric_mounts", "fabric_mount", "mounts"})

# Trigger catalog: T0 (session initialize), T5 (cold unmount), reslice (mount
# replacement), manual (operator tool), T7/supersession/restatement (the
# restatement family the PRD guards against). Names are EXACT strings: an
# unrecognized name is counted as unknown, never reclassified — a "restate"
# typo must not silently become restatement evidence.
KNOWN_TRIGGERS = frozenset(
    {"T0", "T5", "T7", "reslice", "manual", "supersession", "restatement"}
)
SUPERSESSION_TRIGGERS = frozenset({"T7", "reslice", "supersession", "restatement"})

# Explicit unscoped markers a row/receipt may carry (fail-closed law: a graded
# unknown identity is unscoped; a quarantined write is an unscoped write).
UNSCOPED_STATUS_VALUES = frozenset({"quarantined", "unscoped"})
UNSCOPED_GRADE_VALUES = frozenset({"unknown"})

# Scope columns a write row may carry. A row whose present scope columns are
# ALL blank has no scoped identity; a row with NO scope column at all is
# UNCLASSIFIABLE (reported separately, never counted as scoped or unscoped).
SCOPE_KEYS = ("session_id", "project", "project_ns", "chat_id", "thread_id", "scope")

# Timestamp field spellings: the CLI's attached ``ts`` and the v1 wire's
# ``committedAt``. Anything else is not a timestamp.
TS_KEYS = ("ts", "committedAt")


# ---------------------------------------------------------------------------
# threshold policy
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Thresholds:
    """Alarm thresholds — configurable by construction, never mutated.

    Every alarm is ``count >= <x>_count AND rate >= <x>_rate`` (receipt gaps
    are count-only). A count threshold must be >= 1 so that zero evidence can
    never alarm; ``min_*`` may be 0 to drop that evidence requirement.
    """

    # evidence requirements — 0 disables the requirement
    min_change_events: int = 1
    min_receipts: int = 1

    # sustained pin accretion
    pin_net_growth: int = 3
    pin_accretion_rate: float = 0.5

    # unscoped / quarantined writes (default rate 0.0 => any unscoped write)
    unscoped_write_count: int = 1
    unscoped_write_rate: float = 0.0

    # restatement / supersession churn
    supersession_count: int = 3
    supersession_rate: float = 0.2

    # receipt ledger gaps
    receipt_gap_count: int = 1

    def __post_init__(self) -> None:
        for name in ("min_change_events", "min_receipts"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(
                    f"Thresholds.{name} must be a non-negative int, got {value!r}"
                )
        for name in (
            "pin_net_growth",
            "unscoped_write_count",
            "supersession_count",
            "receipt_gap_count",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(
                    f"Thresholds.{name} must be an int >= 1 (0 would alarm on "
                    f"zero evidence), got {value!r}"
                )
        for name in (
            "pin_accretion_rate",
            "unscoped_write_rate",
            "supersession_rate",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"Thresholds.{name} must be a rate, got {value!r}")
            if not 0.0 <= float(value) <= 1.0:
                raise ValueError(
                    f"Thresholds.{name} must be within [0, 1], got {value!r}"
                )


# The shipped policy. Frozen dataclass instance: immutable, shared freely.
DEFAULT_THRESHOLDS = Thresholds()


# ---------------------------------------------------------------------------
# verdict
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Verdict:
    """One watchdog verdict. ``healthy`` is True only for ``STATUS_HEALTHY``."""

    healthy: bool
    status: str
    reasons: Tuple[str, ...]
    signals: Mapping[str, Any]
    window: Mapping[str, Any]
    denominators: Mapping[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """JSON-ready copy (fresh dicts — callers cannot mutate the verdict)."""
        return {
            "healthy": self.healthy,
            "status": self.status,
            "reasons": list(self.reasons),
            "signals": dict(self.signals),
            "window": dict(self.window),
            "denominators": dict(self.denominators),
        }


def _verdict(
    status: str,
    reasons: Iterable[str],
    signals: Optional[Mapping[str, Any]] = None,
    window: Optional[Mapping[str, Any]] = None,
    denominators: Optional[Mapping[str, Any]] = None,
) -> Verdict:
    reason_tuple = tuple(reasons)
    return Verdict(
        healthy=status == STATUS_HEALTHY,
        status=status,
        reasons=reason_tuple,
        signals=MappingProxyType(dict(signals or {})),
        window=MappingProxyType(dict(window or {})),
        denominators=MappingProxyType(dict(denominators or {})),
    )


def unavailable_verdict(reason: str, *, status: str = STATUS_INVALID) -> Verdict:
    """Typed non-healthy verdict for an input the audit could not obtain.

    Used by the CLI when an input is missing, unreadable or unavailable: the
    audit cannot prove health, so counts are reported as ``None`` (unknown),
    never as ``0``.
    """
    return _verdict(
        status,
        [f"invalid input: {reason}" if status == STATUS_INVALID else reason],
        signals={"observed": False, "thresholds": asdict(DEFAULT_THRESHOLDS)},
        window={
            "changes_count": None,
            "receipts_count": None,
            "first_ts": None,
            "last_ts": None,
            "first_cursor": None,
            "last_cursor": None,
        },
        denominators={
            "change_events": None,
            "receipts": None,
            "mount_changing_deltas": None,
            "pin_rated_deltas": None,
            "write_attempts": None,
            "supersession_denominator": None,
        },
    )


# ---------------------------------------------------------------------------
# value readers (tolerant in, never inventing)
# ---------------------------------------------------------------------------


def _value_text(value: Any) -> str:
    """Scalar -> trimmed text; containers/None -> '' (never stringified)."""
    if value is None or isinstance(value, (Mapping, list, tuple, set, frozenset)):
        return ""
    if isinstance(value, (bytes, bytearray)):
        return ""
    return str(value).strip()


def _is_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _record_row(record: Mapping[str, Any]) -> Any:
    """The row image of a change event: ``row``, else additive ``record``."""
    if "row" in record:
        return record.get("row")
    if "record" in record:
        return record.get("record")
    return None


def _nested(container: Any, key: str) -> Any:
    if isinstance(container, Mapping):
        return container.get(key)
    return None


def _row_pinned(row: Any) -> Optional[bool]:
    """``True``/``False`` from an explicit ``pinned`` flag, else ``None``.

    ``None`` means the evidence does not say — a bare URI string in a receipt
    is UNKNOWN pin status, not "unpinned". The flag is read from the row image
    or from its ``key`` material.
    """
    for container in (row, _nested(row, "key")):
        if isinstance(container, Mapping) and "pinned" in container:
            return bool(container.get("pinned"))
    return None


def _row_session_id(row: Any) -> str:
    for container in (row, _nested(row, "key")):
        if isinstance(container, Mapping):
            session_id = _value_text(container.get("session_id"))
            if session_id:
                return session_id
    return ""


def _is_mount_row(row: Any) -> bool:
    """Does this row image describe a mount row (protocol sec 1.1 mount table)?"""
    if not isinstance(row, Mapping):
        return False
    if "pinned" in row or "mount_key" in row:
        return True
    return "uri" in row and "slice" in row


def _write_scope(row: Any) -> str:
    """``unscoped`` | ``scoped`` | ``unclassified`` for one written row.

    Explicit markers win (a quarantined row is unscoped by construction). Then
    the scope columns the row actually carries decide: all blank -> unscoped,
    any value -> scoped, none present -> unclassified (the inputs do not say,
    so the row is counted as unknown rather than guessed either way).
    """
    if not isinstance(row, Mapping):
        return "unclassified"
    if row.get("quarantined") is True:
        return "unscoped"
    if row.get("scoped") is False:
        return "unscoped"
    if _value_text(row.get("status")) in UNSCOPED_STATUS_VALUES:
        return "unscoped"
    if _value_text(row.get("grade")) in UNSCOPED_GRADE_VALUES:
        return "unscoped"
    containers: Tuple[Any, ...] = (row, _nested(row, "key"))
    for container in containers:
        if not isinstance(container, Mapping):
            continue
        present = [key for key in SCOPE_KEYS if key in container]
        if not present:
            continue
        values = [_value_text(container.get(key)) for key in present]
        return "scoped" if any(values) else "unscoped"
    return "unclassified"


# ---------------------------------------------------------------------------
# tally (one local accumulator per analyze() call — no module state)
# ---------------------------------------------------------------------------


@dataclass
class _Tally:
    change_events: int = 0
    malformed_change_events: int = 0
    unknown_events: int = 0
    receipts: int = 0
    malformed_receipts: int = 0
    mount_deltas: int = 0
    mount_change_events: int = 0
    pin_rated_deltas: int = 0
    pin_bearing_deltas: int = 0
    pin_release_deltas: int = 0
    pin_unknown_deltas: int = 0
    write_attempts: int = 0
    unscoped_writes: int = 0
    scoped_writes: int = 0
    unclassified_writes: int = 0
    supersession_count: int = 0
    receipt_gaps: int = 0
    trigger_counts: Dict[str, int] = field(default_factory=dict)
    unknown_trigger_counts: Dict[str, int] = field(default_factory=dict)
    tables: Dict[str, int] = field(default_factory=dict)
    ops: Dict[str, int] = field(default_factory=dict)
    mount_session_ids: Dict[str, int] = field(default_factory=dict)
    receipt_session_ids: Dict[str, int] = field(default_factory=dict)
    receipts_without_session: int = 0
    first_ts: str = ""
    last_ts: str = ""
    first_cursor: str = ""
    last_cursor: str = ""
    first_turn: Optional[int] = None
    last_turn: Optional[int] = None


def _bump(counts: Dict[str, int], key: str) -> None:
    counts[key] = counts.get(key, 0) + 1


def _observe_trigger(tally: _Tally, raw: Any) -> bool:
    """Count one trigger name. Returns True when it counted as supersession.

    Unknown names land in ``unknown_trigger_counts`` and are NEVER
    reclassified — matching is exact-case against the protocol catalog.
    """
    name = _value_text(raw)
    if not name:
        return False
    _bump(tally.trigger_counts, name)
    if name not in KNOWN_TRIGGERS:
        _bump(tally.unknown_trigger_counts, name)
        return False
    if name in SUPERSESSION_TRIGGERS:
        tally.supersession_count += 1
        return True
    return False


def _observe_mount_delta(
    tally: _Tally, pinned: Optional[bool], *, release: bool
) -> None:
    """Record one mount-changing delta (a mount row change or receipt entry)."""
    tally.mount_deltas += 1
    if pinned is None:
        tally.pin_unknown_deltas += 1
        return
    tally.pin_rated_deltas += 1
    if not pinned:
        return
    if release:
        tally.pin_release_deltas += 1
    else:
        tally.pin_bearing_deltas += 1


def _observe_change(
    tally: _Tally, event: Mapping[str, Any], mount_tables: frozenset
) -> None:
    tally.change_events += 1
    table = _value_text(event.get("table"))
    op = _value_text(event.get("op"))
    row = _record_row(event)
    if table:
        _bump(tally.tables, table)
    if op:
        _bump(tally.ops, op)

    cursor = _value_text(event.get("cursor"))
    if cursor:
        if not tally.first_cursor:
            tally.first_cursor = cursor
        tally.last_cursor = cursor
    ts = ""
    for key in TS_KEYS:
        ts = _value_text(event.get(key))
        if ts:
            break
    if ts:
        if not tally.first_ts:
            tally.first_ts = ts
        tally.last_ts = ts

    trigger = _nested(row, "trigger")
    if not _value_text(trigger):
        trigger = event.get("trigger")
    superseded = _observe_trigger(tally, trigger)
    if not superseded and isinstance(row, Mapping):
        if row.get("supersedes") or row.get("superseded_by"):
            tally.supersession_count += 1

    if (table in mount_tables or _is_mount_row(row)) and op in (
        "insert",
        "update",
        "delete",
    ):
        tally.mount_change_events += 1
        pinned = _row_pinned(row)
        _observe_mount_delta(tally, pinned, release=(op == "delete"))
        session_id = _row_session_id(row)
        if session_id:
            _bump(tally.mount_session_ids, session_id)

    if op in WRITE_OPS:
        tally.write_attempts += 1
        scope = _write_scope(row)
        if scope == "unscoped":
            tally.unscoped_writes += 1
        elif scope == "scoped":
            tally.scoped_writes += 1
        else:
            tally.unclassified_writes += 1


def _entries(value: Any) -> Optional[List[Any]]:
    """Receipt ``mounted``/``evicted`` -> list; ``None`` when malformed."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return None


def _receipt_body(receipt: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return the receipt payload, unwrapping the DuckBrain ledger envelope.

    The live global ledger (``namespaces/.fabric-receipts/fabric-receipts.jsonl``,
    MFH-007) stores each receipt as
    ``{stored_at, receipt_key, observation_hash, idempotency_key, receipt{...}}``.
    Reading only the top level made a ledger of N real receipts report zero
    session-linked receipts — a never-firing alarm that looks like health
    (MFP-038). The envelope is additive: an unwrapped receipt is used as-is.
    """
    inner = receipt.get("receipt")
    if isinstance(inner, Mapping):
        merged: Dict[str, Any] = dict(inner)
        # Attribution metadata that only the envelope carries stays visible.
        for key in ("receipt_key", "observation_hash", "stored_at"):
            if key in receipt and key not in merged:
                merged[key] = receipt[key]
        return merged
    return receipt


def _observe_receipt(tally: _Tally, receipt: Mapping[str, Any]) -> None:
    tally.receipts += 1
    receipt = _receipt_body(receipt)
    session_id = _value_text(receipt.get("session_id"))
    if session_id:
        _bump(tally.receipt_session_ids, session_id)
    else:
        tally.receipts_without_session += 1

    turn = receipt.get("turn")
    if _is_int(turn):
        tally.first_turn = (
            turn if tally.first_turn is None else min(tally.first_turn, turn)
        )
        tally.last_turn = (
            turn if tally.last_turn is None else max(tally.last_turn, turn)
        )

    _observe_trigger(tally, receipt.get("trigger"))

    for key, release in (("mounted", False), ("evicted", True)):
        entries = _entries(receipt.get(key))
        if entries is None:
            tally.malformed_receipts += 1
            continue
        for entry in entries:
            _observe_mount_delta(tally, _row_pinned(entry), release=release)

    # explicit gap markers: a count when the value is an int, else one gap
    for key in ("receipt_gap", "gap"):
        if key not in receipt:
            continue
        marker = receipt.get(key)
        if _is_int(marker):
            tally.receipt_gaps += max(0, int(marker))
        elif marker:
            tally.receipt_gaps += 1
        break
    expected = receipt.get("expected_turn")
    if _is_int(expected) and _is_int(turn) and expected != turn:
        tally.receipt_gaps += 1

    # A receipt that explicitly reports an unscoped/quarantined turn is
    # evidence of one unscoped write attempt (and joins the denominator).
    if (
        receipt.get("quarantined") is True
        or receipt.get("scoped") is False
        or _value_text(receipt.get("status")) in UNSCOPED_STATUS_VALUES
    ):
        tally.write_attempts += 1
        tally.unscoped_writes += 1


# ---------------------------------------------------------------------------
# input materialization
# ---------------------------------------------------------------------------


def _materialize(value: Any, label: str) -> Tuple[Optional[List[Any]], str, str]:
    """``(records, absent_error, invalid_error)`` for one already-fetched input.

    ``records`` is None when the input was not supplied at all (an evidence gap)
    or when it is the wrong shape (a caller bug). The two cases are reported
    differently: a gap is ``insufficient evidence``, a wrong shape is ``invalid
    input``.
    """
    if value is None:
        return None, f"{label} not supplied", ""
    if isinstance(value, (str, bytes, bytearray, Mapping)):
        return (
            None,
            "",
            (f"{label} must be a list of records, got {type(value).__name__}"),
        )
    try:
        return list(value), "", ""
    except TypeError:
        return (
            None,
            "",
            (f"{label} must be an iterable of records, got {type(value).__name__}"),
        )


def _is_change_event(record: Mapping[str, Any]) -> Tuple[bool, bool]:
    """``(is_change_event, well_formed)`` for one already-fetched record.

    A record that names ``duckbrain.change.v1`` is a change event; a record
    that names any OTHER event type is an unknown event (ready/overflow/revoked
    frames are control events, not changes). An untagged record that carries the
    change-event minimum fields is accepted as a change event.
    """
    kind = _value_text(record.get("type")) or _value_text(record.get("event"))
    table = _value_text(record.get("table"))
    op = _value_text(record.get("op"))
    has_row = "row" in record or "record" in record
    if kind and kind != CHANGE_EVENT_TYPE:
        return False, False
    if kind == CHANGE_EVENT_TYPE:
        return True, bool(table and op and has_row)
    if table and op:
        return True, has_row
    return False, False


# ---------------------------------------------------------------------------
# evaluate
# ---------------------------------------------------------------------------


def _trend(net_growth: int, rated: int) -> str:
    if rated == 0:
        return "unknown"
    if net_growth > 0:
        return "growing"
    if net_growth < 0:
        return "shrinking"
    return "flat"


def _evaluate(
    tally: _Tally,
    signals: Mapping[str, Any],
    denominators: Mapping[str, Any],
    thresholds: Thresholds,
) -> Tuple[str, List[str]]:
    insufficient: List[str] = []
    alarms: List[str] = []

    if tally.change_events < thresholds.min_change_events:
        insufficient.append(
            f"no {CHANGE_EVENT_TYPE} change events in the window "
            f"({tally.change_events} < {thresholds.min_change_events}) — the "
            f"window cannot prove health"
        )
    if tally.receipts < thresholds.min_receipts:
        insufficient.append(
            f"no fabric receipts in the window ({tally.receipts} < "
            f"{thresholds.min_receipts}) — the window cannot prove health"
        )
    if tally.mount_deltas == 0:
        insufficient.append(
            "0 mount-changing deltas observed — pin accretion is unknown, not zero"
        )
    elif tally.pin_rated_deltas == 0:
        insufficient.append(
            f"0 of {tally.mount_deltas} mount deltas carry a pinned flag — pin "
            f"accretion is unknown, not zero"
        )
    if tally.write_attempts == 0:
        insufficient.append(
            "0 write attempts observed — the unscoped write rate is unknown, not zero"
        )
    if denominators["supersession_denominator"] == 0:
        insufficient.append(
            "0 receipts and 0 mount-row change events — the supersession rate "
            "has no denominator"
        )

    pin_rate = signals["pin_accretion_rate"]
    if (
        pin_rate is not None
        and signals["pin_net_growth"] >= thresholds.pin_net_growth
        and pin_rate >= thresholds.pin_accretion_rate
    ):
        alarms.append(
            f"sustained pin accretion: net +{signals['pin_net_growth']} pinned "
            f"mount(s) across {tally.pin_rated_deltas} rated mount deltas "
            f"(rate {pin_rate:.2f} >= {thresholds.pin_accretion_rate:.2f}, "
            f"growth >= {thresholds.pin_net_growth})"
        )

    unscoped_rate = signals["unscoped_write_rate"]
    if (
        signals["unscoped_write_count"] >= thresholds.unscoped_write_count
        and unscoped_rate is not None
        and unscoped_rate >= thresholds.unscoped_write_rate
    ):
        alarms.append(
            f"unscoped writes: {signals['unscoped_write_count']} of "
            f"{tally.write_attempts} write attempt(s) carry no scoped identity "
            f"(rate {unscoped_rate:.2f} >= "
            f"{thresholds.unscoped_write_rate:.2f})"
        )

    supersession_rate = signals["supersession_rate"]
    if (
        signals["supersession_count"] >= thresholds.supersession_count
        and supersession_rate is not None
        and supersession_rate >= thresholds.supersession_rate
    ):
        alarms.append(
            f"restatement/supersession churn: "
            f"{signals['supersession_count']} of "
            f"{denominators['supersession_denominator']} supersession "
            f"opportunities (rate {supersession_rate:.2f} >= "
            f"{thresholds.supersession_rate:.2f})"
        )

    if tally.receipt_gaps >= thresholds.receipt_gap_count:
        alarms.append(
            f"receipt ledger gaps: {tally.receipt_gaps} >= "
            f"{thresholds.receipt_gap_count}"
        )

    if insufficient:
        status = STATUS_INSUFFICIENT
    elif alarms:
        status = STATUS_ALARM
    else:
        status = STATUS_HEALTHY
    reasons = [f"insufficient evidence: {text}" for text in insufficient]
    reasons.extend(f"alarm: {text}" for text in alarms)
    return status, reasons


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------


def analyze(
    changes: Any = None,
    receipts: Any = None,
    *,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    mount_tables: Iterable[str] = MOUNT_TABLES,
) -> Verdict:
    """Analyze one already-fetched window of change events + receipts.

    Pure and deterministic: no I/O, no clock, no module state. Returns a
    :class:`Verdict` whose ``healthy`` is True only when both input classes are
    present, both alarm denominators are populated, and no threshold fired.

    ``changes``/``receipts`` are the wire-shaped lists described in the module
    docstring (``None`` = not supplied). ``mount_tables`` is the set of table
    names whose rows are mount rows (additive: a row that looks like a mount
    row counts even on another table).
    """
    if not isinstance(thresholds, Thresholds):
        raise TypeError(
            f"thresholds must be a Thresholds instance, got {type(thresholds).__name__}"
        )
    tables = frozenset(str(name) for name in mount_tables)

    invalid: List[str] = []
    insufficient: List[str] = []

    change_records, change_absent, change_invalid = _materialize(changes, "changes")
    if change_absent:
        insufficient.append(change_absent)
    if change_invalid:
        invalid.append(change_invalid)
    receipt_records, receipt_absent, receipt_invalid = _materialize(
        receipts, "receipts"
    )
    if receipt_absent:
        insufficient.append(receipt_absent)
    if receipt_invalid:
        invalid.append(receipt_invalid)

    if invalid:
        return _verdict(STATUS_INVALID, [f"invalid input: {text}" for text in invalid])

    tally = _Tally()
    for record in change_records or []:
        if not isinstance(record, Mapping):
            tally.unknown_events += 1
            continue
        is_change, well_formed = _is_change_event(record)
        if not is_change:
            tally.unknown_events += 1
            continue
        if not well_formed:
            tally.change_events += 1
            tally.malformed_change_events += 1
            continue
        _observe_change(tally, record, tables)

    for receipt in receipt_records or []:
        if not isinstance(receipt, Mapping):
            tally.malformed_receipts += 1
            tally.receipts += 1
            continue
        _observe_receipt(tally, receipt)

    if tally.receipts and not tally.receipt_session_ids:
        # MFP-038 AC2: N receipts with ZERO session identities is not health —
        # every session-linked alarm would be pinned at 0 while the denominator
        # says otherwise. Refuse the shape instead of reporting a healthy zero.
        return _verdict(
            STATUS_INVALID,
            [
                "invalid input: {} receipt(s) supplied but none carry a session "
                "identity (expected session_id at the top level or inside a "
                "receipt{{}} envelope); session-linked alarms cannot be "
                "evaluated".format(tally.receipts)
            ],
        )

    unreceipted = [
        session_id
        for session_id in tally.mount_session_ids
        if session_id not in tally.receipt_session_ids
    ]
    if tally.receipts:
        # A mutation receipted by nobody in the window is a gap in the ledger
        # the mutation promised. Only meaningful when receipts exist at all.
        tally.receipt_gaps += len(unreceipted)

    supersession_denominator = tally.receipts + tally.mount_change_events
    pin_rate = (
        round(tally.pin_bearing_deltas / tally.pin_rated_deltas, 4)
        if tally.pin_rated_deltas
        else None
    )
    unscoped_rate = (
        round(tally.unscoped_writes / tally.write_attempts, 4)
        if tally.write_attempts
        else None
    )
    supersession_rate = (
        # Half the denominator is the receipt ledger: with no receipts supplied
        # the rate is unknown, not "0 of the mount events".
        round(tally.supersession_count / supersession_denominator, 4)
        if supersession_denominator and receipt_records is not None
        else None
    )

    signals: Dict[str, Any] = {
        "pin_bearing_deltas": tally.pin_bearing_deltas,
        "pin_release_deltas": tally.pin_release_deltas,
        "pin_net_growth": tally.pin_bearing_deltas - tally.pin_release_deltas,
        "pin_accretion_rate": pin_rate,
        "pin_growth_trend": _trend(
            tally.pin_bearing_deltas - tally.pin_release_deltas,
            tally.pin_rated_deltas,
        ),
        "pin_unknown_deltas": tally.pin_unknown_deltas,
        "unscoped_write_count": tally.unscoped_writes,
        "unscoped_write_rate": unscoped_rate,
        "scoped_write_count": tally.scoped_writes,
        "unclassified_write_count": tally.unclassified_writes,
        "supersession_count": tally.supersession_count,
        "supersession_rate": supersession_rate,
        "receipt_gap_count": tally.receipt_gaps,
        "unreceipted_session_count": len(unreceipted) if tally.receipts else None,
        "unknown_trigger_counts": dict(tally.unknown_trigger_counts),
        "unknown_event_count": tally.unknown_events,
        "malformed_change_events": tally.malformed_change_events,
        "malformed_receipts": tally.malformed_receipts,
        "thresholds": asdict(thresholds),
    }
    denominators: Dict[str, Any] = {
        "change_events": tally.change_events,
        "receipts": tally.receipts,
        "mount_changing_deltas": tally.mount_deltas,
        "pin_rated_deltas": tally.pin_rated_deltas,
        "write_attempts": tally.write_attempts,
        "supersession_denominator": supersession_denominator,
    }
    window: Dict[str, Any] = {
        "changes_count": tally.change_events,
        "receipts_count": tally.receipts,
        "first_ts": tally.first_ts or None,
        "last_ts": tally.last_ts or None,
        "first_cursor": tally.first_cursor or None,
        "last_cursor": tally.last_cursor or None,
        "first_turn": tally.first_turn,
        "last_turn": tally.last_turn,
        "sessions_with_mount_changes": len(tally.mount_session_ids),
        "sessions_with_receipts": len(tally.receipt_session_ids),
        "tables": dict(tally.tables),
        "ops": dict(tally.ops),
        "triggers": dict(tally.trigger_counts),
        "mount_tables": sorted(tables),
    }

    status, reasons = _evaluate(tally, signals, denominators, thresholds)
    reasons = [f"insufficient evidence: {text}" for text in insufficient] + reasons
    if insufficient and status in (STATUS_HEALTHY, STATUS_ALARM):
        # An alarm on partial evidence is still reported, but a verdict may
        # never be healthy while a required input class is absent.
        status = STATUS_INSUFFICIENT
    return _verdict(status, reasons, signals, window, denominators)


def _rate_text(value: Any) -> str:
    if value is None:
        return "unknown"
    return f"{float(value):.2f}"


def _count_text(value: Any) -> str:
    return "unknown" if value is None else str(value)


def human_summary(verdict: Verdict) -> str:
    """Concise multi-line summary for a human reader (the CLI's stderr side)."""
    status = verdict.status
    headline = "HEALTHY" if verdict.healthy else f"NOT HEALTHY ({status})"
    window = verdict.window
    denominators = verdict.denominators
    signals = verdict.signals
    lines = [
        f"memory-fabric watchdog: {headline}",
        "  window: {} change event(s), {} receipt(s), {} .. {}".format(
            _count_text(window.get("changes_count")),
            _count_text(window.get("receipts_count")),
            window.get("first_ts") or "unknown",
            window.get("last_ts") or "unknown",
        ),
        "  pin accretion: {} bearing / {} release over {} rated mount "
        "delta(s) (rate {}, trend {})".format(
            signals.get("pin_bearing_deltas", "unknown"),
            signals.get("pin_release_deltas", "unknown"),
            denominators.get("pin_rated_deltas", "unknown"),
            _rate_text(signals.get("pin_accretion_rate")),
            signals.get("pin_growth_trend", "unknown"),
        ),
        "  unscoped writes: {} of {} write attempt(s) (rate {})".format(
            signals.get("unscoped_write_count", "unknown"),
            denominators.get("write_attempts", "unknown"),
            _rate_text(signals.get("unscoped_write_rate")),
        ),
        "  supersession: {} of {} opportunity(ies) (rate {})".format(
            signals.get("supersession_count", "unknown"),
            denominators.get("supersession_denominator", "unknown"),
            _rate_text(signals.get("supersession_rate")),
        ),
        "  receipt gaps: {} (unknown pin deltas: {})".format(
            signals.get("receipt_gap_count", "unknown"),
            signals.get("pin_unknown_deltas", "unknown"),
        ),
    ]
    unknown_triggers = signals.get("unknown_trigger_counts") or {}
    if unknown_triggers:
        rendered = ", ".join(
            f"{name}={count}" for name, count in sorted(unknown_triggers.items())
        )
        lines.append(f"  unknown triggers (not reclassified): {rendered}")
    if verdict.reasons:
        lines.append("  reasons:")
        lines.extend(f"    - {reason}" for reason in verdict.reasons)
    return "\n".join(lines)
