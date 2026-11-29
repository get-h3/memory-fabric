"""Memory Fabric controller — layer logic only (two-system law).

Owns: tag grading (fail-closed), profile-config interpretation, T0 mounts in
``initialize()``, prefetch tail delivery with an immutable system base, mount
tracking, and the ``fabric_*`` tool dispatch.

NEVER owns storage. DuckBrain owns records, receipts, tables, events, keys;
this module persists nothing beyond what the wire provides (handbook HMF4
sec 7, table 7-1). The wire client is MFP-003's surface; the skeleton ships a
typed fail-closed stub (client_stub.py) and degrades to deterministic-only.

FAIL-CLOSED LAW (protocol doc sec 3 item 3, handbook sec 1.1.2 / sec 4):
a missing or ambiguous session tag grades UNSCOPED — no mounts happen, the
plugin reports inactive for that session, and writes are quarantined. Tags
are NEVER inferred from cwd, agent workspace, or directory basenames.

Multiplexing contract: every per-profile / per-session value lives on the
provider INSTANCE. The module namespace carries immutable constants only.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from . import config as config_mod
from .client_stub import FabricWireClient, WireUnavailable
from .tools import copy_schemas

try:  # the deployed shim subclasses Hermes' MemoryProvider ABC; the skeleton
    # duck-types the same surface when hermes core is not importable (this repo).
    from agent.memory_provider import MemoryProvider  # type: ignore
except Exception:  # pragma: no cover - hermes core absent in the plugin repo

    class MemoryProvider:  # type: ignore[no-redef]
        """Duck-typed stand-in for ``agent.memory_provider.MemoryProvider``."""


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

_URI_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


# ---------------------------------------------------------------------------
# tag grading — the fail-closed identity gate
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TagGrade:
    """Outcome of grading relayed session tags.

    ``scoped`` is the only thing that authorizes mounts. ``grade`` is one of
    declared | verified | unknown (closed enum); ``reason`` is the surfacing
    string for the unscoped verdict — never empty when ``scoped`` is False.
    """

    scoped: bool
    grade: str
    reason: str
    values: Mapping[str, str]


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
        return TagGrade(
            False,
            GRADE_UNKNOWN,
            f"identity grade {grade!r} is not declared/verified — "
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
    status: str = "planned"  # planned | applied | unapplied | skipped
    detail: str = ""
    content: str = ""  # tail-delivery payload (filled by the fetch path)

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
    ) -> None:
        self._profile = profile or config_mod.DEFAULT_PROFILE
        self._config_root = config_root
        self._enabled = bool(enabled)
        # MFP-003 replaces this with the real /api/fabric/v1 client.
        self._client = client if client is not None else FabricWireClient()
        # ---- per-session state (reset by every initialize) ----
        self._session_id: Optional[str] = None
        self._grade: Optional[TagGrade] = None
        self._cfg: Optional[config_mod.ProfileConfig] = None
        self._mounts: List[MountEntry] = []
        self._system_base: str = ""
        self._degraded_reason: str = ""
        self._config_reason: str = ""
        self._available_reason: str = ""
        self._turn: int = 0
        self._receipt_gaps: int = 0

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
    def profile_name(self) -> str:
        return self._cfg.profile if self._cfg is not None else self._profile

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
        self._turn = 0
        self._receipt_gaps = 0

        profile = str(kwargs.get("profile") or self._profile)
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

        self._grade = grade_session_tags(kwargs.get("session_tags"))
        if not self._grade.scoped:
            # unscoped: NO mounts, no system base line; writes are quarantined.
            self._system_base = ""
            log.info(
                "memory-fabric: session %s unscoped (%s)",
                self._session_id[:12],
                self._grade.reason,
            )
            return

        self._run_t0_mounts()
        # Immutable per session (prefix-cache invariant): set exactly once,
        # with only stable facts — never per-turn numbers or mount counts.
        self._system_base = (
            f"Memory Fabric active (profile: {self._cfg.profile}, "
            f"identity grade: {self._grade.grade})."
        )

    # -- T0: spawn mounts (initialize only) -------------------------------
    def _run_t0_mounts(self) -> None:
        cfg = self._cfg
        grade = self._grade
        assert cfg is not None and grade is not None  # scoped path only

        planned: List[MountEntry] = []
        skipped: List[MountEntry] = []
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
            rule = cfg.rules.get(firing[0]) or {}
            slice_name = str(rule.get("slice") or rule.get("take") or "whole")
            planned.append(
                MountEntry(
                    uri=uri,
                    layer_id=layer.id,
                    slice_name=slice_name,
                    pinned=bool(layer.pin),
                    ceiling=layer.ceiling,
                    source_rule=firing[0],
                    status="planned",
                )
            )

        self._mounts = skipped
        if not planned:
            return

        request = [
            {
                "uri": m.uri,
                "slice": m.slice_name,
                "pinned": m.pinned,
                "source_rule": m.source_rule,
                "layer_id": m.layer_id,
                "ceiling": m.ceiling,
            }
            for m in planned
        ]
        try:
            self._client.apply_mounts(
                session_id=self._session_id or "",
                turn=0,
                mounts=request,
                unmounts=(),
                reslices=(),
                idempotency_key=f"{self._session_id}:t0",
                trigger=T0_TRIGGER,
            )
        except WireUnavailable as exc:
            # configured-but-unreachable is NORMAL: deterministic-only turn,
            # ONE attempt (retry policy belongs to the MFP-003 client), no storm.
            self._degraded_reason = f"{exc.verb}: {exc.reason}"
            for m in planned:
                m.status = "unapplied"
                m.detail = self._degraded_reason
            self._mounts = skipped + planned
            return

        for m in planned:
            m.status = "applied"
        self._mounts = skipped + planned
        self._append_t0_receipt(planned)

    def _append_t0_receipt(self, mounted: List[MountEntry]) -> None:
        """One T0 receipt per session (pack hash waits for content fetch in
        MFP-004 — the skeleton never fabricates a hash)."""
        receipt = {
            "session_id": self._session_id,
            "turn": 0,
            "trigger": T0_TRIGGER,
            "mounted": [m.uri for m in mounted],
            "evicted": [],
            "hold_ms": 0,
        }
        try:
            self._client.append_receipt(receipt)
        except WireUnavailable as exc:
            # receipt gap, not a turn failure: surfaced in status, counted.
            self._receipt_gaps += 1
            if not self._degraded_reason:
                self._degraded_reason = f"{exc.verb}: {exc.reason}"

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
        return out

    # -- per-turn delivery (TAIL ONLY; never mounts, never edits base) ----
    def prefetch(self, query: str = "", *, session_id: str = "") -> str:
        """Deliver the tail of already-mounted content for the upcoming turn.

        Contract: no mounting here (T0 ran in initialize; the manager bounds
        external prefetch at 8s) and the system base is immutable — this
        method never touches it. Returns '' when nothing is mounted or no
        content has been fetched yet (deterministic-only turn)."""
        if not (
            self._grade is not None and self._grade.scoped and self._cfg is not None
        ):
            return ""
        blocks: List[str] = []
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
            if text:
                blocks.append(f"[{entry.layer_id}] {entry.uri} :: {text}")
        if not blocks:
            return ""
        return (
            f'<memory-fabric profile="{self._cfg.profile}" '
            f'mounts="{len(blocks)}">\n' + "\n".join(blocks) + "\n</memory-fabric>"
        )

    def deliver_mount_content(self, uri: str, content: str) -> bool:
        """Attach fetched slice content to its mount entry (the fetch path —
        MFP-004 — calls this; prefetch then delivers only the tail). Only an
        applied mount accepts content."""
        for entry in self._mounts:
            if entry.uri == uri and entry.status == "applied":
                entry.content = content
                return True
        return False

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

    def sync_turn(
        self,
        user_content: str = "",
        assistant_content: str = "",
        *,
        session_id: str = "",
        messages: Any = None,
    ) -> None:
        """Per-turn counter only (cold-K unmount is MFP-006). No durable writes
        here — write paths belong to the validated fabric verbs."""
        if self._grade is not None and self._grade.scoped:
            self._turn += 1
        return None

    def backup_paths(self) -> Tuple[str, ...]:
        """Profile paths hermes backup should cover (config is git-backed user
        data, never plugin-tree data)."""
        return (config_mod.profile_path(self._profile, self._config_root),)

    def shutdown(self) -> None:
        return None

    def stats(self) -> Dict[str, Any]:
        grade = self._grade
        return {
            "profile": self.profile_name,
            "session_id": self._session_id,
            "scoped": bool(grade and grade.scoped),
            "grade": grade.grade if grade else None,
            "mounts": len(self._mounts),
            "mounted": sum(1 for m in self._mounts if m.status == "applied"),
            "degraded_reason": self._degraded_reason,
            "receipt_gaps": self._receipt_gaps,
            "turn": self._turn,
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
        if name == "fabric_write":
            return json.dumps(self._tool_write(dispatch))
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
            "scoped": bool(grade and grade.scoped),
            "grade": grade.grade if grade else None,
            "unscoped_reason": grade.reason if grade and not grade.scoped else None,
            "config_error": self._config_reason or None,
            "degraded_reason": self._degraded_reason or None,
            "mounts": [m.view() for m in self._mounts],
            "turn": self._turn,
        }

    def _tool_mount(self, kwargs: Mapping[str, Any]) -> Dict[str, Any]:
        if not self._scoped():
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_mount",
                "error": "session is unscoped — mounts refused (fail-closed)",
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
        entry = MountEntry(
            uri=uri,
            layer_id=layer.id,
            slice_name="whole",
            pinned=bool(layer.pin),
            ceiling=layer.ceiling,
            source_rule="manual",
            status="planned",
        )
        try:
            self._client.apply_mounts(
                session_id=self._session_id or "",
                turn=self._turn,
                mounts=[
                    {
                        "uri": entry.uri,
                        "slice": entry.slice_name,
                        "pinned": entry.pinned,
                        "source_rule": "manual",
                        "layer_id": entry.layer_id,
                        "ceiling": entry.ceiling,
                    }
                ],
                unmounts=(),
                reslices=(),
                idempotency_key=f"{self._session_id}:t{self._turn}:mount",
                trigger="manual",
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
                "error": "session is unscoped — unmount refused (fail-closed)",
            }
        uri = str(kwargs.get("uri") or "").strip()
        if not uri:
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_unmount",
                "error": "uri required",
            }
        target = next((m for m in self._mounts if m.uri == uri), None)
        if target is None:
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_unmount",
                "error": f"uri {uri!r} is not mounted",
            }
        try:
            self._client.apply_mounts(
                session_id=self._session_id or "",
                turn=self._turn,
                mounts=(),
                unmounts=[uri],
                reslices=(),
                idempotency_key=f"{self._session_id}:t{self._turn}:unmount",
                trigger="manual",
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
        self._mounts.remove(target)
        return {"status": "ok", "ok": True, "tool": "fabric_unmount", "uri": uri}

    def _tool_write(self, kwargs: Mapping[str, Any]) -> Dict[str, Any]:
        if not self._scoped():
            # FAIL-CLOSED LAW: unscoped writes are quarantined — refused AND
            # surfaced, never silently dropped and never written unscoped.
            return {
                "status": "quarantined",
                "ok": False,
                "tool": "fabric_write",
                "error": "session unscoped — write quarantined (fail-closed)",
            }
        content = kwargs.get("content")
        if not isinstance(content, str) or not content.strip():
            return {
                "status": "refused",
                "ok": False,
                "tool": "fabric_write",
                "error": "content required",
            }
        kind = str(kwargs.get("kind") or "raw_note")
        project = str(
            kwargs.get("project")
            or (self._grade.values.get("project") if self._grade else "")
        )
        try:
            self._client.validate_record(
                {"content": content},
                kind=kind,
                project=project,
                sources=(),
                actor="plugin",
            )
        except WireUnavailable as exc:
            self._degraded_reason = f"{exc.verb}: {exc.reason}"
            return {
                "status": "unavailable",
                "ok": False,
                "tool": "fabric_write",
                "error": exc.reason,
                "verb": exc.verb,
            }
        return {"status": "ok", "ok": True, "tool": "fabric_write"}
