"""Memory Fabric controller — layer logic only (two-system law).

Owns: tag grading (fail-closed), profile-config interpretation, T0 mounts in
``initialize()``, prefetch tail delivery with an immutable system base, mount
tracking, per-turn budget deltas, cold-K unmount, floors/pins, reslices, and
the ``fabric_*`` tool dispatch.

NEVER owns storage. DuckBrain owns records, receipts, tables, events, keys;
this module persists nothing beyond what the wire provides (handbook HMF4
sec 7, table 7-1). The wire client is MFP-003's surface; MFP-014 builds the
real ``/api/fabric/v1`` client from the profile's ``engines.duckbrain_wire``
at initialize (wire_factory), and the typed fail-closed stub
(client_stub.py) remains ONLY the deterministic degrade when the credential
env var named by the profile is unset/empty/invalid.

FAIL-CLOSED LAW (protocol doc sec 3 item 3, handbook sec 1.1.2 / sec 4):
a missing or ambiguous session tag grades UNSCOPED — no mounts happen, the
plugin reports inactive for that session, and writes are quarantined. Tags
are NEVER inferred from cwd, agent workspace, or directory basenames.

TAG PRECEDENCE (MFH-011): host-relayed ``session_tags`` outrank the pending
nonce, which outranks the ``MEMORY_FABRIC_TAGS`` environment variable, which
outranks the ``.memory-fabric.tags`` declaration file, which outranks the cwd
registry (see :mod:`memory_fabric.tag_arrival`). A present-but-malformed env
value is refused whole with a typed reason naming the malformed field; no
lower layer ever backfills over a refused declaration. Lane scope
(:func:`grade_lane_scope`) grades project anchor + identity grade only —
chat identity (``chat_id``/``thread_id``) remains the chat-session gate of
:func:`grade_session_tags`, because the api_server DM population carries
``thread_id`` NULL.

BUDGET LAW (protocol doc sec 1.1 ``POST /api/fabric/v1/mounts``): mount rows
and budget state live in DuckBrain. A plugin read-compute-PATCH of an
absolute ``token_cost_chars`` is an application-level lost update the store
cannot see, so EVERY mutating request from this module carries a signed
``delta_chars`` and never an absolute budget. ``mount_delta`` is the one pure
helper that produces those numbers.

Multiplexing contract: every per-profile / per-session value lives on the
provider INSTANCE. The module namespace carries immutable constants only.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import urllib.parse
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, Tuple, TYPE_CHECKING

from . import config as config_mod
from . import file_slices
from . import record_contract
from . import retention
from . import tag_arrival
from . import typed_decisions
from . import wire_factory
from . import write_ingest
from .client import (
    DuckBrainReadClient,
    DuckBrainReadError,
    FabricRefused,
    resolve_duckbrain_read_settings,
)
from .client_stub import FabricWireClient, WireUnavailable
from .tools import copy_schemas


class _MemoryProviderContract(Protocol):
    """Static stand-in for Hermes' MemoryProvider ABC at type-check time."""


try:  # the deployed shim subclasses Hermes' MemoryProvider ABC; the skeleton
    # duck-types the same surface when hermes core is not importable (this repo).
    from agent.memory_provider import MemoryProvider  # type: ignore
except Exception:  # pragma: no cover - hermes core absent in the plugin repo
    MemoryProvider = _MemoryProviderContract

# MemoryProvider is imported by a real optional module in the deployed runtime
# but is unknown in a checker environment without Hermes. At type-check time
# only, give every subclass the known protocol base; runtime uses the import
# above verbatim.
if TYPE_CHECKING:
    MemoryProvider = _MemoryProviderContract


log = logging.getLogger(__name__)

GRADE_DECLARED = "declared"
GRADE_VERIFIED = "verified"
GRADE_UNKNOWN = "unknown"

# Handbook fig 1-2 / trigger catalog: T0 (session initialize, born tagged) is
# the deterministic spawn mount; rules whose `on:` event is the spawn event
# fire there. Other rule events (task_resolve, path_or_mention_hit) are later
# triggers (T1/T5/T7) and are MFP-004+ scope, not this skeleton's.
T0_EVENT = "project_load"
T0_TRIGGER = "T0"

# Cold-K unmount (protocol doc sec 3 item 3, battery item d) and reslice
# (sec 1.1 mount table: "a reslice is a new row + unmount of the old").
TRIGGER_COLD_UNMOUNT = "T5"
TRIGGER_RESLICE = "reslice"
# MFP-013: ambiguity is an initialize-time T0 receipt (protocol sec 1.1's
# closed trigger enum). It is emitted ONLY for tags-supplied ambiguity, never
# a no-tags session; its idempotency key keeps it distinct from T0 mounts.
TRIGGER_AMBIGUITY = T0_TRIGGER
# Local refusal code (protocol doc sec 1.1 response example: rejected[] rows
# carry reason "BUDGET_FLOOR" + detail).
REASON_BUDGET_FLOOR = "BUDGET_FLOOR"
# MFP-019 local refusal code: a mount/write naming a namespace that is neither
# the session's own project nor an explicitly declared one (AC5). Deterministic
# and local — the undeclared namespace never reaches the wire.
REASON_UNDECLARED_NAMESPACE = "UNDECLARED_NAMESPACE"
# The one pin condition the protocol defines (sec 2, layer L3-task).
PIN_WHILE_TASK_RESOLVES = "while_task_resolves"
# Caller-driven mutation trigger (closed protocol enum; already used by the
# manual mount/unmount verbs). A caller-named declared cross-project write is
# the same class of action, so it rides the same trigger value.
TRIGGER_MANUAL = "manual"

# MFH-011 AC4: the unscoped ``fabric_mount`` refusal names its remediation —
# the ``.memory-fabric.tags`` declaration file path AND the
# ``MEMORY_FABRIC_TAGS`` env variable. Pinned verbatim by tests.
UNSCOPED_MOUNT_REFUSAL = (
    "session is unscoped — mounts refused (fail-closed); declare tags via the "
    ".memory-fabric.tags declaration file (nearest repo-root file, or "
    "<config-root>/session-tags.json) or the MEMORY_FABRIC_TAGS environment "
    "variable (project=<p>,mode=<m>,grade=<g>)"
)

_URI_PLACEHOLDER = re.compile(r"\{([^{}]+)\}")


# ---------------------------------------------------------------------------
# mount rows — identity and budget deltas (pure; no state)
# ---------------------------------------------------------------------------


_BINDING_IDENTITY_VERSION = "binding-v1"


def effective_session_id(session_id: str, values: Mapping[str, str]) -> str:
    """Thread-distinct binding identity for a SCOPED session (MFP-012).

    A caller session id alone is NOT unique across one chat: two threads may
    both hand in ``"chat-1"`` (battery item (c)). The effective identity is
    therefore the caller id PLUS the graded ``chat_id``/``thread_id``, hashed
    over their canonical JSON triple:

        sha256(json.dumps([session_id, chat_id, thread_id], separators=(",", ":")))

    ``json.dumps`` is the disambiguator (a list with fixed arity cannot be
    confused across delimiters), the hash keeps wire ids short, and the same
    triple is stable across sessions. An identity WITHOUT both graded
    chat/thread values is returned unchanged — identity is never minted from
    anything else (fail-closed law).
    """
    caller = str(session_id or "")
    chat_id = str(values.get("chat_id") or "")
    thread_id = str(values.get("thread_id") or "")
    if not chat_id or not thread_id:
        return caller
    payload = json.dumps(
        [caller, chat_id, thread_id],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(
        f"{_BINDING_IDENTITY_VERSION}:{payload}".encode("utf-8", "replace")
    ).hexdigest()
    return f"{caller}:{_BINDING_IDENTITY_VERSION}:{digest[:24]}"


def mount_key(session_id: str, uri: str, slice_name: str) -> str:
    """Stable synthetic row key: ``hash(session_id|uri|slice)``.

    ``session_id`` is the EFFECTIVE binding identity (see
    :func:`effective_session_id`): for a scoped session it already
    distinguishes chat_id + thread_id, so two threads of one chat mint
    disjoint rows. The substrate enforces SINGLE-column primary keys only
    (composite keys are declarable but inert), which is exactly why the mount
    table uses this synthetic key (protocol doc sec 1.1). Slices COEXIST per
    uri, so a row is addressed by this key — never by the bare uri.
    """
    raw = f"{session_id or ''}|{uri or ''}|{slice_name or ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def mount_delta(
    entry: "MountEntry",
    served_chars: int,
    prior_served_chars: Optional[int] = None,
) -> int:
    """Signed char delta for ONE mount touch — never an absolute budget.

    The store serializes writes but cannot see an application-level
    read-compute-PATCH of ``token_cost_chars``; the plugin therefore reports
    deltas only (protocol doc sec 1.1). Both operands are clamped into
    ``[0, entry.ceiling]`` because a mount can only ever serve its
    ceiling-clipped tail — the budget must describe served chars, not fetched
    bytes.

    ``prior_served_chars is None`` means "no prior served chars recorded for
    this mount": the result is the current POSITIVE delta only (a fresh mount
    or an un-reported one never sends a negative surprise). Otherwise the
    result is the signed difference — negative when the mount's served chars
    shrank or when it is being released (``mount_delta(entry, 0, prior)``).
    """
    served = _clamped_chars(entry, served_chars)
    if prior_served_chars is None:
        return served
    return served - _clamped_chars(entry, prior_served_chars)


def _clamped_chars(entry: "MountEntry", value: Any) -> int:
    """Chars clamped into ``[0, ceiling]`` (budget-honest, int, never None)."""
    try:
        chars = int(value)
    except (TypeError, ValueError):  # pragma: no cover - callers pass ints
        return 0
    if chars < 0:
        chars = 0
    ceiling = entry.ceiling
    if ceiling is not None and ceiling >= 0:
        chars = min(chars, int(ceiling))
    return chars


# ---------------------------------------------------------------------------
# tag grading — the fail-closed identity gate
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TagGrade:
    """Outcome of grading relayed session tags.

    ``scoped`` is the only thing that authorizes mounts. ``grade`` is one of
    declared | verified | unknown (closed enum); ``reason`` is the surfacing
    string for the unscoped verdict — never empty when ``scoped`` is False.

    ``ambiguous`` (MFP-013) marks the ONE unscoped class the typed-decisions
    seam receipts: tags WERE supplied but grading found a container with more
    than one distinct value. A no-tags / malformed / incomplete session is NOT
    ambiguous and must stay receipt-free (battery item (b): zero provider I/O).
    """

    scoped: bool
    grade: str
    reason: str
    values: Mapping[str, str]
    ambiguous: bool = False


def canonical_project_values(
    values: Mapping[str, str], aliases: Mapping[str, str]
) -> Mapping[str, str]:
    """Resolve the graded ``project`` tag through the EXPLICIT alias map.

    A scheduler lane id names a row (``9router-foreman``); its memory lives
    under the project family namespace (``9router``). Only a value present in
    the map is rewritten — an unmapped id keeps its own value, so an
    unregistered lane mounts nothing rather than some other project's memory.
    """
    if not values or not aliases:
        return values
    current = str(values.get("project") or "")
    target = aliases.get(current)
    if not target or target == current:
        return values
    out = dict(values)
    out["project"] = target
    return out


def grade_session_tags(tags: Any) -> TagGrade:
    """Grade relayed session tags. FAIL-CLOSED — anything short of a complete,
    unambiguous DECLARED/VERIFIED identity is UNSCOPED.

    Ambiguity means: a tag whose value is a container holding more than one
    distinct non-empty scalar. Missing grade, unknown grade, missing
    chat_id/thread_id, and malformed shapes all fail closed. A container with
    exactly one distinct value is not ambiguous (it is one value)."""
    if tags is None:
        return TagGrade(
            False,
            GRADE_UNKNOWN,
            "no session tags supplied (fail-closed: tags are never inferred)",
            {},
        )
    if not isinstance(tags, Mapping):
        return TagGrade(
            False,
            GRADE_UNKNOWN,
            "session tags malformed: not a mapping (fail-closed)",
            {},
        )

    values: Dict[str, str] = {}
    for key, raw in tags.items():
        name = key if isinstance(key, str) else str(key)
        if isinstance(raw, (list, tuple, set, frozenset)):
            # a container value is ambiguous only when it names >1 distinct value
            distinct = sorted(
                {str(v).strip() for v in raw if v is not None and str(v).strip()}
            )
            if len(distinct) > 1:
                return TagGrade(
                    False,
                    GRADE_UNKNOWN,
                    f"ambiguous tag {name!r}: {len(distinct)} distinct values "
                    f"(fail-closed: refusing to pick one)",
                    {},
                    True,  # ambiguous: the typed-decisions seam receipts this one
                )
            if not distinct:
                continue
            raw = distinct[0]
        if raw is None:
            continue
        if isinstance(raw, Mapping):
            return TagGrade(
                False,
                GRADE_UNKNOWN,
                f"malformed tag {name!r}: mapping value (fail-closed)",
                {},
            )
        text = str(raw).strip()
        if text:
            values[name] = text

    grade = values.get("grade", "")
    if grade not in (GRADE_DECLARED, GRADE_VERIFIED):
        # An invalid grade is untrusted input and may contain a credential.
        shown_grade = "'<invalid>'" if grade else "''"
        return TagGrade(
            False,
            GRADE_UNKNOWN,
            f"identity grade {shown_grade} is not declared/verified — "
            f"session unscoped (fail-closed)",
            values,
        )
    missing = [k for k in ("chat_id", "thread_id") if not values.get(k)]
    if missing:
        return TagGrade(
            False,
            grade,
            f"identity incomplete, missing {', '.join(missing)} — "
            f"session unscoped (fail-closed)",
            values,
        )
    return TagGrade(True, grade, "", values)


