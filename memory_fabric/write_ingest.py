"""Built-in memory-write bridge — pure payload shaping (MFP-015).

The Hermes memory manager's ``notify_memory_tool_write`` is the ONLY sanctioned
source of the committed ``metadata["previous_content"]`` (protocol doc sec 3
item 3: FILE-layer ingestion hashes ``previous_content`` from that notify, and
the deployed Hermes tests treat tool args and uncommitted metadata as
untrusted). This module is the pure half of that contract: it decides WHAT one
``records:validate`` pre-flight payload says, and nothing else.

Provenance law (this file encodes it, the controller enforces it):
``previous_content`` is read from the committed metadata mapping ONLY — a
non-string, an empty string, or a non-mapping metadata shape contributes NO
previous hash, and the snapshot falls back to hashing the incoming content.
There is deliberately no parameter, kwarg, or fallback that lets any other
channel (``old_text`` args, untrusted metadata) mint a previous hash.

No I/O, no state, no logging: the caller (controller) owns the single wire
call and every surface the outcome lands on.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional

DEFAULT_WRITE_KIND = "raw_note"


@dataclass(frozen=True)
class WritePlan:
    """One shaped ``validate_record`` payload (record + kind + sources)."""

    record: Dict[str, Any]
    kind: str
    sources: List[Dict[str, Any]]


def committed_previous_content(metadata: Any) -> Optional[str]:
    """The committed previous content — from the metadata mapping ONLY.

    ``None`` unless ``metadata`` is a mapping carrying a NON-EMPTY string
    ``previous_content``. Anything else (missing key, empty string, non-string
    value, non-mapping metadata) is "absent": the caller falls back to hashing
    the incoming content and NEVER invents a previous hash (fail-closed).
    """
    if not isinstance(metadata, Mapping):
        return None
    value = metadata.get("previous_content")
    if not isinstance(value, str) or not value:
        return None
    return value


def write_kind(metadata: Any) -> str:
    """Validate ``kind`` for the bridge: metadata's string kind, else default.

    A non-string (or blank) kind in the metadata is ignored — the payload only
    ever carries a plain string kind, defaulting to :data:`DEFAULT_WRITE_KIND`.
    """
    if isinstance(metadata, Mapping):
        raw = metadata.get("kind")
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    return DEFAULT_WRITE_KIND


def snapshot_hash(previous_content: Optional[str], content: str) -> str:
    """sha256 over the committed previous content when present, else content.

    This is the replace/remove provenance rule (protocol doc sec 3 item 3):
    ``previous_content`` wins when it exists, the incoming content is the
    fallback for a create/append-style write, and an absent previous hash is
    never fabricated from anything else.
    """
    basis = previous_content if previous_content else content
    return hashlib.sha256(basis.encode("utf-8", "replace")).hexdigest()


def build_write_plan(
    action: str,
    target: str,
    content: str,
    metadata: Any = None,
) -> Optional[WritePlan]:
    """Shape ONE ``validate_record`` payload from a built-in memory write.

    ``action``/``target`` name the write (target becomes the source ``uri``);
    the record carries ``content`` and nothing else; the snapshot hash follows
    :func:`snapshot_hash`. Returns ``None`` when there is nothing to ingest —
    a non-string or blank ``content`` is a deterministic no-op for the caller,
    never an error and never a wire call.
    """
    if not isinstance(content, str) or not content.strip():
        return None
    previous = committed_previous_content(metadata)
    return WritePlan(
        record={"content": content},
        kind=write_kind(metadata),
        sources=[
            {
                "uri": str(target or ""),
                "snapshot_hash": snapshot_hash(previous, content),
            }
        ],
    )
