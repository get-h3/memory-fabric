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
            "name": "fabric_write",
            "description": (
                "Route a durable memory write through the records:validate "
                "pre-flight. Unscoped sessions are quarantined (fail-closed)."
            ),
            "parameters": MappingProxyType(
                {
                    "type": "object",
                    "properties": MappingProxyType(
                        {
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