@dataclass(frozen=True)
class LaneScopeGrade:
    """Lane-scope grading of a tag set (MFH-011).

    A scheduler-lane wake is not a chat: the api_server DM population carries
    ``chat_id`` with ``thread_id`` NULL (measured 197280/197280 in the dogfood
    census), so chat identity cannot be the lane gate. Lane scope asks only
    for a project anchor and a declared/verified identity grade.
    ``chat_id``/``thread_id`` remain the CHAT-session gate
    (:func:`grade_session_tags`) and are never required here.

    ``reason`` is the typed surfacing string for the unscoped verdict —
    never empty when ``scoped`` is False.
    """

    scoped: bool
    grade: str
    project: str
    reason: str


def grade_lane_scope(values: Mapping[str, str]) -> LaneScopeGrade:
    """Grade a lane tag set: project anchor + declared/verified grade.

    Fail-closed: a missing project or a missing/unknown grade is unscoped
    with a typed reason naming the missing field. Nothing is inferred from
    ``mode``, chat identity, cwd or workspace — ``mode`` is descriptive and
    its absence never scopes or unscopes a lane.
    """
    vals: Mapping[str, str] = values or {}
    project = str(vals.get("project") or "").strip()
    grade = str(vals.get("grade") or "").strip()
    if not project:
        return LaneScopeGrade(
            False,
            GRADE_UNKNOWN,
            "",
            "no project anchor in lane tags (fail-closed: the project is "
            "never inferred from mode, chat identity, cwd or workspace)",
        )
    if grade not in (GRADE_DECLARED, GRADE_VERIFIED):
        return LaneScopeGrade(
            False,
            GRADE_UNKNOWN,
            project,
            f"identity grade {grade!r} is not declared/verified — "
            f"lane unscoped (fail-closed)",
        )
    return LaneScopeGrade(True, grade, project, "")


# ---------------------------------------------------------------------------
# declared multi-project scope (MFP-019)
# ---------------------------------------------------------------------------

# The ONLY declaration sources: two explicit session tag spellings. Both are
# graded tags (relayed by the host, never inferred); a single tag is enough and
# two agreeing spellings collapse to one declaration. Supporting both is what
# makes "two conflicting declaration sources" meaningful — a conflict is
# arbitrated by the typed-decisions seam (AC6), never resolved locally.
DECLARATION_TAGS: Tuple[str, ...] = ("projects", "declared_projects")

# A declaration VALUE is a list joined by a comma or a plus ("acme+beta",
# "beta,gamma") or a single-element container (grade_session_tags already
# collapses a one-value container to its scalar). Anything else — a
# multi-element container, an empty entry, a path/NUL character — is refused.
_DECLARATION_SEPARATORS = re.compile(r"[,+]")


@dataclass(frozen=True)
class NamespaceScope:
    """Graded namespace scope of one SCOPED session (MFP-019).

    ``write_ns`` is the session's own project — the DEFAULT write target and
    the one namespace every session may always name. ``read_namespaces`` is
    the full read scope: the own project first, then the declared extras in
    DECLARED order, deduped. ``declared`` holds the extras only.

    ``source`` names the tag spelling(s) that carried the declaration ('' =
    no declaration: today's single-project session). ``refused_reason`` is
    non-empty when the declaration could not be honoured — a conflicting pair
    of sources (``ambiguous``, arbitrated once by the typed-decisions seam) or
    a malformed value — in which case NOTHING is expanded and the session
    keeps its own project alone (fail-closed).
    """

    write_ns: str
    declared: Tuple[str, ...]
    read_namespaces: Tuple[str, ...]
    source: str
    ambiguous: bool = False
    refused_reason: str = ""
    conflict_values: Tuple[Tuple[str, str], ...] = ()

    def allows_read(self, namespace: str) -> bool:
        """Is this namespace inside the declared READ scope?"""
        return bool(namespace) and namespace in self.read_namespaces

    def receipt_view(self) -> Dict[str, Any]:
        """Additive receipt body field (AC4): namespaces + source."""
        view: Dict[str, Any] = {
            "namespaces": list(self.read_namespaces),
            "source": self.source,
            "write_namespace": self.write_ns,
        }
        if self.declared:
            view["declared"] = list(self.declared)
        if self.ambiguous:
            view["ambiguous"] = True
        if self.refused_reason:
            view["refused"] = self.refused_reason
        return view


def parse_declared_namespaces(raw: str) -> Optional[Tuple[str, ...]]:
    """Split one declaration value into namespaces; ``None`` = malformed.

    ``"beta"`` -> ``("beta",)``; ``"acme+beta"`` / ``"beta, gamma"`` ->
    the ordered, deduped tuple. An empty entry (``"a,,b"``), a path/NUL
    character, or a value that names nothing at all is refused rather than
    guessed — a declaration is never silently trimmed into something else.
    """
    names: List[str] = []
    for chunk in _DECLARATION_SEPARATORS.split(str(raw or "")):
        name = chunk.strip()
        if not name:
            return None
        # A namespace is a single path-free token; anything else is refused
        # rather than normalised into a namespace nobody declared.
        if "/" in name or "\x00" in name or "{" in name or "}" in name:
            return None
        if name not in names:
            names.append(name)
    return tuple(names) if names else None


def grade_namespace_scope(grade: Optional[TagGrade]) -> NamespaceScope:
    """Grade the namespace scope of a graded session (MFP-019 AC1).

    The own project comes from the graded ``project`` tag (the write target,
    unchanged); the ADDITIONAL read scope comes ONLY from an explicit
    declared-projects tag. Nothing is inferred from mount URIs, layer config,
    profile content, cwd or workspace — absent the tag the scope is exactly
    today's single-project session.
    """
    values: Mapping[str, str] = grade.values if grade is not None else {}
    write_ns = str(values.get("project") or "").strip()

    parsed: Dict[str, Tuple[str, ...]] = {}
    malformed: List[str] = []
    for tag in DECLARATION_TAGS:
        raw = str(values.get(tag) or "").strip()
        if not raw:
            continue
        names = parse_declared_namespaces(raw)
        if names is None:
            malformed.append(tag)
        else:
            parsed[tag] = names

    if malformed:
        return NamespaceScope(
            write_ns=write_ns,
            declared=(),
            read_namespaces=(write_ns,) if write_ns else (),
            source=",".join(malformed),
            refused_reason=(
                f"malformed declared-projects tag(s) {', '.join(malformed)}: a "
                f"declaration is a namespace list joined by ',' or '+' (never "
                f"guessed, never partially trusted)"
            ),
        )

    if len(parsed) > 1:
        distinct = {names for names in parsed.values()}
        if len(distinct) > 1:
            pairs = tuple((tag, str(values.get(tag) or "")) for tag in parsed)
            detail = ", ".join(f"{tag}={list(names)}" for tag, names in parsed.items())
            return NamespaceScope(
                write_ns=write_ns,
                declared=(),
                read_namespaces=(write_ns,) if write_ns else (),
                source="tags:" + ",".join(parsed),
                ambiguous=True,
                refused_reason=(
                    f"conflicting declared-projects sources ({detail}) — "
                    f"declaration refused (fail-closed); only the session "
                    f"project {write_ns!r} stays readable"
                ),
                conflict_values=pairs,
            )

    declared: Tuple[str, ...] = ()
    source = ""
    if parsed:
        source = (
            f"tag:{next(iter(parsed))}"
            if len(parsed) == 1
            else "tags:" + ",".join(parsed)
        )
        declared_names: Tuple[str, ...] = next(iter(parsed.values()))
        declared = tuple(name for name in declared_names if name != write_ns)

    read_namespaces: List[str] = []
    if write_ns:
        read_namespaces.append(write_ns)
    for name in declared:
        if name != write_ns and name not in read_namespaces:
            read_namespaces.append(name)
    return NamespaceScope(
        write_ns=write_ns,
        declared=declared,
        read_namespaces=tuple(read_namespaces),
        source=source,
    )


def uri_namespace(uri: str) -> Optional[str]:
    """The namespace a mount uri names (MFP-019 AC5 grading point).

    Returns ``""`` when the uri names NO namespace at all — a ``file://`` /
    ``auger://`` layer, or a duckbrain uri without the ``ns`` authority
    (``duckbrain://manual``): those rows belong to the session's own project
    and behave exactly as before. Returns the parsed namespace for
    ``duckbrain://ns/<namespace>/...``. Returns ``None`` ONLY when a uri claims
    a namespace slot but names nothing usable (``duckbrain://ns/``): that is
    unprovable, and an unprovable namespace is never mounted (fail-closed).
    """
    text = str(uri or "").strip()
    if not text:
        return ""
    try:
        parts = urllib.parse.urlsplit(text)
    except ValueError:
        return ""
    if parts.scheme.lower() != "duckbrain":
        return ""
    if parts.netloc.lower() != "ns":
        return ""
    path = parts.path[1:] if parts.path.startswith("/") else ""
    raw_ns = path.split("/", 1)[0]
    namespace = urllib.parse.unquote(raw_ns).strip()
    if not namespace or "/" in namespace or "\x00" in namespace:
        return None
    return namespace


# ---------------------------------------------------------------------------
# mount tracking (layer logic — ours; rows live in DuckBrain via the wire)
# ---------------------------------------------------------------------------


@dataclass
class MountEntry:
    uri: str
    layer_id: str
    slice_name: str
    pinned: bool
    ceiling: Optional[int]
    source_rule: str
    status: str = "planned"  # planned | applied | unapplied | skipped | unmounted
    detail: str = ""
    content: str = ""  # tail-delivery payload (filled by the fetch path)
    # MFP-019: the DECLARED namespace this row belongs to ('' = the session's
    # own project, the single-project default). Every wire verb that touches
    # this row names it, and only a graded declared namespace can appear here —
    # a row whose uri named an undeclared namespace is never created.
    namespace: str = ""
    # FILE layers only: the resolved read location + the character window the
    # content occupies (protocol doc sec 3 item 4 — served by location+window,
    # never forked into storage). Empty/None for duckbrain/auger layers.
    location: str = ""
    window: Optional[Tuple[int, int]] = None
    # chars already accounted to the server for this row (the delta baseline).
    # 0 = nothing reported yet. The plugin never stores an absolute budget.
    reported_chars: int = 0
    # last turn whose prefetch actually delivered this mount (protocol doc
    # sec 1.1 mount-table column last_hit_turn). Observability only — the
    # cold-K counter is per session turn, not per row.
    last_hit_turn: Optional[int] = None

    @property
    def served_chars(self) -> int:
        """Chars this mount would ACTUALLY serve right now.

        ``prefetch`` delivers ``content[-ceiling:]`` and then strips the block
        body, so the budget quantity is the stripped delivered length — never
        the fetched length and never a whitespace over-count.
        """
        text = self.content or ""
        if not text:
            return 0
        if self.ceiling is not None and self.ceiling >= 0:
            text = text[-self.ceiling :] if self.ceiling else ""
        return len(text.strip())

    def view(self) -> Dict[str, Any]:
        return {
            "uri": self.uri,
            "layer_id": self.layer_id,
            "slice": self.slice_name,
            "pinned": self.pinned,
            "ceiling": self.ceiling,
            "source_rule": self.source_rule,
            "status": self.status,
            "detail": self.detail,
            "location": self.location or None,
            "window": list(self.window) if self.window is not None else None,
            "served_chars": self.served_chars,
            "reported_chars": self.reported_chars,
            "last_hit_turn": self.last_hit_turn,
            "namespace": self.namespace or None,
        }


