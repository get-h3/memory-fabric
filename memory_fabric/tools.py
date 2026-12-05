"""``fabric_*`` tool surface for the Memory Fabric plugin.

Contract (protocol doc sec 3 item 3): every exposed tool name starts with
``fabric_`` and ``handle_tool_call(**kwargs)`` accepts arbitrary kwargs.

Module-level state is IMMUTABLE (a tuple of static schema dicts). The
provider returns fresh copies from ``get_tool_schemas()`` so a caller can
never mutate the module surface (zero module-level profile state).
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple
from types import MappingProxyType

# Static tool schemas. Tool names are part of the plugin contract; the
# dispatcher lives on the provider instance (controller.py).
TOOL_SCHEMAS = (
    MappingProxyType(
        {
            "name": "fabric_status",
            "description": (
                "Report Memory Fabric state for this session: profile, identity "
                "grade, mount table, degraded flags."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType({}),
                    "additionalProperties": True,
                }
            ),
        }
    ),
    MappingProxyType(
        {
            "name": "fabric_mount",
            "description": (
                "Mount a memory slice (uri from a configured layer) into the active "
                "mount table. Refused for unscoped sessions (fail-closed)."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType(
                        {
                            "uri": {"type": "string"},
                            "layer_id": {"type": "string"},
                        }
                    ),
                    "required": ("uri",),
                    "additionalProperties": True,
                }
            ),
        }
    ),
    MappingProxyType(
        {
            "name": "fabric_unmount",
            "description": (
                "Unmount a mounted slice by uri. Refused for unscoped sessions "
                "(fail-closed)."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType({"uri": {"type": "string"}}),
                    "required": ("uri",),
                    "additionalProperties": True,
                }
            ),
        }
    ),
    MappingProxyType(
        {
            "name": "fabric_reslice",
            "description": (
                "Reslice a mounted uri: replace its slice with a new one in a "
                "single wire transaction (new row + unmount of the old). "
                "Authorised agents only — a scoped session reslicing a uri it "
                "already has mounted; unscoped sessions and undeclared or "
                "unmounted uris are refused with zero wire I/O (fail-closed)."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType(
                        {
                            "uri": {"type": "string"},
                            "new_slice": {"type": "string"},
                            "trigger": {"type": "string"},
                        }
                    ),
                    "required": ("uri", "new_slice"),
                    "additionalProperties": True,
                }
            ),
        }
    ),
    MappingProxyType(
        {
            "name": "fabric_write",
            "description": (
                "DEPRECATED alias of fabric_remember: a durable create through "
                "DuckBrain's scoped record route (no validate-only path remains). "
                "Unscoped sessions are quarantined (fail-closed)."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType(
                        {
                            "key": {"type": "string"},
                            "content": {"type": "string"},
                            "kind": {"type": "string"},
                            "project": {"type": "string"},
                        }
                    ),
                    "required": ("content",),
                    "additionalProperties": True,
                }
            ),
        }
    ),
    # Durable agent CRUD (MFP-043). DuckBrain owns the record; these verbs only
    # speak its scoped-record route. The contract fields are: key, namespace
    # (sent as project), kind, domain, content, sources, actor, session,
    # revision, expected_revision, effective_at, supersedes, tombstone and
    # retention_class. The store assigns revision/supersedes/tombstone.
    MappingProxyType(
        {
            "name": "fabric_remember",
            "description": (
                "Persist a durable memory record (DuckBrain owns storage) and "
                "return record_id, namespace, revision, receipt_id and "
                "persisted=true. A key names the record identity: the same key "
                "+ content replays the same record; the same key + changed "
                "content without expected_revision is refused (use "
                "fabric_update). Unscoped sessions are quarantined."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType(
                        {
                            "key": {"type": "string"},
                            "content": {"type": "string"},
                            "kind": {"type": "string"},
                            "domain": {"type": "string"},
                            "project": {"type": "string"},
                            "scope": {"type": "string"},
                            "sources": {
                                "type": "array",
                                "items": {"type": "object"},
                            },
                            "effective_at": {"type": "string"},
                            "retention_class": {"type": "string"},
                        }
                    ),
                    "required": ("content",),
                    "additionalProperties": True,
                }
            ),
        }
    ),
    MappingProxyType(
        {
            "name": "fabric_update",
            "description": (
                "Revise a durable record with optimistic concurrency: "
                "expected_revision must match the stored revision, otherwise the "
                "update is refused with a machine-readable conflict and nothing "
                "is mutated."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType(
                        {
                            "record_id": {"type": "string"},
                            "content": {"type": "string"},
                            "expected_revision": {"type": "integer", "minimum": 1},
                            "project": {"type": "string"},
                            "reason": {"type": "string"},
                        }
                    ),
                    "required": ("record_id", "content", "expected_revision"),
                    "additionalProperties": True,
                }
            ),
        }
    ),
    MappingProxyType(
        {
            "name": "fabric_forget",
            "description": (
                "Forget a durable record at expected_revision: the store appends "
                "a delete receipt and tombstones the row (soft delete; hard delete "
                "is policy-gated server-side). Recall afterwards reports deleted, "
                "which is distinguishable from never-existed."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType(
                        {
                            "record_id": {"type": "string"},
                            "expected_revision": {"type": "integer", "minimum": 1},
                            "project": {"type": "string"},
                            "reason": {"type": "string"},
                        }
                    ),
                    "required": ("record_id", "expected_revision"),
                    "additionalProperties": True,
                }
            ),
        }
    ),
    MappingProxyType(
        {
            "name": "fabric_recall",
            "description": (
                "Recall one durable record by id. Returns the stored record with "
                "its provenance and revision; an absent id and a tombstoned id are "
                "reported separately (absent vs deleted)."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType(
                        {
                            "record_id": {"type": "string"},
                            "project": {"type": "string"},
                        }
                    ),
                    "required": ("record_id",),
                    "additionalProperties": True,
                }
            ),
        }
    ),
    # MFP-046: read-only budget inspection (AC7). Reports the retention
    # policy's remaining per-record / per-kind / per-project budget; usage is
    # caller-supplied because the plugin stores nothing (two-system law).
    MappingProxyType(
        {
            "name": "fabric_budget",
            "description": (
                "Read-only record-scale budget report (MFP-046): remaining "
                "per-record, per-kind and per-project budget under the "
                "retention policy, plus the retention classes and their TTL "
                "defaults. Usage figures are caller-supplied — the plugin "
                "stores nothing (DuckBrain owns storage). No wire I/O, no "
                "writes, no mounts."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType(
                        {
                            "project": {"type": "string"},
                            "usage": {"type": "object"},
                        }
                    ),
                    "additionalProperties": True,
                }
            ),
        }
    ),
)


def tool_names() -> Tuple[str, ...]:
    """Every tool name this plugin exposes (all ``fabric_`` prefixed)."""
    return tuple(str(schema["name"]) for schema in TOOL_SCHEMAS)


def copy_schemas() -> List[Dict[str, Any]]:
    """Fresh, plain-dict copies of the static schemas (callers may mutate)."""
    return [_thaw(schema) for schema in TOOL_SCHEMAS]


def _thaw(value: Any) -> Any:
    if isinstance(value, (MappingProxyType, dict)):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw(v) for v in value]
    return value
