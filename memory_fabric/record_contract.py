"""Scoped durable record contract (MFP-043) — pure helpers, no I/O.

Storage of record is DuckBrain (two-system law): this module never persists
anything. It mirrors the wire contract of DuckBrain's
``/api/fabric/v1/scoped-records`` family (DF-2026-41,
``src/http/routes/fabric-scoped-records.ts`` and
``src/fabric/record-validation.ts``) so the plugin can refuse a bad write
BEFORE any wire I/O and can derive the identity/idempotency keys that make a
retry replay instead of duplicating.

Contract fields (protocol doc sec "Scoped durable record contract"):
``key``, ``namespace``, ``kind``, ``domain``, ``content``, ``sources``,
``actor``, ``session``, ``revision``, ``expected_revision``, ``effective_at``,
``supersedes``, ``tombstone``, ``retention_class``.

The helpers here are deliberately deterministic: identity is derived from the
namespace + caller key (or, for a keyless write, the namespace + content) and
the idempotency key is derived from the operation inputs, so an identical
retry replays the stored first result and a changed write is refused by the
server's revision guard rather than silently creating a second version.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any, Dict, List, Tuple

# The scoped-record family lives beside the other mutating /api/fabric/v1
# verbs; storage ownership is DuckBrain's, never a plugin-local database.
SCOPED_RECORDS_ROUTE = "/api/fabric/v1/scoped-records"

# Closed `kind` enum mirrored from DuckBrain's record validation. A kind
# outside the enum is refused locally (KIND_NOT_IN_ENUM) so a caller cannot
# spend a wire round trip on a payload the store will reject.
#
# Mirror source: DuckBrain src/fabric/record-validation.ts FABRIC_KINDS, as
# served by the live daemon (DF-2026-37/38/40/42, measured 2026-12-06):
# person, event, concept, message, config, raw_note, lesson, completed, prd.
# The lifecycle kinds (lesson/completed/prd) exist so a project preload can
# label a finished board row or a source-document index truthfully instead of
# forcing it into ``raw_note``. Keep this tuple in the server's order: the
# preload taxonomy and docs/profiles.md cite it positionally.
RECORD_KINDS: Tuple[str, ...] = (
    "person",
    "event",
    "concept",
    "message",
    "config",
    "raw_note",
    "lesson",
    "completed",
    "prd",
)
DEFAULT_RECORD_KIND = "raw_note"
LIFECYCLE_RECORD_KINDS: Tuple[str, ...] = ("lesson", "completed", "prd")

# Bounded per-record cap, measured on canonical JSON (SIZE_OVER_CAP). Mirrors
# DuckBrain's RECORD_MAX_CANONICAL_BYTES; the server re-checks the stored
# record, so this local check is the no-wire-I/O arm of the same rule.
RECORD_MAX_CANONICAL_BYTES = 64 * 1024

# Retention classes are METADATA (protocol doc sec 4); the store does not
# enforce them yet, so the plugin names the vocabulary but never invents a
# policy refusal for an unknown value.
RETENTION_CLASSES: Tuple[str, ...] = ("ephemeral", "working", "durable")

# DuckBrain's record-id shape (scoped-record-store.ts).
RECORD_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

# Envelope fields the store strips before measuring the record bytes.
_ENVELOPE_FIELDS = ("kind", "project", "sources", "actor")


def canonical_json(value: Any) -> str:
    """Canonical JSON: sorted keys, no insignificant whitespace.

    Mirrors DuckBrain's ``canonicalStringify`` (``record-validation.ts``):
    objects sort keys, arrays keep order, ``null`` renders as ``null`` and
    non-Boolean scalars use the stdlib JSON rendering. Both sides therefore
    measure the same bytes for the same record.
    """
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (int, float)):
        return json.dumps(value)
    if isinstance(value, Mapping):
        entries = sorted(
            (str(key), canonical_json(item)) for key, item in value.items()
        )
        return "{" + ",".join(f"{json.dumps(k)}:{v}" for k, v in entries) + "}"
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(canonical_json(item) for item in value) + "]"
    # Anything else is not a JSON value; refuse to invent one.
    raise TypeError(f"not JSON-serializable: {type(value).__name__}")


def canonical_byte_length(value: Any) -> int:
    return len(canonical_json(value).encode("utf-8", "replace"))


def over_cap(payload: Mapping[str, Any], cap: int = RECORD_MAX_CANONICAL_BYTES) -> bool:
    """True when the canonical request bytes exceed the record cap."""
    return canonical_byte_length(payload) > cap


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def derive_record_id(namespace: str, key: str, content: str) -> str:
    """Deterministic record id for a remember call.

    A caller-supplied ``key`` names the record's identity, so the same key in
    the same namespace always lands on the same id (a changed body is then
    refused by the store's RECORD_EXISTS guard instead of silently creating a
    second record). Without a key the CONTENT is the identity, so an identical
    retry replays and a different body is a different record. The id always
    satisfies DuckBrain's ``^[A-Za-z0-9_-]{1,128}$`` shape.
    """
    if key:
        basis = f"key|{namespace}|{key}"
    else:
        basis = f"content|{namespace}|{content}"
    return f"rec_{_sha256(basis)[:24]}"


def remember_idempotency_key(namespace: str, record_id: str, content: str) -> str:
    """Idempotency key for one create: identical inputs replay, changed ones do not."""
    return f"remember:{_sha256(f'{namespace}|{record_id}|{content}')}"


def update_idempotency_key(
    namespace: str, record_id: str, expected_revision: int, content: str
) -> str:
    return f"update:{_sha256(f'{namespace}|{record_id}|{expected_revision}|{content}')}"


def forget_idempotency_key(
    namespace: str, record_id: str, expected_revision: int
) -> str:
    return f"forget:{_sha256(f'{namespace}|{record_id}|{expected_revision}')}"


def valid_expected_revision(value: Any) -> bool:
    """A positive integer, never a bool (mirrors the route's validExpectedRevision)."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def clean_sources(raw: Any) -> Tuple[List[Dict[str, str]], str]:
    """Validate ``sources`` locally; returns ``(sources, refusal)``.

    A source row is ``{"uri": ..., "snapshot_hash": ...}`` with non-blank
    strings, matching the store's SNAPSHOT_CITATION_MISSING rule for the
    non-Auger case. An invalid list is refused before any wire I/O; the
    Auger-specific version rule stays server-side (it needs URL parsing).
    """
    if raw is None:
        return [], ""
    if not isinstance(raw, (list, tuple)):
        return [], "sources must be a list of {uri, snapshot_hash} objects"
    cleaned: List[Dict[str, str]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            return [], f"sources[{index}] is not an object"
        uri = item.get("uri")
        snapshot_hash = item.get("snapshot_hash")
        if not isinstance(uri, str) or not uri.strip():
            return [], f"sources[{index}] missing uri"
        if not isinstance(snapshot_hash, str) or not snapshot_hash.strip():
            return [], f"sources[{index}] missing snapshot_hash"
        cleaned.append({"uri": uri.strip(), "snapshot_hash": snapshot_hash.strip()})
    return cleaned, ""