class MemoryFabricProvider(MemoryProvider):
    """Hermes memory-provider plugin: Memory Fabric (H3), layer logic only.

    Construction is cheap and side-effect free. ``initialize()`` grades the
    session's relayed tags, loads the profile config from
    ``~/.hermes/memory-fabric/``, and — only for a scoped session — executes
    the T0 mount set through the wire. ``prefetch()`` delivers the tail of
    already-mounted content and never mounts (the manager bounds external
    prefetch at 8s) and never edits the system base (immutable per session).
    """

    def __init__(
        self,
        profile: str = config_mod.DEFAULT_PROFILE,
        config_root: Optional[str] = None,
        enabled: bool = True,
        client: Optional[Any] = None,
        typed_engine: Optional[Any] = None,
        retention_policy: Optional[retention.RetentionPolicy] = None,
    ) -> None:
        self._profile = profile or config_mod.DEFAULT_PROFILE
        self._config_root = config_root
        self._enabled = bool(enabled)
        # MFP-046: the record-scale/retention policy is constructor-injected
        # config (like the profile), not per-session state — it survives the
        # initialize() reset. Default: the documented plugin defaults.
        self._retention_policy = (
            retention_policy
            if retention_policy is not None
            else retention.default_policy()
        )
        # MFP-014: the stub is the PLACEHOLDER client until initialize() runs
        # the wire factory against the loaded profile; an explicitly injected
        # client (tests / an alternate transport) is never replaced.
        self._client = client if client is not None else FabricWireClient()
        self._client_injected = client is not None
        self._wire_client_reason = ""
        # MFP-013 typed-decisions seam: None = built from the profile config
        # at the decision boundary (deterministic local engine); an injected
        # engine (tests / a remote-capable adapter) replaces it there.
        # ---- per-session state (reset by every initialize) ----
        self._session_id: Optional[str] = None
        self._grade: Optional[TagGrade] = None
        self._cfg: Optional[config_mod.ProfileConfig] = None
        self._mounts: List[MountEntry] = []
        self._system_base: str = ""
        self._degraded_reason: str = ""
        self._config_reason: str = ""
        self._wire_client_reason = ""
        self._available_reason: str = ""
        self._turn: int = 0
        self._receipt_gaps: int = 0
        # MFP-006 per-session trigger state
        self._task_id: str = ""  # graded task_id ("" = absent: pins do not hold)
        self._cold_turns: int = 0  # consecutive turns with no mount hit
        self._turn_had_hit: bool = False  # a mount was delivered since last sync
        self._typed_engine = typed_engine  # injectable Jev seam (MFP-013)
        # MFP-019 graded namespace scope of the current session (None = no
        # scoped session yet); built from the graded tags at initialize.
        self._scope: Optional[NamespaceScope] = None
        # MFP-045: how the active profile was selected (call|lane|default).
        self._profile_source: str = ""

    # -- identity ---------------------------------------------------------
    @property
    def name(self) -> str:
        return "memory-fabric"

    @property
    def session_id(self) -> Optional[str]:
        return self._session_id

    @property
    def session_grade(self) -> Optional[TagGrade]:
        return self._grade

    @property
    def namespace_scope(self) -> Optional[NamespaceScope]:
        """Graded namespace scope of the current session (None when unscoped).

        ``read_namespaces`` is the full read scope in declared order (own
        project first); ``write_ns`` is the default write target. Exposed for
        the status surface and for tests — the wire verbs use it directly.
        """
        return self._scope

    @property
    def profile_name(self) -> str:
        return self._cfg.profile if self._cfg is not None else self._profile

    @property
    def profile_source(self) -> str:
        """How the active profile was selected: call | lane | default.

        '' before the first initialize. Selection never changes the project
        scope — it only chooses which declared profile's layers/rules/budgets
        mount inside the graded namespace (MFP-045 AC2).
        """
        return self._profile_source

    @property
    def mount_entries(self) -> Tuple[MountEntry, ...]:
        return tuple(self._mounts)

    @property
    def system_base(self) -> str:
        return self._system_base

    @property
    def degraded_reason(self) -> str:
        return self._degraded_reason

    @property
    def config_error(self) -> str:
        return self._config_reason

    @property
    def wire_client_reason(self) -> str:
        """Why the live wire degraded to the fail-closed stub ('' when a real
        client — or an injected one — is in use). Names the missing ENV VAR
        NAME, never a credential value (fail-closed law)."""
        return self._wire_client_reason

    # -- availability (NETWORK-FREE by contract) --------------------------
    def is_available(self) -> bool:
        """Pure local check: plugin enabled + a usable profile config on disk.

        No socket, no http, no probing — a configured-but-unreachable backend
        is a NORMAL state (deterministic-only turn, receipt gap, status
        surface), never an availability error and never a retry storm.
        """
        if not self._enabled:
            self._available_reason = "plugin disabled"
            return False
        try:
            config_mod.load_profile(self._profile, self._config_root)
        except config_mod.ConfigError as exc:
            self._available_reason = str(exc)
            return False
        self._available_reason = ""
        return True

    def unavailable_reason(self) -> str:
        """Why the last availability check refused (or '' when available)."""
        return self._available_reason or self._config_reason or ""

    def _build_wire_client(self) -> bool:
        """Build the wire client from the CURRENT profile's engines (MFP-014).

        Returns True when the session may proceed (a real client, or the
        deterministic stub degrade with a surfaced reason). A malformed
        ``engines.duckbrain_wire`` block follows the fail-closed unscoped
        config path and returns False — the caller returns immediately.
        Construction is I/O-free; the credential is read from the env var the
        profile names and stored only INSIDE the client.
        """
        assert self._cfg is not None  # called only with a loaded profile
        try:
            settings = wire_factory.resolve_wire_settings(self._cfg.engines)
            client = wire_factory.build_wire_client(self._cfg.engines, os.environ)
        except wire_factory.WireFactoryError as exc:
            # Config errors follow the EXISTING fail-closed unscoped path
            # (same handling as a broken profile file): no grading, no
            # mounts, deterministic-only.
            self._config_reason = str(exc)
            self._grade = TagGrade(
                False, GRADE_UNKNOWN, f"no usable profile config: {exc}", {}
            )
            self._system_base = ""
            log.warning(
                "memory-fabric: fail-closed, unusable engines.duckbrain_wire: %s",
                exc,
            )
            return False
        if client is None:
            # Deterministic stub degrade: the credential env var is unset,
            # empty, or invalid. The reason names the VAR NAME only — the
            # value is never read into this module (fail-closed law).
            self._client = FabricWireClient()
            self._wire_client_reason = (
                "fabric wire unavailable: credential env "
                f"{settings.api_key_env!r} is unset, empty, or invalid "
                "(deterministic stub degrade, fail-closed)"
            )
            log.info("memory-fabric: %s", self._wire_client_reason)
        else:
            self._client = client
        return True

    # -- session lifecycle ------------------------------------------------
    def initialize(self, session_id: str = "", **kwargs: Any) -> None:
        """Grade identity (fail-closed), load profile config, mount T0.

        T0 mounts are executed HERE, not in prefetch: the manager bounds
        external prefetch at 8s and a cold turn-1 fetch would blow it (turn 1
        may legitimately show no recall indicator — documented in the protocol
        doc). Tag grading is fail-closed: missing/ambiguous tags mean UNSCOPED,
        no mounts, no system base, writes quarantined. Tags are never inferred
        from cwd/agent_workspace/basename — those kwargs are ignored here on
        purpose.
        """
        # reset: an instance may serve sessions sequentially; nothing survives.
        self._session_id = str(session_id or "")
        self._grade = None
        self._cfg = None
        self._mounts = []
        self._system_base = ""
        self._degraded_reason = ""
        self._config_reason = ""
        self._wire_client_reason = ""
        self._turn = 0
        self._receipt_gaps = 0
        self._task_id = ""
        self._cold_turns = 0
        self._turn_had_hit = False
        self._scope = None
        self._tag_source: str = "none"
        self._project_alias: Optional[Tuple[str, str]] = None
        self._profile_source = ""

        if not self._enabled:
            # Parked plugin: no config read, no T0 transaction, no provider I/O.
            self._grade = TagGrade(False, GRADE_UNKNOWN, "plugin disabled (parked)", {})
            self._available_reason = "plugin disabled"
            return

        # MFP-045: the call request is the HIGHEST-precedence profile source.
        # It is loaded directly (today's behaviour); the lane mapping is
        # consulted only when no call profile was requested, AFTER identity
        # grading (the lane id comes from the graded tags).
        requested_profile = str(kwargs.get("profile") or "").strip()
        profile = requested_profile or self._profile
        try:
            self._cfg = config_mod.load_profile(
                profile, kwargs.get("config_root", self._config_root)
            )
        except config_mod.ConfigError as exc:
            # deterministic fail-closed default: no usable config = unscoped,
            # no mounts, deterministic-only. Never repair or guess.
            self._config_reason = str(exc)
            self._grade = TagGrade(
                False, GRADE_UNKNOWN, f"no usable profile config: {exc}", {}
            )
            self._system_base = ""
            log.warning("memory-fabric: fail-closed, no usable config: %s", exc)
            return

        # MFP-014: with NO injected client, build the wire client ONCE per
        # session from the loaded profile (``engines.duckbrain_wire``) —
        # never per verb. Construction is I/O-free; the credential is read
        # from the env var the profile names and is stored only INSIDE the
        # client (never logged, never in an error string).
        if not self._client_injected:
            if not self._build_wire_client():
                return

        projects_path = (
            self._cfg.tag_sources.get("projects_path")
            if self._cfg is not None
            else None
        )
        tags, source, tag_refusal = tag_arrival.resolve_init_tags_ex(
            kwargs,
            self._config_root,
            projects_path=projects_path,
        )
        self._tag_source = source
        self._grade = grade_session_tags(tags)
        if tag_refusal and not self._grade.scoped:
            # MFH-011: a present-but-malformed MEMORY_FABRIC_TAGS names the
            # malformed field instead of the generic no-tags reason. A
            # host-tagged session that already graded scoped is untouched —
            # host session tags outrank the env var.
            self._grade = TagGrade(
                False, GRADE_UNKNOWN, tag_refusal, self._grade.values
            )
        # Lane -> project canonicalisation (explicit alias map only). A lane id
        # that maps to a family namespace reads AND writes that family's memory;
        # an unmapped id keeps its own value and mounts nothing.
        if self._cfg is not None and self._grade.values:
            canonical = canonical_project_values(self._grade.values, self._cfg.projects)
            if canonical is not self._grade.values:
                before = str(self._grade.values.get("project") or "")
                after = str(canonical.get("project") or "")
                self._grade = TagGrade(
                    self._grade.scoped,
                    self._grade.grade,
                    self._grade.reason,
                    canonical,
                    self._grade.ambiguous,
                )
                self._project_alias = (before, after)
                log.info(
                    "memory-fabric: project alias %s -> %s (explicit map)",
                    before,
                    after,
                )
        # The graded task_id drives the while_task_resolves pin (sec 2 / L3):
        # absent or empty means the pin condition does NOT hold (fail-closed —
        # never inferred from another tag or from the workspace).
        self._task_id = str(self._grade.values.get("task_id") or "").strip()
        if not self._grade.scoped:
            # unscoped: NO mounts, no system base line; writes are quarantined.
            # The caller session id stays as-is: identity is never minted for
            # an unscoped session (fail-closed law).
            self._system_base = ""
            if self._grade.ambiguous:
                # MFP-013: tags WERE supplied and grading found a real
                # ambiguity — receipt the typed-decisions call (engine-gated;
                # NEVER for a no-tags session). Still no mounts, still
                # fail-closed unscoped.
                self._receipt_ambiguity_decision()
            log.info(
                "memory-fabric: session %s unscoped (%s)",
                self._session_id[:12],
                self._grade.reason,
            )
            return

        # MFP-045: profile SELECTION — call request > lane mapping > default.
        # Selection runs AFTER identity grading and NEVER re-grades it: the
        # project scope comes from the graded tags alone, so a call request or
        # a lane mapping can only choose WHICH declared profile's
        # layers/rules/budgets mount inside that scope — never the scope
        # itself (AC2). The lane mapping is read from the BOOTSTRAP (default)
        # profile; the raw lane id is matched first, the canonical project
        # family second.
        raw_lane = (
            self._project_alias[0]
            if self._project_alias
            else str(self._grade.values.get("project") or "")
        )
        canonical_lane = str(self._grade.values.get("project") or "")
        selected, source = config_mod.resolve_profile_name(
            requested_profile or None,
            (raw_lane, canonical_lane),
            self._cfg.lane_profiles,
            self._profile,
        )
        self._profile_source = source
        if selected != self._cfg.profile:
            try:
                selected_cfg = config_mod.load_profile(
                    selected, kwargs.get("config_root", self._config_root)
                )
            except config_mod.ConfigError as exc:
                # Fail-closed with an actionable error: the selection named a
                # profile that is missing or invalid. Never guess a fallback —
                # a silently substituted profile is exactly the silent-loss
                # class the fail-closed law exists to prevent.
                self._config_reason = str(exc)
                self._grade = TagGrade(
                    False,
                    GRADE_UNKNOWN,
                    f"no usable profile config: {exc}",
                    {},
                )
                self._cfg = None
                self._system_base = ""
                log.warning(
                    "memory-fabric: fail-closed, selected profile unusable: %s", exc
                )
                return
            log.info(
                "memory-fabric: profile %s -> %s (source: %s)",
                self._cfg.profile,
                selected,
                source,
            )
            self._cfg = selected_cfg
            if not self._client_injected:
                # The wire client follows the SELECTED profile's engines —
                # still once per session and before any wire I/O, never per
                # verb (MFP-014 law unchanged).
                if not self._build_wire_client():
                    return

        # Binding identity (MFP-012): chat_id + thread_id are part of the
        # effective id every wire surface below uses, so two threads sharing a
        # caller session id can never collide on mounts or the binding read.
        self._session_id = effective_session_id(
            self._session_id or "", self._grade.values
        )
        # MFP-019: grade the DECLARED namespace scope. The own project comes
        # from the graded project tag; extra read scope comes ONLY from an
        # explicit declared-projects tag. Nothing here is inferred from mount
        # URIs, layer config or profile content.
        self._scope = grade_namespace_scope(self._grade)
        # A declaration is an explicit, receipted act: one receipt BEFORE any
        # mount (so the audit trail records the declaration that authorized the
        # fan-out), including the typed-decisions call when two sources
        # conflict (arbitrated exactly once) or a value is malformed.
        self._receipt_declaration()
        self._read_binding()
        self._run_t0_mounts()
        # Immutable per session (prefix-cache invariant): set exactly once,
        # with only stable facts — never per-turn numbers or mount counts.
        self._system_base = (
            f"Memory Fabric active (profile: {self._cfg.profile}, "
            f"identity grade: {self._grade.grade})."
        )

    # -- namespace scope helpers (MFP-019) --------------------------------
    def _namespaces(self) -> Tuple[str, ...]:
        """The READ scope in declared order — the own project first.

        Falls back to the graded project alone when no scope was graded (an
        unscoped session returns before any wire call, so this is only the
        defensive path for a pre-initialize call).
        """
        if self._scope is not None and self._scope.read_namespaces:
            return self._scope.read_namespaces
        own = self._project_ns()
        return (own,) if own else ()

    def _txn_key(self, base: str, namespace: str) -> str:
        """Idempotency key for ONE namespace's transaction.

        A single-project session keeps the historical key byte-for-byte (AC1:
        nothing changes without a declaration); a DECLARED extra namespace gets
        its own suffixed key, because two namespaces inside one turn are two
        distinct transactions and must never share a replayable key.
        """
        if not namespace or namespace == self._project_ns():
            return base
        return f"{base}:{namespace}"

    def _resolve_namespace(self, uri: str) -> Tuple[str, str]:
        """Grade one mount uri against the declared scope (AC5 refusal point).

        Returns ``(namespace, refusal)``: a namespace to name on the wire, or
        ``""`` plus a deterministic refusal detail. A uri that names NO
        namespace (``file://`` / ``auger://``) belongs to the session's own
        project; a ``duckbrain://ns/<namespace>/...`` uri must name the own
        project or an explicitly DECLARED one, else it is refused here and the
        namespace never reaches the wire.
        """
        namespace = uri_namespace(uri)
        own = self._project_ns()
        if namespace is None:
            return "", (
                f"{REASON_UNDECLARED_NAMESPACE}: mount uri {uri!r} does not "
                f"name a resolvable namespace (fail-closed: an unprovable "
                f"namespace is never mounted)"
            )
        if not namespace:
            return own, ""
        if self._scope is not None and self._scope.allows_read(namespace):
            return namespace, ""
        declared = list(self._scope.declared) if self._scope is not None else []
        return "", (
            f"{REASON_UNDECLARED_NAMESPACE}: namespace {namespace!r} named by "
            f"{uri!r} is neither the session project {own!r} nor a declared "
            f"project {declared} — refused (fail-closed, zero wire I/O)"
        )

    # -- binding read (GET only; a gap is non-fatal) ----------------------
    def _read_binding(self) -> None:
        """Read the session's binding row ONCE per declared namespace.

        ``GET /api/fabric/v1/binding`` is the only binding verb this MVP has
        (there is NO binding write in this plugin — the store owns rows), so
        ``None`` (HTTP 404) is the normal unbound state and is ignored. One
        row is read per namespace in DECLARED order (MFP-019 AC2/AC4: the
        binding surface names the declared set). Any wire failure is the SAME
        non-fatal degradation as the other verbs: logged, surfaced, and T0
        mounts still run.
        """
        for namespace in self._namespaces():
            try:
                self._client.get_binding(self._session_id or "", project_ns=namespace)
            except WireUnavailable as exc:
                if not self._degraded_reason:
                    self._degraded_reason = f"{exc.verb}: {exc.reason}"
                log.info(
                    "memory-fabric: binding read degraded for %s: %s",
                    namespace,
                    exc,
                )
                continue

    # -- T0: spawn mounts (initialize only) -------------------------------
    def _run_t0_mounts(self) -> None:
        cfg = self._cfg
        grade = self._grade
        assert cfg is not None and grade is not None  # scoped path only

        planned: List[MountEntry] = []
        skipped: List[MountEntry] = []
        refused: List[MountEntry] = []
        for layer in cfg.layers:
            firing = [
                r
                for r in layer.rules
                if str((cfg.rules.get(r) or {}).get("on", "")) == T0_EVENT
            ]
            if not firing:
                # additive law: a mount needs a rule that authorizes it.
                continue
            uri = self._resolve_uri(layer.uri, grade.values)
            if uri is None:
                skipped.append(
                    MountEntry(
                        uri=layer.uri,
                        layer_id=layer.id,
                        slice_name="whole",
                        pinned=bool(layer.pin),
                        ceiling=layer.ceiling,
                        source_rule=firing[0],
                        status="skipped",
                        detail="uri placeholder has no graded tag value "
                        "(fail-closed: layer scope unresolved)",
                    )
                )
                continue
            # MFP-019 AC5: a uri naming an UNDECLARED namespace is refused here
            # — deterministic, local, and with zero wire I/O for that
            # namespace. Nothing is inferred from the layer config.
            namespace, refusal = self._resolve_namespace(uri)
            if refusal:
                refused.append(
                    MountEntry(
                        uri=uri,
                        layer_id=layer.id,
                        slice_name="whole",
                        pinned=bool(layer.pin),
                        ceiling=layer.ceiling,
                        source_rule=firing[0],
                        status="refused",
                        detail=refusal,
                    )
                )
                log.info("memory-fabric: mount refused: %s", refusal)
                continue
            # EVERY T0-firing rule mounts: slices coexist per uri (protocol doc
            # sec 1.1), so a layer with recent-5 + prd-on-load is two rows, not
            # a silently dropped second rule.
            for rule_name in firing:
                rule = cfg.rules.get(rule_name) or {}
                slice_name = str(rule.get("slice") or rule.get("take") or "whole")
                planned.append(
                    MountEntry(
                        uri=uri,
                        layer_id=layer.id,
                        slice_name=slice_name,
                        pinned=bool(layer.pin),
                        ceiling=layer.ceiling,
                        source_rule=rule_name,
                        status="planned",
                        namespace=namespace,
                    )
                )

        self._mounts = skipped + refused
        if not planned:
            return

        # AC2: one transaction per DECLARED namespace, in declared order. The
        # server derives the namespace from `project_ns`, so rows of different
        # namespaces can never share one call.
        applied: List[MountEntry] = []
        for namespace in self._namespaces():
            rows = [m for m in planned if m.namespace == namespace]
            if not rows:
                continue
            request = [
                # delta_chars, never an absolute budget: a T0 mount has served
                # nothing yet, so its opening delta is 0 and later touches
                # report the positive growth.
                self._mount_payload(m, mount_delta(m, m.served_chars))
                for m in rows
            ]
            try:
                self._client.apply_mounts(
                    session_id=self._session_id or "",
                    project_ns=namespace,
                    turn=0,
                    mounts=request,
                    unmounts=(),
                    reslices=(),
                    # per-namespace key: two namespaces in one turn are two
                    # distinct transactions, never one replayable idempotency
                    # key.
                    idempotency_key=self._txn_key(f"{self._session_id}:t0", namespace),
                    trigger=T0_TRIGGER,
                )
            except WireUnavailable as exc:
                # configured-but-unreachable is NORMAL: deterministic-only turn,
                # ONE attempt (retry policy belongs to the MFP-003 client), no storm.
                self._degraded_reason = f"{exc.verb}: {exc.reason}"
                for m in rows:
                    m.status = "unapplied"
                    m.detail = self._degraded_reason
                continue
            for m in rows:
                m.status = "applied"
            applied.extend(rows)

        self._mounts = skipped + refused + planned
        if not applied:
            return
        # FILE layers are loaded by location at mount time and served from the
        # module's window — never copied into a store (two-system law). A load
        # failure leaves the row applied with a surfaced detail and no content.
        for m in applied:
            self._attach_file_slice(m, self._layer_by_id(m.layer_id))
        # DUCKBRAIN layers fetch their deterministic slice content NOW (T0,
        # not prefetch — the manager bounds external prefetch at 8s). A read
        # failure leaves the row applied with a surfaced detail and no
        # content; the turn stays deterministic either way (MFP-004).
        self._fetch_duckbrain_content(applied)
        self._append_t0_receipt(applied)

    # -- T0 content fetch for duckbrain layers (read-only GET) -------------
    def _fetch_duckbrain_content(self, mounted: List[MountEntry]) -> None:
        """Populate ``source: duckbrain`` mount rows via ``GET /api/memories``.

        Settings come from THIS session's profile (``engines.duckbrain_read``)
        and are resolved once here, so a config edit is effective on the next
        session with no code change. Every failure — missing credential,
        unreachable API, auth rejection, unsupported uri/take shape, empty
        result — is the SAME normal degraded state: the row stays applied
        with an explicit detail, content stays '', nothing is raised, and no
        request is retried. prefetch() then delivers only the ceiling-clipped
        tail of whatever actually arrived and never touches the wire.
        """
        targets = [
            m
            for m in mounted
            if m.status == "applied"
            and (getattr(self._layer_by_id(m.layer_id), "source", "") == "duckbrain")
        ]
        if not targets:
            return
        cfg = self._cfg
        if cfg is None:
            return
        try:
            settings = resolve_duckbrain_read_settings(cfg.engines, os.environ)
            read_client = DuckBrainReadClient(settings)
        except DuckBrainReadError as exc:
            detail = f"duckbrain read unavailable: {exc}"
            log.info("memory-fabric: %s", detail)
            for entry in targets:
                entry.detail = detail
            return

        for entry in targets:
            try:
                fetched = read_client.fetch_slice(entry.uri, entry.slice_name)
            except DuckBrainReadError as exc:
                entry.detail = f"duckbrain read unavailable: {exc}"
                log.info(
                    "memory-fabric: duckbrain read degraded for %s: %s",
                    entry.uri,
                    exc,
                )
                continue
            entry.content = fetched.content
            entry.detail = fetched.detail

    def _append_t0_receipt(self, mounted: List[MountEntry]) -> None:
        """One T0 receipt per session, carrying the pack hash (MFP-004).

        The hash covers exactly what ``prefetch()`` would deliver at this
        point (the ceiling-clipped tails of every applied mount that holds
        content — '' when nothing was fetched), so the receipt reproduces the
        pack instead of fabricating one (protocol doc sec 1.1 receipt body).
        """
        pack = self._render_pack(self._pack_blocks())
        # Belts-and-braces: wire content is sanitized, but a pathological tag
        # value must never crash initialize() after the mount transaction.
        pack_hash = hashlib.sha256(pack.encode("utf-8", "replace")).hexdigest()
        self._append_receipt(
            turn=0,
            trigger=T0_TRIGGER,
            mounted=[m.uri for m in mounted],
            pack_hash=pack_hash,
        )

    def _receipt_ambiguity_decision(self) -> None:
        """Receipt the typed-decisions (Jev) call for a TAGS-SUPPLIED ambiguity.

        Fires ONLY when ``engines.typed_decisions`` is configured on (a profile
        without it keeps today's pure-local grading: no engine call, no
        receipt) and only when grading found a real ambiguity — never for a
        no-tags session (battery item (b) stays zero-I/O). The engine is the
        injected ``typed_engine`` when one was handed to the constructor, else
        the deterministic local default; EVERY failure is caught at the
        boundary (:meth:`typed_decisions.safe_decide`) and receipted as failure
        evidence while the grade stays fail-closed unscoped. Never raises out
        of ``initialize()`` and never touches the turn path (MFP-013 AC1/AC2).
        """
        engines = self._cfg.engines if self._cfg is not None else None
        grade = self._grade
        if not typed_decisions.engine_enabled(engines) or grade is None:
            return
        engine = self._typed_engine or typed_decisions.LocalJevEngine()
        request = typed_decisions.DecisionRequest(
            session_id=self._session_id or "",
            decision=typed_decisions.DECISION_IDENTITY_AMBIGUITY,
            reason=grade.reason,
            values={},
        )
        calls = typed_decisions.safe_decide(
            engine, request, verb=typed_decisions.VERB_GRADE_AMBIGUITY
        )
        self._append_receipt(
            turn=0,
            trigger=TRIGGER_AMBIGUITY,
            engine_calls=calls,
            idempotency_key=f"{self._session_id or ''}:ambiguity",
        )

    def _receipt_declaration(self) -> None:
        """Receipt the graded multi-project DECLARATION (MFP-019 AC4/AC6).

        Fires only when a declared-projects tag actually carried one — a
        session with no declaration keeps today's receipt set byte-for-byte
        (AC1). The receipt body carries the additive ``declarations`` field
        (:meth:`NamespaceScope.receipt_view`: namespaces + source + write
        target) so the audit trail shows exactly what was declared and what
        that enabled.

        A CONFLICTING declaration (two sources naming different sets) is
        arbitrated ONCE here through the typed-decisions seam, and the call —
        real decision or explicit failure evidence — rides ``engine_calls``.
        The declaration itself still expands NOTHING (fail-closed): with no
        engine configured, or a dead engine, only the session's own project
        stays readable. Jev is consulted for ambiguity ONLY; a malformed value
        is a deterministic refusal and never reaches an engine.
        """
        scope = self._scope
        if scope is None or not scope.source:
            return
        engine_calls: Optional[List[Dict[str, Any]]] = None
        if scope.ambiguous:
            engine_calls = self._arbitrate_declaration(scope)
        self._append_receipt(
            turn=0,
            trigger=T0_TRIGGER,
            engine_calls=engine_calls,
            idempotency_key=f"{self._session_id or ''}:declaration",
        )

    def _arbitrate_declaration(self, scope: NamespaceScope) -> List[Dict[str, Any]]:
        """One typed-decisions call for an ambiguous declaration (AC6).

        Returns receipt-ready ``engine_calls`` rows: the real decision when an
        engine answered, else explicit failure evidence (empty ``verdict_ref``,
        never invented). The deterministic refusal outcome is the SAME either
        way — the engine can annotate an ambiguity, it can never widen the
        graded read scope.
        """
        verb = typed_decisions.VERB_ARBITRATE_DECLARATION
        engines = self._cfg.engines if self._cfg is not None else None
        if not typed_decisions.engine_enabled(engines):
            # No engine configured: the refusal stands and the receipt records
            # the absent engine (never a silent skip, never a new dependency).
            return [
                typed_decisions.EngineFailure(
                    engine=typed_decisions.ENGINE_NONE,
                    verb=verb,
                    detail=(
                        "no typed-decisions engine configured "
                        f"(engines.typed_decisions is off) — declaration "
                        f"ambiguity refused deterministically: "
                        f"{scope.refused_reason}"
                    ),
                    lane=typed_decisions.LANE_LOCAL,
                ).to_engine_call()
            ]
        engine = self._typed_engine or typed_decisions.LocalJevEngine()
        request = typed_decisions.DecisionRequest(
            session_id=self._session_id or "",
            decision=typed_decisions.DECISION_DECLARATION_AMBIGUITY,
            reason=scope.refused_reason,
            # the conflicting graded values, keyed by tag spelling — nothing
            # inferred, nothing partially trusted.
            values=dict(scope.conflict_values),
            verb=verb,
            outcome=typed_decisions.OUTCOME_REFUSED,
        )
        return typed_decisions.safe_decide(engine, request, verb=verb)

    def _append_receipt(
        self,
        *,
        turn: int,
        trigger: str,
        mounted: Iterable[str] = (),
        evicted: Iterable[str] = (),
        evicted_chars: int = 0,
        idempotency_key: str = "",
        pack_hash: str = "",
        engine_calls: Optional[List[Dict[str, Any]]] = None,
        write: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Append one fabric receipt; a gap is counted, never raised.

        Receipts are the audit trail (protocol doc sec 1.1 ``/receipts``), not
        the mutation: a failed append must LEAVE the mutation in place and
        surface as ``_receipt_gaps`` + a degraded reason, because turning a
        ledger outage into a lost mount/unmount would lose the layer state the
        receipt exists to describe.

        ``pack_hash`` (T0 receipts) covers the pack ``prefetch()`` delivers,
        so the receipt reproduces the pack; it is omitted on later triggers.

        ``idempotency_key`` is supplied by trigger-bearing receipts (cold /
        reslice / ambiguity) so two different triggers inside one turn cannot
        collide on the deterministic ``sha256(session_id|turn)`` receipt key.

        ``engine_calls`` (MFP-013) rides only when a typed-decisions boundary
        produced entries — real decision or explicit failure evidence, never
        an invented verdict ref.
        """
        receipt: Dict[str, Any] = {
            "session_id": self._session_id,
            "turn": turn,
            "trigger": trigger,
            "mounted": list(mounted),
            "evicted": list(evicted),
            "hold_ms": 0,
            # DuckBrain's FabricReceiptSchema REQUIRES engine_calls (closed
            # essentials, src/receipts/fabricReceipt.ts) — an absent key is a
            # 400 VALIDATION_ERROR receipt gap. Empty array = no typed call.
            "engine_calls": [dict(call) for call in engine_calls]
            if engine_calls
            else [],
        }
        if evicted_chars:
            receipt["evicted_chars"] = int(evicted_chars)
        if pack_hash:
            receipt["pack_hash"] = str(pack_hash)
        if engine_calls:
            receipt["engine_calls"] = [dict(call) for call in engine_calls]
        # MFP-019 AC4: the declaration rides the EXISTING receipt verb as an
        # additive body field — no schema change, no DDL. Present only when a
        # declaration was actually made (a plain session's receipt is
        # unchanged).
        if self._scope is not None and self._scope.source:
            receipt["declarations"] = self._scope.receipt_view()
        # MFP-035 AC5: provenance of the accepted tag declaration. Present
        # only when a layer supplied tags; a no-tags session's receipt stays
        # byte-for-byte unchanged (battery item (b) zero-I/O class).
        if self._tag_source and self._tag_source != "none":
            receipt["tag_source"] = self._tag_source
        if write:
            # AC3: a caller-named cross-project write records its target
            # namespace, so the audit trail shows WHERE the write was aimed.
            receipt["write"] = dict(write)
        try:
            if idempotency_key:
                self._client.append_receipt(receipt, idempotency_key=idempotency_key)
            else:
                self._client.append_receipt(receipt)
        except WireUnavailable as exc:
            # receipt gap, not a turn failure: surfaced in status, counted.
            self._receipt_gaps += 1
            if not self._degraded_reason:
                self._degraded_reason = f"{exc.verb}: {exc.reason}"
            return False
        return True

    @staticmethod
    def _resolve_uri(uri: str, values: Mapping[str, str]) -> Optional[str]:
        """Resolve ``{placeholder}`` tokens from GRADED tag values only.

        Fail-closed per layer: a placeholder with no graded value means the
        layer's scope is unresolved — skip the layer, never guess the value.
        """
        out = uri
        for holder in sorted(set(_URI_PLACEHOLDER.findall(uri))):
            value = values.get(holder)
            if not value:
                return None
            out = out.replace("{" + holder + "}", value)
        if "{" in out or "}" in out:
            # a malformed/unmatched brace still names an unresolved scope;
            # refuse instead of mounting a literal placeholder URI.
            return None
        return out

    # -- layer budget policy: pins, floors, proposal refusals --------------
    def _row_key(self, entry: MountEntry) -> str:
        """Synthetic row key of one mount entry (see :func:`mount_key`)."""
        return mount_key(self._session_id or "", entry.uri, entry.slice_name)

    def _pin_active(self, layer: Any) -> bool:
        """Does this layer's configured pin CURRENTLY protect its mounts?

        ``while_task_resolves`` holds only while the graded session carries a
        ``task_id`` value — absent/empty means the condition does not hold
        (fail-closed: never inferred from another tag). An unrecognized pin
        condition is treated as a STATIC pin: silently unpinning on a value the
        protocol does not define would destroy a mount the operator asked to
        keep, while over-protecting merely defers to a manual unmount.
        """
        if layer is None or layer.pin is None:
            return False
        if layer.pin == PIN_WHILE_TASK_RESOLVES:
            return bool(self._task_id)
        return True

    def _pin_expired(self, layer: Any) -> bool:
        """A configured pin whose condition no longer holds."""
        return (
            layer is not None and layer.pin is not None and not self._pin_active(layer)
        )

    def _entry_protected(self, entry: MountEntry) -> bool:
        """Is this mount currently pin-protected (cold unmount must skip it)?"""
        layer = self._layer_by_id(entry.layer_id)
        if layer is None:
            # unknown layer (manual/foreign row): honor the recorded flag.
            return bool(entry.pinned)
        return self._pin_active(layer)

    def _floor_violation(self, layer: Any, removing: Iterable[MountEntry]) -> str:
        """``""`` when the proposal holds the layer floor, else the BUDGET_FLOOR
        detail. Empty means "allowed".

        Floors are a plugin-side budget guarantee (protocol doc sec 2: a layer
        may declare ``floor``); a proposal that would take the layer below it is
        refused LOCALLY — no network call, no server round trip. ``floor`` is
        measured in served chars, and mounts that stay applied in the layer
        (pinned rows included) count toward meeting it.

        A *pin-expired* layer is exempt: the pin's condition no longer holds, so
        it stops protecting the layer's floor too (that is the only way an
        eviction of an L3 mount can ever be allowed — otherwise floor+pin would
        deadlock every eviction forever).
        """
        if layer is None:
            return ""
        floor = int(getattr(layer, "floor", 0) or 0)
        if floor <= 0:
            return ""
        if self._pin_expired(layer):
            return ""
        removing_ids = {id(m) for m in removing}
        remaining = sum(
            m.served_chars
            for m in self._mounts
            if m.layer_id == layer.id
            and m.status == "applied"
            and id(m) not in removing_ids
        )
        if remaining < floor:
            return (
                f"{REASON_BUDGET_FLOOR}: layer {layer.id} floor {floor} would be "
                f"violated (remaining {remaining} chars)"
            )
        return ""

    # -- request payloads (deltas, never absolutes) -----------------------
    def _mount_payload(self, entry: MountEntry, delta_chars: int) -> Dict[str, Any]:
        """One ``mounts[]`` entry: row identity + a SIGNED ``delta_chars``."""
        return {
            "uri": entry.uri,
            "slice": entry.slice_name,
            "pinned": bool(entry.pinned),
            "source_rule": entry.source_rule,
            "layer_id": entry.layer_id,
            "ceiling": entry.ceiling,
            "delta_chars": int(delta_chars),
        }

    def _release_payload(self, entry: MountEntry) -> Dict[str, Any]:
        """One ``unmount_deltas[]`` entry: the signed budget release of a row.

        ``delta_chars`` is negative (``mount_delta(entry, 0, reported)``): the
        chars this row was accounted for and is now giving back. The plugin
        still never sends an absolute ``token_cost_chars``.
        """
        return {
            "mount_key": self._row_key(entry),
            "uri": entry.uri,
            "slice": entry.slice_name,
            "delta_chars": mount_delta(entry, 0, entry.reported_chars),
        }

    def _cold_k(self) -> int:
        """``t5_cold_turns`` from the profile config; 0 = trigger disabled.

        No inferred default: a profile that does not configure the knob does not
        get cold unmounts (fail-closed, one effective value per key).
        """
        if self._cfg is None:
            return 0
        raw = self._cfg.triggers.get("t5_cold_turns")
        if raw is None:
            return 0
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):  # pragma: no cover - config validates ints
            return 0

    def _cold_proposal(
        self,
    ) -> Tuple[List[MountEntry], List[Tuple[MountEntry, Dict[str, Any]]]]:
        """Split the cold candidates into (allowed, locally refused).

        Candidates are the applied, non-pin-protected mounts; a layer whose
        floor the whole cold set would breach is refused as a unit (a partial
        eviction needs an ordering policy — Jev eviction ties are explicitly
        out of MVP scope, so nothing here guesses an order).
        """
        candidates = [
            m
            for m in self._mounts
            if m.status == "applied" and not self._entry_protected(m)
        ]
        if not candidates:
            return [], []
        by_layer: Dict[str, List[MountEntry]] = {}
        for entry in candidates:
            by_layer.setdefault(entry.layer_id, []).append(entry)
        allowed: List[MountEntry] = []
        refused: List[Tuple[MountEntry, Dict[str, Any]]] = []
        for layer_id, group in by_layer.items():
            layer = self._layer_by_id(layer_id)
            violation = self._floor_violation(layer, group)
            if not violation:
                allowed.extend(group)
                continue
            floor = int(getattr(layer, "floor", 0) or 0)
            for entry in group:
                refused.append(
                    (
                        entry,
                        {
                            "uri": entry.uri,
                            "slice": entry.slice_name,
                            "mount_key": self._row_key(entry),
                            "reason": REASON_BUDGET_FLOOR,
                            "floor": floor,
                            "detail": violation,
                        },
                    )
                )
        return allowed, refused

    # -- per-turn delivery (TAIL ONLY; never mounts, never edits base) ----
    def _pack_blocks(self) -> List[Tuple[MountEntry, str]]:
        """The rendered per-mount blocks prefetch would deliver right now.

        PURE: no hit accounting, no wire, no state change — the T0 receipt
        hashes the same rendering ``prefetch()`` returns (pack reproduction),
        so the hit bookkeeping must live in prefetch only. Returns
        ``(entry, block)`` pairs so prefetch marks exactly the entries whose
        block actually went out.
        """
        pairs: List[Tuple[MountEntry, str]] = []
        for entry in self._mounts:
            if entry.status != "applied" or not entry.content:
                # only wire-applied mounts deliver: an unapplied mount never
                # reached the server-side mount table, so serving its content
                # would be un-receipted (fail-closed).
                continue
            text = entry.content
            if entry.ceiling is not None and entry.ceiling >= 0 and text:
                text = text[-entry.ceiling :] if entry.ceiling else ""
            text = text.strip()
            if not text:
                continue
            where = entry.uri
            if entry.location:
                where = f"{entry.uri} -> {entry.location}"
            if entry.window is not None:
                where = f"{where} (window {entry.window[0]}:{entry.window[1]})"
            pairs.append((entry, f"[{entry.layer_id}] {where} :: {text}"))
        return pairs

    def _render_pack(self, blocks: List[Tuple[MountEntry, str]]) -> str:
        """Wrap the mount blocks in the deterministic memory-fabric envelope."""
        if self._cfg is None:
            return ""
        if not blocks:
            return ""
        return (
            f'<memory-fabric profile="{self._cfg.profile}" '
            f'mounts="{len(blocks)}">\n'
            + "\n".join(block for _entry, block in blocks)
            + "\n</memory-fabric>"
        )

    def prefetch(self, query: str = "", *, session_id: str = "") -> str:
        """Deliver the tail of already-mounted content for the upcoming turn.

        Contract: no mounting here (T0 ran in initialize; the manager bounds
        external prefetch at 8s), no wire call of any kind, and the system
        base is immutable — this method never touches it. Returns '' when
        nothing is mounted or no content has been fetched yet
        (deterministic-only turn)."""
        if not (
            self._grade is not None and self._grade.scoped and self._cfg is not None
        ):
            return ""
        pairs = self._pack_blocks()
        if not pairs:
            return ""
        # COLD-K HIT: these mounts were actually served into the turn, so the
        # session is not cold (read by the next sync_turn).
        for entry, _block in pairs:
            entry.last_hit_turn = self._turn + 1
            self._turn_had_hit = True
        return self._render_pack(pairs)

    def deliver_mount_content(self, uri: str, content: str) -> bool:
        """Attach fetched slice content to its mount entry (the fetch path —
        MFP-004 — calls this; prefetch then delivers only the tail). Only an
        applied mount accepts content."""
        for entry in self._mounts:
            if entry.uri == uri and entry.status == "applied":
                entry.content = content
                return True
        return False

    def _attach_file_slice(self, entry: MountEntry, layer: Any) -> None:
        """Load a ``source: file`` layer by location (MFP-005 seam).

        The file is READ here and the mount row keeps only the resolved path +
        character window in memory; nothing is written anywhere. The workspace
        root comes from the GRADED ``workspace`` tag only — absent means the
        layer's URI placeholder stays unresolved (skipped earlier) and is never
        guessed from cwd. A load failure is surfaced on the row and leaves the
        turn deterministic; it is never a session error.
        """
        if layer is None or getattr(layer, "source", "") != "file":
            return
        workspace = None
        if self._grade is not None:
            workspace = self._grade.values.get("workspace")
        try:
            loaded = file_slices.load_file_slice(
                entry.uri,
                entry.slice_name,
                max_chars=entry.ceiling,
                workspace=workspace,
            )
        except file_slices.FileSliceError as exc:
            entry.detail = f"file slice unavailable: {exc}"
            return
        entry.content = loaded.content
        entry.location = loaded.location
        entry.window = loaded.window
        if loaded.truncated:
            entry.detail = (
                f"file window {loaded.window[0]}:{loaded.window[1]} "
                f"of {loaded.location} (truncated)"
            )

    # -- provider surface (mirrors the deployed shim's contract) ----------
    def system_prompt_block(self) -> str:
        """Stable system base, set once at initialize; immutable per session."""
        return self._system_base

    def queue_prefetch(self, query: str = "", *, session_id: str = "") -> None:
        """No-op in the skeleton: slice fetching is MFP-004 scope, and prefetch
        never mounts. Kept for provider-contract parity."""
        return None

    def on_pre_compress(self, messages: Any = None) -> str:
        """T4 compact injection is opt-in-off per profile (protocol doc sec 2);
        the consolidation write path is a later row. Return nothing."""
        return ""

    def on_memory_write(
        self,
        action: str,
        target: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Bridge one built-in memory-tool write through ``records:validate``.

        The deployed Hermes ABC hook (MFP-015): the memory manager invokes it
        after ``notify_memory_tool_write`` commits, so the ``metadata`` dict
        handed in here is the ONLY sanctioned source of the committed
        ``metadata["previous_content"]`` — provenance NEVER comes from tool
        args or any untrusted channel (protocol doc sec 3 item 3; see
        :mod:`memory_fabric.write_ingest`, which shapes the payload).

        UNSCOPED session: deterministic quarantine — no provider I/O, no
        raise, no state mutation (fail-closed law, same as every fabric tool).

        SCOPED session: ONE ``validate_record`` pre-flight through the client
        — ``{"content": content}`` + kind (metadata's string kind, else
        ``raw_note``) + project from the graded tag + ``actor="plugin"`` and
        one source row ``{"uri": target, "snapshot_hash": ...}`` where the
        hash covers ``sha256(metadata["previous_content"])`` when the
        committed metadata carries a non-empty string previous content
        (replace/remove semantics), else ``sha256(content)``. This is the
        documented MVP pre-flight surface ONLY: no storage write, no
        ``POST /api/memories``, no mutation of any built-in memory store
        (two-system law — DuckBrain owns records), and no receipt.

        A ``WireUnavailable`` degrades exactly like every other verb: surfaced
        on ``degraded_reason``/stats, not raised, mount state untouched, one
        attempt (no retry storm). Nothing about the payloads — content or
        previous content — is ever logged; only the digest lands on the wire.
        """
        if not self._scoped():
            # FAIL-CLOSED LAW: quarantined — return before touching anything.
            return None
        plan = write_ingest.build_write_plan(action, target, content, metadata)
        if plan is None:
            # nothing to ingest (no string content): deterministic no-op.
            return None
        # project comes from the GRADED tag only (same rule as the durable
        # fabric verbs; the ABC call carries no project of its own — identity
        # is never inferred from the write's target or caller).
        project = str(
            self._grade.values.get("project") if self._grade is not None else ""
        )
        try:
            self._client.validate_record(
                plan.record,
                kind=plan.kind,
                project=project,
                sources=plan.sources,
                actor="plugin",
            )
        except WireUnavailable as exc:
            self._degraded_reason = f"{exc.verb}: {exc.reason}"
        return None

    def sync_turn(
        self,
        user_content: str = "",
        assistant_content: str = "",
        *,
        session_id: str = "",
        messages: Any = None,
    ) -> None:
        """End-of-turn bookkeeping: server-side budget deltas + cold-K unmount.

        Two jobs, ONE transaction per turn per session (protocol doc sec 1.1:
        per-turn touches ride the multi-op transaction — one lock, one audit
        batch, one fsync):

        1. **Budget deltas.** Every applied mount whose served chars moved since
           its last report sends a ``mounts[]`` touch carrying a signed
           ``delta_chars`` (never an absolute ``token_cost_chars``). A mount that
           has never been reported sends its current positive delta only.
        2. **Cold-K unmount.** A scoped turn with NO mount hit advances
           ``_cold_turns``; at ``triggers.t5_cold_turns`` the non-pin-protected
           applied mounts are unmounted in the same transaction (status
           ``unmounted`` + a reason), then ONE ``T5`` receipt is appended. Pinned
           mounts are never cold-unmounted; a proposal that breaches a layer
           floor is refused locally (``BUDGET_FLOOR``) with no network call.

        Degradation: a ``WireUnavailable`` leaves every status untouched and
        keeps the cold counter AT the trigger (never reset) so the pending
        trigger is retried on the next turn instead of being silently lost.

        Unscoped sessions do nothing at all — no counter, no wire, no state.
        """
        if not (
            self._grade is not None and self._grade.scoped and self._cfg is not None
        ):
            return None

        had_hit = self._turn_had_hit
        self._turn_had_hit = False
        self._turn += 1

        k = self._cold_k()
        if had_hit:
            self._cold_turns = 0
        elif k > 0:
            # clamp at K: a reached-but-unserved trigger stays pending, so
            # ">= K" is true again next turn and the clamped value never grows
            # into a meaningless streak.
            self._cold_turns = min(self._cold_turns + 1, k)

        cold_targets: List[MountEntry] = []
        if k > 0 and self._cold_turns >= k:
            cold_targets, cold_refused = self._cold_proposal()
            for entry, refusal in cold_refused:
                # a local refusal is deterministic (no retry, no network): the
                # row stays applied and says why it was kept.
                entry.detail = refusal["detail"]

        target_ids = {id(m) for m in cold_targets}
        touches = [
            m
            for m in self._mounts
            if m.status == "applied"
            and id(m) not in target_ids
            and m.served_chars != m.reported_chars
        ]

        if not touches and not cold_targets:
            if k > 0 and self._cold_turns >= k:
                # nothing evictable and nothing pending: the proposal is closed
                # deterministically, so the (refused) proposal does not re-fire
                # every turn.
                self._cold_turns = 0
            return None

        self._send_turn_transaction(touches, cold_targets, k)
        return None

    def _send_turn_transaction(
        self,
        touches: List[MountEntry],
        cold_targets: List[MountEntry],
        cold_k: int,
    ) -> None:
        """One ``apply_mounts`` call PER NAMESPACE for this turn's work.

        AC7/MFP-019: the server derives the namespace from ``project_ns``, so a
        turn touching rows in two declared namespaces is two transactions, each
        carrying only its own rows (no payload ever mixes namespaces) and each
        with its own idempotency key. A namespace whose call fails keeps its
        rows/deltas pending (retried next turn) without discarding a sibling
        namespace's success; the cold counter is only cleared when the whole
        proposal actually landed.
        """
        order: List[str] = []
        for entry in list(touches) + list(cold_targets):
            if entry.namespace not in order:
                order.append(entry.namespace)

        evicted: List[MountEntry] = []
        released = 0
        failed = False
        for namespace in order:
            ns_touches = [m for m in touches if m.namespace == namespace]
            ns_cold = [m for m in cold_targets if m.namespace == namespace]
            payload_mounts = [
                self._mount_payload(m, mount_delta(m, m.served_chars, m.reported_chars))
                for m in ns_touches
            ]
            payload_unmounts = [self._row_key(m) for m in ns_cold]
            payload_releases = [self._release_payload(m) for m in ns_cold]
            extra: Dict[str, Any] = {}
            if payload_releases:
                extra["unmount_deltas"] = payload_releases
                extra["trigger"] = TRIGGER_COLD_UNMOUNT
            try:
                self._client.apply_mounts(
                    session_id=self._session_id or "",
                    project_ns=namespace,
                    turn=self._turn,
                    mounts=payload_mounts,
                    unmounts=payload_unmounts,
                    reslices=(),
                    idempotency_key=self._txn_key(
                        f"{self._session_id}:t{self._turn}:"
                        f"{'cold' if ns_cold else 'touch'}",
                        namespace,
                    ),
                    **extra,
                )
            except WireUnavailable as exc:
                # degrade deterministic-only for THIS namespace: statuses
                # unchanged, deltas unreported (so the next turn retries them).
                self._degraded_reason = f"{exc.verb}: {exc.reason}"
                failed = True
                continue

            for m in ns_touches:
                m.reported_chars = m.served_chars
            for m in ns_cold:
                released += m.reported_chars
                m.status = "unmounted"
                m.detail = (
                    f"cold: {cold_k} consecutive turns with no mount hit "
                    f"(t5_cold_turns={cold_k})"
                )
                evicted.append(m)

        if not evicted:
            return
        if not failed:
            self._cold_turns = 0
        # AC6: every successful cold unmount is receipted; a gap is counted,
        # never raised (see _append_receipt).
        self._append_receipt(
            turn=self._turn,
            trigger=TRIGGER_COLD_UNMOUNT,
            evicted=[m.uri for m in evicted],
            evicted_chars=released,
            idempotency_key=f"{self._session_id}:t{self._turn}:{TRIGGER_COLD_UNMOUNT}",
        )

    # -- reslice (new row + unmount of the old, one transaction) ----------
    def reslice(
        self, uri: str, new_slice: str, *, trigger: str = TRIGGER_RESLICE
    ) -> Dict[str, Any]:
        """Replace one applied mount's slice: new row + unmount of the old.

        Slices COEXIST per uri, so the old row is addressed by its synthetic
        ``mount_key`` — and the whole change rides ONE ``apply_mounts``
        transaction carrying ``reslices`` (new slice), ``unmounts`` (the old
        row) and the signed release delta. The in-memory entry is replaced ONLY
        after the wire accepts it; the old entry is retained as ``unmounted``
        with a reason so the session's mounted_at history stays visible without
        inventing any local storage.

        A reslice is a REPLACEMENT, not an eviction: the layer keeps exactly one
        row for that uri, so the floor check does not apply (the new row is
        unmounted-from-budget at 0 and grows on its first touch).
        """
        if not self._scoped():
            return {
                "status": "refused",
                "ok": False,
                "error": "session is unscoped — reslice refused (fail-closed)",
            }
        uri = str(uri or "").strip()
        new_slice = str(new_slice or "").strip()
        if not uri:
            return {"status": "refused", "ok": False, "error": "uri required"}
        if not new_slice:
            return {
                "status": "refused",
                "ok": False,
                "error": "new_slice required",
            }
        entry = next(
            (m for m in self._mounts if m.uri == uri and m.status == "applied"), None
        )
        if entry is None:
            return {
                "status": "refused",
                "ok": False,
                "error": f"uri {uri!r} is not mounted (applied)",
            }
        if entry.slice_name == new_slice:
            return {
                "status": "refused",
                "ok": False,
                "error": f"uri {uri!r} is already mounted on slice {new_slice!r}",
            }

        old_slice = entry.slice_name
        old_key = self._row_key(entry)
        reslices = [
            {
                # the row being replaced — the synthetic PK, not a bare uri
                "mount_key": old_key,
                "slice": new_slice,
                "uri": uri,
                "from_slice": old_slice,
            }
        ]
        try:
            self._client.apply_mounts(
                session_id=self._session_id or "",
                project_ns=entry.namespace or self._project_ns(),
                turn=self._turn,
                mounts=(),
                unmounts=[old_key],
                reslices=reslices,
                unmount_deltas=[self._release_payload(entry)],
                idempotency_key=self._txn_key(
                    f"{self._session_id}:t{self._turn}:reslice", entry.namespace
                ),
                trigger=trigger,
            )
        except WireUnavailable as exc:
            self._degraded_reason = f"{exc.verb}: {exc.reason}"
            return {
                "status": "unavailable",
                "ok": False,
                "error": exc.reason,
                "verb": exc.verb,
                "uri": uri,
                "slice": old_slice,
            }

        entry.status = "unmounted"
        entry.detail = f"resliced to {new_slice!r} (trigger {trigger})"
        new_entry = MountEntry(
            uri=uri,
            layer_id=entry.layer_id,
            slice_name=new_slice,
            pinned=entry.pinned,
            ceiling=entry.ceiling,
            source_rule=entry.source_rule,
            status="applied",
            detail=f"resliced from {old_slice!r} (trigger {trigger})",
            content="",
            reported_chars=0,
            last_hit_turn=entry.last_hit_turn,
            namespace=entry.namespace,
        )
        self._mounts.append(new_entry)
        # Every mount-creating path uses the same FILE seam: a reslice of a
        # readable file must carry its fresh location/window and serve content,
        # never leave a dark applied row (MFP-005 judge e3348578).
        self._attach_file_slice(new_entry, self._layer_by_id(new_entry.layer_id))
        self._append_receipt(
            turn=self._turn,
            trigger=trigger,
            mounted=[uri],
            evicted=[uri],
            evicted_chars=entry.reported_chars,
            idempotency_key=f"{self._session_id}:t{self._turn}:{trigger}",
        )
        return {
            "status": "ok",
            "ok": True,
            "uri": uri,
            "slice": new_slice,
            "old_slice": old_slice,
            "mount_key": old_key,
            "trigger": trigger,
            "mount": new_entry.view(),
        }

    def backup_paths(self) -> Tuple[str, ...]:
        """Profile paths hermes backup should cover (config is git-backed user
        data, never plugin-tree data)."""
        return (config_mod.profile_path(self._profile, self._config_root),)

    def _project_ns(self) -> str:
        """Graded project namespace — the ONLY namespace the wire verbs may name.

        DuckBrain's /api/fabric/v1 routes derive the namespace solely from the
        request's ``project_ns`` field (src/http/routes/fabric.ts) and grade it
        through requireNamespaceGrant; omitting it made every mount a 403
        ``no grant for namespace ''`` on the first live pilot (MFP-017).
        Identity is never inferred: an unscoped session yields "" and the
        unscoped path returns before any wire call.
        """
        return str((self._grade.values.get("project") if self._grade else "") or "")

    def get_status_config(
        self, provider_config: Optional[Mapping[str, Any]] = None
    ) -> dict:
        """Install-surface view of this provider's config — paths and flags only.

        Hermes calls ``provider.get_status_config(memory.<provider> config dict)``
        (hermes_cli/memory_setup.py); the parameter is accepted for that contract
        (MFP-017 pilot: the old zero-arg signature raised TypeError and blanked the
        status surface).
        Pure path math: no file read, no ``initialize()``, no socket, so the CLI
        status/config surfaces stay network-free and work for a profile whose
        config does not exist yet. ``backup_paths`` never points into the plugin
        tree (protocol doc sec 2: live config is ``~/.hermes/memory-fabric/``,
        the package ships templates only).
        """
        return {
            "profile": self._profile,
            "config_path": config_mod.profile_path(self._profile, self._config_root),
            "backup_paths": list(self.backup_paths()),
            "enabled": self._enabled,
        }

    @property
    def tag_source(self) -> str:
        return getattr(self, "_tag_source", "none")

    def shutdown(self) -> None:
        return None

    def stats(self) -> Dict[str, Any]:
        grade = self._grade
        return {
            "profile": self.profile_name,
            "profile_source": self._profile_source or None,
            "session_id": self._session_id,
            "scoped": bool(grade and grade.scoped),
            "grade": grade.grade if grade else None,
            "mounts": len(self._mounts),
            "mounted": sum(1 for m in self._mounts if m.status == "applied"),
            "degraded_reason": self._degraded_reason,
            "wire_client_reason": self._wire_client_reason,
            "receipt_gaps": self._receipt_gaps,
            "turn": self._turn,
            "cold_turns": self._cold_turns,
            "cold_k": self._cold_k(),
            "namespaces": list(self._namespaces()),
            "namespace_scope": (
                self._scope.receipt_view() if self._scope is not None else None
            ),
        }

    # -- tools ------------------------------------------------------------
    def get_tool_schemas(self) -> List[Dict[str, Any]]:
        # fresh copies: the module-level surface is immutable and never mutated.
        return copy_schemas()

    def handle_tool_call(
        self,
        tool_name: str = "",
        args: Optional[dict] = None,
        **kwargs: Any,
    ) -> str:
        """Dispatch one ``fabric_*`` tool call and ALWAYS return a JSON string.

        Matches the deployed ``MemoryProvider`` ABC contract —
        ``handle_tool_call(self, tool_name: str, args: dict[str, Any],
        **kwargs) -> str`` — which the Hermes manager invokes POSITIONALLY
        (``handle_tool_call('<tool>', {args}, profile=...)``).

        Tool-name resolution precedence, read in this exact order, first
        non-empty value wins (no ambiguity):
          1. the positional ``tool_name`` argument;
          2. ``kwargs["name"]``      (legacy kwarg-style callers);
          3. ``kwargs["tool"]``;
          4. ``kwargs["tool_name"]`` (manager versions deliver any of the
             three kwarg spellings).

        Dispatch-argument merge precedence for the mapping handed to the
        tool implementations: ``args`` (the tool's own arguments) first,
        then ``**kwargs`` (provider scope, e.g. ``profile=...``) overlaid on
        top, then the RESOLVED tool name written back last — so no
        ``args``/``kwargs`` field can silently overwrite the tool name this
        dispatch actually resolved. Existing kwargs-style callers
        (``name=..., uri=...``) keep working unchanged.

        Unknown or missing tool names are a typed refusal, never an
        exception; every outcome — ok, refused, unavailable, quarantined —
        is ``json.dumps`` of the same result-dict shapes as before
        ({"status": ..., "ok": ..., "tool": ..., ...}).
        """
        name = self._resolve_tool_name(tool_name, kwargs)
        dispatch: Dict[str, Any] = dict(args) if isinstance(args, dict) else {}
        dispatch.update(kwargs)
        dispatch["tool"] = name
        if name == "fabric_status":
            return json.dumps(self._tool_status(dispatch))
        if name == "fabric_mount":
            return json.dumps(self._tool_mount(dispatch))
        if name == "fabric_unmount":
            return json.dumps(self._tool_unmount(dispatch))
        if name == "fabric_reslice":
            return json.dumps(self._tool_reslice(dispatch))
        if name == "fabric_budget":
            return json.dumps(self._tool_budget(dispatch))
        if name in {
            "fabric_write",
            "fabric_remember",
            "fabric_update",
            "fabric_forget",
            "fabric_recall",
        }:
            return json.dumps(self._tool_crud(name, dispatch))
        return json.dumps(
            {
                "status": "refused",
                "ok": False,
                "error": f"unknown or missing fabric tool name {name!r}",
            }
        )

    @staticmethod
    def _resolve_tool_name(positional: str, kwargs: Mapping[str, Any]) -> str:
        """First non-empty of: positional tool_name, kwargs name / tool /
        tool_name (the deployed manager may deliver any of them)."""
        for candidate in (
            str(positional or "").strip(),
            str(kwargs.get("name") or "").strip(),
            str(kwargs.get("tool") or "").strip(),
            str(kwargs.get("tool_name") or "").strip(),
        ):
            if candidate:
                return candidate
        return ""

    def _scoped(self) -> bool:
        return bool(
            self._grade is not None and self._grade.scoped and self._cfg is not None
        )

    def _unscoped_error(self, message: str) -> str:
        """Append the already graded status reason without additional I/O."""
        grade = self._grade
        return f"{message}; {grade.reason}" if grade and not grade.scoped else message

    def _layer_by_id(self, layer_id: str):
        if self._cfg is None:
            return None
        for layer in self._cfg.layers:
            if layer.id == layer_id:
                return layer
        return None

    def _tool_status(self, kwargs: Mapping[str, Any]) -> Dict[str, Any]:
        grade = self._grade
        return {
            "status": "ok",
            "ok": True,
            "tool": "fabric_status",
            "session_id": self._session_id,
            "profile": self._cfg.profile if self._cfg else None,
            "profile_source": self._profile_source or None,
            "scoped": bool(grade and grade.scoped),
            "grade": grade.grade if grade else None,
            "unscoped_reason": grade.reason if grade and not grade.scoped else None,
            "config_error": self._config_reason or None,
            "degraded_reason": self._degraded_reason or None,
            "wire_client_reason": self._wire_client_reason or None,
            "mounts": [m.view() for m in self._mounts],
            "turn": self._turn,
            "cold_turns": self._cold_turns,
            "cold_k": self._cold_k(),
        }

    def _tool_mount(self, kwargs: Mapping[str, Any]) -> Dict[str, Any]:
        if not self._scoped():
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_mount",
                # MFH-011 AC4: the refusal names its remediation (the
                # .memory-fabric.tags declaration file path AND the
                # MEMORY_FABRIC_TAGS env variable).
                "error": self._unscoped_error(UNSCOPED_MOUNT_REFUSAL),
            }
        uri = str(kwargs.get("uri") or "").strip()
        if not uri:
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_mount",
                "error": "uri required",
            }
        layer_id = str(kwargs.get("layer_id") or "")
        layer = self._layer_by_id(layer_id) if layer_id else None
        if layer is None:
            # manual mounts still need a configured layer: budget/pin/rule
            # semantics come from config, never invented at the call site.
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_mount",
                "error": f"layer_id {layer_id!r} is not configured"
                if layer_id
                else "layer_id required",
            }
        # MFP-019 AC5: a manual mount naming an undeclared namespace is refused
        # LOCALLY with zero wire I/O; a uri naming a DECLARED one is mounted
        # through that namespace (never the session's own by default).
        namespace, refusal = self._resolve_namespace(uri)
        if refusal:
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_mount",
                "reason": REASON_UNDECLARED_NAMESPACE,
                "error": refusal,
                "uri": uri,
            }
        entry = MountEntry(
            uri=uri,
            layer_id=layer.id,
            slice_name="whole",
            pinned=bool(layer.pin),
            ceiling=layer.ceiling,
            source_rule="manual",
            status="planned",
            namespace=namespace,
        )
        try:
            self._client.apply_mounts(
                session_id=self._session_id or "",
                project_ns=namespace,
                turn=self._turn,
                # delta-only touch: a manual mount has served nothing yet, so
                # its opening delta is 0 (and never an absolute budget).
                mounts=[
                    self._mount_payload(entry, mount_delta(entry, entry.served_chars))
                ],
                unmounts=(),
                reslices=(),
                idempotency_key=self._txn_key(
                    f"{self._session_id}:t{self._turn}:mount", namespace
                ),
                trigger=TRIGGER_MANUAL,
            )
        except WireUnavailable as exc:
            entry.status = "unapplied"
            entry.detail = f"{exc.verb}: {exc.reason}"
            self._mounts.append(entry)
            self._degraded_reason = entry.detail
            return {
                "status": "unavailable",
                "ok": False,
                "tool": "fabric_mount",
                "error": exc.reason,
                "verb": exc.verb,
                "mount": entry.view(),
            }
        entry.status = "applied"
        self._mounts.append(entry)
        self._attach_file_slice(entry, layer)
        return {
            "status": "ok",
            "ok": True,
            "tool": "fabric_mount",
            "mount": entry.view(),
        }

    def _tool_unmount(self, kwargs: Mapping[str, Any]) -> Dict[str, Any]:
        if not self._scoped():
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_unmount",
                "error": self._unscoped_error(
                    "session is unscoped — unmount refused (fail-closed)"
                ),
            }
        uri = str(kwargs.get("uri") or "").strip()
        if not uri:
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_unmount",
                "error": "uri required",
            }
        targets = [m for m in self._mounts if m.uri == uri and m.status == "applied"]
        if not targets:
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_unmount",
                "error": f"uri {uri!r} is not mounted",
            }
        # FLOOR LAW: an unmount proposal that would take its layer below the
        # configured floor is refused LOCALLY — no network call at all (a
        # pin-expired layer is exempt; see _floor_violation). Slices can
        # coexist per uri, so the proposal covers every applied row of the uri.
        layer = self._layer_by_id(targets[0].layer_id)
        violation = self._floor_violation(layer, targets)
        if violation:
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_unmount",
                "reason": REASON_BUDGET_FLOOR,
                "floor": int(getattr(layer, "floor", 0) or 0),
                "error": violation,
                "uri": uri,
            }
        try:
            self._client.apply_mounts(
                session_id=self._session_id or "",
                project_ns=targets[0].namespace or self._project_ns(),
                turn=self._turn,
                mounts=(),
                unmounts=[uri],
                reslices=(),
                # the freed budget rides as a SIGNED delta, never an absolute.
                unmount_deltas=[self._release_payload(t) for t in targets],
                idempotency_key=self._txn_key(
                    f"{self._session_id}:t{self._turn}:unmount",
                    targets[0].namespace,
                ),
                trigger=TRIGGER_MANUAL,
            )
        except WireUnavailable as exc:
            self._degraded_reason = f"{exc.verb}: {exc.reason}"
            return {
                "status": "unavailable",
                "ok": False,
                "tool": "fabric_unmount",
                "error": exc.reason,
                "verb": exc.verb,
            }
        for target in targets:
            self._mounts.remove(target)
        return {"status": "ok", "ok": True, "tool": "fabric_unmount", "uri": uri}

    def _tool_reslice(self, kwargs: Mapping[str, Any]) -> Dict[str, Any]:
        """``fabric_reslice`` tool path over :meth:`reslice` (MFP-045 AC3).

        The typed schema lives in ``tools.py``; authorization is the scoped
        session plus an already-mounted uri — unscoped or undeclared/unmounted
        requests are refused by :meth:`reslice` BEFORE any wire I/O.
        """
        result = self.reslice(
            str(kwargs.get("uri") or ""),
            str(kwargs.get("new_slice") or kwargs.get("slice") or ""),
            trigger=str(kwargs.get("trigger") or TRIGGER_RESLICE),
        )
        result["tool"] = "fabric_reslice"
        return result

    def _tool_budget(self, kwargs: Mapping[str, Any]) -> Dict[str, Any]:
        """``fabric_budget`` (MFP-046 AC7): read-only remaining-budget report.

        Pure policy arithmetic over the SAME policy object the write path
        enforces: per-record, per-kind and per-project remaining budget, the
        retention classes and their TTL defaults. The plugin stores nothing
        (two-system law), so usage is caller-supplied; absent usage reports the
        caps with ``usage_source: "none"``, ``measured: false`` and null
        used/remaining bytes plus a ``usage_source_detail`` naming the missing
        server surface — unmeasured is never rendered as zero. No wire I/O, no
        mounts, no writes.
        """
        if not self._scoped():
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_budget",
                "error": "session is unscoped — budget refused (fail-closed)",
            }
        scope = self._scope
        own = scope.write_ns if scope is not None else self._project_ns()
        requested = str(kwargs.get("project") or "").strip()
        project = requested or own
        if project != own and (scope is None or not scope.allows_read(project)):
            declared = list(scope.declared) if scope is not None else []
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_budget",
                "reason": REASON_UNDECLARED_NAMESPACE,
                "error": (
                    f"{REASON_UNDECLARED_NAMESPACE}: budget target {project!r} is "
                    f"neither the session project {own!r} nor a declared "
                    f"project {declared} — refused (fail-closed, zero wire I/O)"
                ),
                "project": project,
            }
        usage = kwargs.get("usage")
        if usage is not None:
            usage_refusal = retention.validate_usage(usage)
            if usage_refusal is not None:
                return {
                    "status": "refused",
                    "ok": False,
                    "tool": "fabric_budget",
                    "code": usage_refusal.reason,
                    "error": usage_refusal.detail,
                    **dict(usage_refusal.fields),
                }
        return {
            "status": "ok",
            "ok": True,
            "tool": "fabric_budget",
            "budget": retention.budget_report(self._retention_policy, project, usage),
        }

    _CRUD_METHODS = {
        "fabric_write": "POST",  # deprecated alias: a durable create, never a validate
        "fabric_remember": "POST",
        "fabric_update": "PATCH",
        "fabric_forget": "DELETE",
        "fabric_recall": "GET",
    }

    def _tool_crud(self, name: str, args: Mapping[str, Any]) -> Dict[str, Any]:
        """Durable add/update/remove/recall through DuckBrain's scoped records.

        Every outcome carries ``persisted`` so a caller can never mistake a
        refusal for a stored fact. Storage belongs to DuckBrain (two-system
        law); this method only shapes the request, enforces the local
        pre-checks (scope, kind, sources, revision, byte cap) BEFORE any wire
        I/O, and verifies the returned receipt names this exact record and
        namespace before reporting ``persisted: true``.
        """

        def failure(status: str, error: str, **extra: Any) -> Dict[str, Any]:
            return {
                "tool": name,
                "status": status,
                "ok": False,
                "persisted": False,
                "error": error,
                **extra,
            }

        method = self._CRUD_METHODS[name]
        if not self._scoped():
            # FAIL-CLOSED LAW: an unscoped session performs NO provider I/O.
            return failure(
                "quarantined",
                self._unscoped_error(
                    "session unscoped — fabric record operation quarantined (fail-closed)"
                ),
            )

        scope = self._scope
        own = scope.write_ns if scope is not None else self._project_ns()
        # The design doc spells the remember target `scope`; it is the same
        # graded namespace as `project` (never inferred, never widened).
        requested = str(args.get("project") or args.get("scope") or "").strip()
        project = requested or own
        if project != own and (scope is None or not scope.allows_read(project)):
            declared = list(scope.declared) if scope is not None else []
            return failure(
                "refused",
                (
                    f"{REASON_UNDECLARED_NAMESPACE}: write target {project!r} is "
                    f"neither the session project {own!r} nor a declared "
                    f"project {declared} — refused (fail-closed, zero wire I/O)"
                ),
                reason=REASON_UNDECLARED_NAMESPACE,
                project=project,
            )
        if args.get("ttl") not in (None, ""):
            # A per-call ttl argument is not a wire field: retention classes
            # (MFP-046) carry the TTL policy. Silently ignoring a retention
            # request would be a false promise, so it is refused instead.
            return failure(
                "refused",
                "ttl is not a per-record argument: retention classes carry the "
                "TTL policy (memory_fabric/retention.py; dry-run by default)",
                code="TTL_NOT_SUPPORTED",
            )
        if method == "PATCH" and args.get("retention_class") not in (None, ""):
            # AC3: a record cannot silently change class through update. The
            # current class must come from a prior recall (the plugin stores
            # nothing); an unverifiable change is refused (fail-closed).
            requested_class = str(args.get("retention_class")).strip()
            current_class = str(args.get("current_retention_class") or "").strip()
            if not current_class:
                return failure(
                    "refused",
                    "retention class cannot change through update: the current "
                    "class is unknown (fail-closed; recall the record first)",
                    code=retention.REASON_RETENTION_CLASS_CHANGE,
                    requested=requested_class,
                )
            change_refusal = retention.guard_class_change(
                current_class, requested_class
            )
            if change_refusal is not None:
                return failure(
                    "refused",
                    change_refusal.detail,
                    code=change_refusal.reason,
                    **dict(change_refusal.fields),
                )
            # Same class on both sides: no change requested. The field is
            # stripped below and NEVER sent to the store on update.
        if method == "DELETE" and args.get("hard_delete"):
            # AC5: soft-delete/tombstone is the default; hard delete requires
            # a typed owner-policy approval with a named source — never an
            # env guess. The refusal is pre-wire.
            hard_refusal = retention.guard_hard_delete(
                self._retention_policy.owner_approval
            )
            if hard_refusal is not None:
                return failure(
                    "refused",
                    hard_refusal.detail,
                    code=hard_refusal.reason,
                    **dict(hard_refusal.fields),
                )
        if not project:
            return failure("refused", "no scoped project namespace to write to")

        # MFP-045: the SELECTED profile's write policy is enforced BEFORE any
        # wire I/O. Absent policy keys keep the pre-MFP-045 behaviour; a
        # profile may only tighten the global contract, never widen it.
        cfg = self._cfg
        assert cfg is not None  # the _scoped() gate above guarantees it
        policy = cfg.write
        if method in ("POST", "PATCH", "DELETE") and (
            str(policy.get("default") or "allow") == "quarantine"
        ):
            return failure(
                "quarantined",
                f"profile {cfg.profile!r} write policy is default: "
                f"quarantine — {method} writes refused (fail-closed, zero wire I/O)",
                code="WRITE_QUARANTINED_BY_PROFILE",
                profile=cfg.profile,
            )

        content = args.get("content")
        if method in ("POST", "PATCH") and (
            not isinstance(content, str) or not content.strip()
        ):
            return failure("refused", "content required")
        if method in ("POST", "PATCH") and policy.get("max_record_bytes") is not None:
            profile_cap = int(policy["max_record_bytes"])
            content_bytes = len(str(content).encode("utf-8", "replace"))
            if content_bytes > profile_cap:
                return failure(
                    "refused",
                    f"content is {content_bytes} bytes, exceeding profile "
                    f"{cfg.profile!r} write.max_record_bytes {profile_cap}",
                    code="SIZE_OVER_PROFILE_CAP",
                    cap=profile_cap,
                    record_bytes=content_bytes,
                )

        body: Dict[str, Any] | None = None
        if method == "POST":
            key = args.get("key")
            if key is not None and (not isinstance(key, str) or not key.strip()):
                return failure(
                    "refused", "key, when supplied, must be a non-blank string"
                )
            key = key.strip() if isinstance(key, str) else ""
            kind = str(args.get("kind") or record_contract.DEFAULT_RECORD_KIND).strip()
            if kind not in record_contract.RECORD_KINDS:
                return failure(
                    "refused",
                    f"kind must be one of {', '.join(record_contract.RECORD_KINDS)}",
                    code="KIND_NOT_IN_ENUM",
                    kind=kind,
                )
            allowed_kinds = policy.get("kinds")
            if allowed_kinds is not None and kind not in allowed_kinds:
                return failure(
                    "refused",
                    f"kind {kind!r} is not writable under profile "
                    f"{cfg.profile!r} (write.kinds: {list(allowed_kinds)})",
                    code="KIND_NOT_WRITABLE_BY_PROFILE",
                    kind=kind,
                )
            # MFP-046 AC3: an unknown retention class is a typed refusal
            # BEFORE any wire I/O (fail-closed: never mapped to a default).
            requested_retention = args.get("retention_class")
            if isinstance(requested_retention, str) and requested_retention.strip():
                class_refusal = retention.check_retention_class(
                    requested_retention.strip(), self._retention_policy, project
                )
                if class_refusal is not None:
                    return failure(
                        "refused",
                        class_refusal.detail,
                        code=class_refusal.reason,
                        **dict(class_refusal.fields),
                    )
            sources, sources_error = record_contract.clean_sources(args.get("sources"))
            if sources_error:
                return failure(
                    "refused", sources_error, code="SNAPSHOT_CITATION_MISSING"
                )
            record_id = record_contract.derive_record_id(project, key, str(content))
            create_body: Dict[str, Any] = {
                "project_ns": project,
                "project": project,
                "id": record_id,
                "content": content,
                "kind": kind,
                "domain": str(args.get("domain") or kind),
                "sources": sources,
                "actor": str(args.get("actor") or "plugin"),
                "session": self._session_id or "",
            }
            if key:
                create_body["key"] = key
            for field in ("effective_at", "retention_class"):
                raw_value = args.get(field)
                if isinstance(raw_value, str) and raw_value.strip():
                    create_body[field] = raw_value.strip()
            body = create_body
        else:
            existing_id = args.get("record_id")
            if not isinstance(
                existing_id, str
            ) or not record_contract.RECORD_ID_RE.fullmatch(existing_id):
                return failure("refused", "valid record_id required")
            record_id = existing_id
            if method == "GET":
                body = None
            else:
                revision = args.get("expected_revision")
                if not record_contract.valid_expected_revision(revision):
                    return failure(
                        "refused",
                        "expected_revision must be a positive integer (optimistic concurrency)",
                        code="EXPECTED_REVISION_REQUIRED",
                    )
                body = {
                    "expected_revision": revision,
                    "actor": str(args.get("actor") or "plugin"),
                    "session": self._session_id or "",
                }
                if method == "PATCH":
                    body["content"] = content
                reason = args.get("reason")
                if isinstance(reason, str) and reason.strip():
                    body["reason"] = reason.strip()
                if method == "DELETE" and args.get("hard_delete"):
                    # AC5: reached only with a valid OwnerApproval (the guard
                    # above refused otherwise). The approval's named source
                    # rides the request so the store's policy gate can audit
                    # WHO approved; execution stays server-side.
                    approval = self._retention_policy.owner_approval
                    body["hard_delete"] = True
                    body["hard_delete_approval"] = (
                        str(approval.source) if approval is not None else ""
                    )

        if body is not None:
            # MFP-046 AC1: the byte caps (per-record, and per-kind when the
            # policy declares one) are enforced HERE, before any wire I/O,
            # through the retention policy — the refusal carries a
            # machine-readable reason code plus the cap and measured size.
            try:
                body_bytes = record_contract.canonical_byte_length(body)
            except (TypeError, ValueError):
                return failure(
                    "refused",
                    "record must be JSON-serializable (UTF-8 text)",
                    code="FABRIC_BODY_INVALID",
                )
            body_kind = str(body.get("kind") or "") if method == "POST" else ""
            cap_refusal = retention.check_record_cap(
                body_bytes, body_kind, self._retention_policy, project
            )
            if cap_refusal is not None:
                return failure(
                    "refused",
                    cap_refusal.detail,
                    code=cap_refusal.reason,
                    **dict(cap_refusal.fields),
                )

        try:
            result = self._client.scoped_record(method, project, record_id, body)
        except WireUnavailable as exc:
            code = str(getattr(exc, "code", "") or "")
            self._degraded_reason = f"{exc.verb}: {exc.reason}"
            if code in ("REVISION_CONFLICT", "IDEMPOTENCY_CONFLICT", "RECORD_EXISTS"):
                status = "conflict"
            elif code == "RECORD_NOT_FOUND":
                status = "absent"
            elif code == "RECORD_DELETED":
                status = "deleted"
            elif isinstance(exc, FabricRefused):
                # The wire ANSWERED with a deterministic protocol refusal
                # (400/403/409/422). Reporting that as "unavailable" would
                # blur a refusal into a transport failure, so the envelope
                # code and the HTTP status ride through verbatim — this is
                # how a server-side size/target refusal stays legible.
                status = "refused"
            else:
                status = "unavailable"
            extra: Dict[str, Any] = {"code": code, "verb": exc.verb}
            if isinstance(exc, FabricRefused):
                extra["http_status"] = exc.status
            return failure(status, exc.reason, **extra)

        if not isinstance(result, Mapping):
            return failure(
                "unavailable",
                "scoped record wire returned a non-object body",
                code="INVALID_RECEIPT",
            )

        if method == "GET":
            if result.get("absent"):
                tombstone = bool(result.get("tombstone"))
                return {
                    "tool": name,
                    "status": "deleted" if tombstone else "absent",
                    "ok": False,
                    "persisted": False,
                    "absent": True,
                    "tombstone": tombstone,
                    "record_id": record_id,
                    "namespace": project,
                    **(
                        {"revision": result["revision"]} if "revision" in result else {}
                    ),
                }
            return {
                "tool": name,
                "status": "ok",
                "ok": True,
                "found": True,
                "absent": False,
                "persisted": True,
                "record": dict(result),
            }

        # NO FALSE SUCCESS: a mutation is only "ok" when the store returned a
        # receipt naming THIS record and namespace.
        if (
            result.get("persisted") is not True
            or result.get("record_id") != record_id
            or result.get("namespace") != project
            or not isinstance(result.get("receipt_id"), str)
            or not result.get("receipt_id")
            or not isinstance(result.get("revision"), int)
        ):
            return failure(
                "unavailable",
                "invalid persistence receipt; the record may or may not exist — reconcile before retrying",
                code="INVALID_RECEIPT",
            )

        response = {
            **dict(result),
            "tool": name,
            "status": "ok",
            "ok": True,
            "project": project,
        }
        if method == "DELETE":
            response.setdefault("tombstone", True)
            response["hard_deleted"] = False
        return response
