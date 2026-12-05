"""Memory Fabric plugin (H3) — Hermes memory provider, LAYER LOGIC ONLY.

Two-system law (handbook HMF4 sec 7, table 7-1): this package owns the
controller, rules interpretation, triggers, load/unload tracking, file-backed
slices, and the presentation shim. Storage belongs to DuckBrain; nothing here
persists beyond what the wire provides (no local database, no forks of memory).

Packaging (MFP-018): ``pip install -e '.[dev]'`` on the pinned
``>=3.12,<3.13`` support line; runtime dependencies stay stdlib-only. Any new
dependency must rerun the clean-container battery, not just a host run.

Fail-closed law: any identity/tag ambiguity means unscoped behavior — refuse
and surface it; tags are NEVER inferred. An unscoped session gets NO mounts
and its writes are quarantined.

Design authority: ``~/duckbrain/docs/design/memory-fabric-protocol-mvp.md``
(sec 3 item 3 is the skeleton contract), ``PRD-memory-fabric-v0.4.md``, and
the HMF4 v0.4.3 handbook. The real wire client is MFP-003; this package ships
a typed fail-closed stub at ``client_stub.py``.
"""

from __future__ import annotations

from .client import FabricHttpClient, FabricRefused
from .client_stub import FabricWireClient, WireUnavailable
from .config import (
    DEFAULT_PROFILE,
    ConfigError,
    LayerConfig,
    ProfileConfig,
    load_profile,
    load_profile_registry,
    profile_path,
    resolve_profile_name,
    shipped_template_path,
)
from .controller import (
    GRADE_DECLARED,
    GRADE_UNKNOWN,
    GRADE_VERIFIED,
    MemoryFabricProvider,
    TagGrade,
    effective_session_id,
    grade_session_tags,
)
from .tools import TOOL_SCHEMAS, tool_names

__version__ = "0.1.0"

__all__ = (
    "ConfigError",
    "DEFAULT_PROFILE",
    "FabricHttpClient",
    "FabricRefused",
    "FabricWireClient",
    "GRADE_DECLARED",
    "GRADE_UNKNOWN",
    "GRADE_VERIFIED",
    "LayerConfig",
    "MemoryFabricProvider",
    "ProfileConfig",
    "TOOL_SCHEMAS",
    "TagGrade",
    "WireUnavailable",
    "effective_session_id",
    "grade_session_tags",
    "load_profile",
    "load_profile_registry",
    "profile_path",
    "resolve_profile_name",
    "shipped_template_path",
    "tool_names",
)
