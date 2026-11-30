"""Typed-decisions (Jev) engine seam — local-first, fail-closed, stdlib-only.

MFP-013. Config: ``engines.typed_decisions`` (protocol doc sec 2; the receipt
body's ``engine_calls`` item shape is sec 1.1). The seam is OPTIONAL: a profile
without it (absent, empty, ``off``/``none``/``false``/``deterministic``, or a
non-string scalar) keeps today's pure-local grading — no engine call, no
receipt, no new dependency.

The shipped engine is DETERMINISTIC and LOCAL: :class:`LocalJevEngine` re-states
the already-graded fail-closed decision under an honest receipt identity
(engine ``jev``, lane ``local``, zero cost) with a ``verdict_ref`` derived
(sha256) from the REAL decision payload — it never invents a remote verdict.
A remote-capable engine can be injected
(``MemoryFabricProvider(..., typed_engine=...)``): the decision boundary
(:func:`safe_decide`) catches EVERY failure — exception, timeout surfaced as an
exception, malformed decision — at that boundary, keeps the deterministic
unscoped grade, and receipts the failure evidence (``error`` +
``fallback: deterministic-local``, empty ``verdict_ref``) instead of a
fabricated one. Nothing here ever raises out of ``initialize()``/``prefetch()``.

Scope (MFP-013 + MFP-019): the boundaries wired today are identity ambiguity
at ``initialize()`` (tags WERE supplied but grading found them ambiguous —
never a no-tags session, which must stay receipt-free) and declaration
ambiguity (MFP-019: two conflicting declared-projects declaration sources).
Eligibility and eviction-tie decisions remain deterministic-local (the
protocol explicitly keeps Jev eviction ties out of MVP scope — see
``controller._cold_proposal``); they can route through this seam later
without changing its shape.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol

ENGINE_JEV = "jev"
ENGINE_NONE = "none"
VERB_GRADE_AMBIGUITY = "grade_ambiguity"
VERB_ARBITRATE_DECLARATION = "arbitrate_declaration"
DECISION_IDENTITY_AMBIGUITY = "identity_ambiguity"
DECISION_DECLARATION_AMBIGUITY = "declaration_ambiguity"
OUTCOME_UNSCOPED = "unscoped"
OUTCOME_REFUSED = "refused"
LANE_LOCAL = "local"
VERDICT_REF_VERSION = "jev-verdict-v1"
FALLBACK_DETERMINISTIC = "deterministic-local"

# Closed "engine off" vocabulary (case-insensitive). Anything else that is a
# non-empty string turns the seam ON; non-string scalars are OFF (fail-closed:
# a bare ``true`` names no engine to run).
_DISABLED_VALUES = frozenset({"", "off", "none", "false", "deterministic"})


def engine_enabled(engines: Optional[Mapping[str, Any]]) -> bool:
    """Is ``engines.typed_decisions`` configured ON?

    A missing engines entry, a blank or disabled value, and non-string
    scalars are all OFF — the caller must keep today's pure-local grading
    (no engine call, no receipt).
    """
    if not isinstance(engines, Mapping):
        return False
    raw = engines.get("typed_decisions")
    if isinstance(raw, Mapping):
        raw = raw.get("engine")
    if not isinstance(raw, str):
        return False
    return raw.strip().lower() not in _DISABLED_VALUES


@dataclass(frozen=True)
class DecisionRequest:
    """The graded facts one decision boundary hands the engine.

    ``values`` is the GRADED values mapping only (empty for an ambiguity —
    ambiguous tags are never partially trusted), never raw relayed tags and
    never environment/workspace inference (fail-closed identity law). For a
    declaration ambiguity (MFP-019) it carries the conflicting graded
    declaration values keyed by their tag spelling.

    ``verb``/``outcome`` name the decision this boundary asks for; empty means
    the original MFP-013 identity-ambiguity decision (the shipped defaults, so
    existing boundaries are unchanged).
    """

    session_id: str
    decision: str
    reason: str
    values: Mapping[str, str]
    verb: str = ""
    outcome: str = ""


@dataclass(frozen=True)
class Decision:
    """One engine decision, receipt-ready (protocol doc sec 1.1 ``engine_calls``).

    ``verdict_ref`` MUST be non-empty and derived from the real decision
    (a stable hash of the payload for the local engine; a real remote verdict
    id for a remote engine). ``cost_tokens``/``cost_usd`` are the actual call
    cost — zero for the deterministic local engine.
    """

    engine: str
    verb: str
    outcome: str
    verdict_ref: str
    lane: str = ""
    model: str = ""
    cost_tokens: int = 0
    cost_usd: float = 0.0

    def to_engine_call(self) -> Dict[str, Any]:
        call: Dict[str, Any] = {
            "engine": str(self.engine),
            "verb": str(self.verb),
            "cost_tokens": int(self.cost_tokens),
            "cost_usd": float(self.cost_usd),
            "verdict_ref": str(self.verdict_ref),
        }
        if self.lane:
            call["lane"] = str(self.lane)
        if self.model:
            call["model"] = str(self.model)
        return call


@dataclass(frozen=True)
class EngineFailure:
    """An engine that could not produce a decision — receipted, never hidden.

    ``verdict_ref`` is intentionally EMPTY: a failure has no verdict and this
    seam never invents one (audit law). ``detail`` names what actually failed.
    """

    engine: str
    verb: str
    detail: str
    lane: str = ""
    model: str = ""

    def to_engine_call(self) -> Dict[str, Any]:
        call: Dict[str, Any] = {
            "engine": str(self.engine),
            "verb": str(self.verb),
            "cost_tokens": 0,
            "cost_usd": 0.0,
            "verdict_ref": "",
            "error": str(self.detail),
            "fallback": FALLBACK_DETERMINISTIC,
        }
        if self.lane:
            call["lane"] = str(self.lane)
        if self.model:
            call["model"] = str(self.model)
        return call


class TypedDecisionEngine(Protocol):
    """The seam contract: ask, get a receipt-ready decision, never block.

    Implementations must be non-blocking or self-timeout (surface a timeout as
    an exception); the boundary never waits on an engine.
    """

    def decide(self, request: DecisionRequest) -> Decision: ...


class LocalJevEngine:
    """The shipped deterministic Jev grading — in-process, wire-free.

    Receipt identity is honest: engine ``jev`` (the configured engine), lane
    ``local``, zero cost, and a ``verdict_ref`` that is the sha256 of the
    canonical decision payload — stable for the same facts, different when the
    graded reason differs, and reproducible from the receipt alone.
    """

    engine = ENGINE_JEV
    lane = LANE_LOCAL

    def decide(self, request: DecisionRequest) -> Decision:
        verb = request.verb or VERB_GRADE_AMBIGUITY
        outcome = request.outcome or OUTCOME_UNSCOPED
        payload = {
            "decision": request.decision,
            "engine": self.engine,
            "lane": self.lane,
            "outcome": outcome,
            "reason": request.reason,
            "session_id": request.session_id,
        }
        canonical = json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        digest = hashlib.sha256(
            f"{VERDICT_REF_VERSION}:{canonical}".encode("utf-8", "replace")
        ).hexdigest()
        return Decision(
            engine=self.engine,
            verb=verb,
            outcome=outcome,
            verdict_ref=f"{VERDICT_REF_VERSION}:{digest[:24]}",
            lane=self.lane,
        )


def safe_decide(
    engine: Any,
    request: DecisionRequest,
    *,
    verb: str,
) -> List[Dict[str, Any]]:
    """Invoke ONE engine decision; NEVER raises; returns receipt-shaped calls.

    Every failure mode — an engine exception, a malformed decision (empty
    ``verdict_ref``, non-numeric cost), a timeout surfaced as an exception —
    becomes an explicit failure record (``error`` + ``fallback`` + EMPTY
    ``verdict_ref``) while the caller keeps the deterministic outcome. This is
    the boundary AC2 is proved at.
    """
    try:
        decision = engine.decide(request)
        call = decision.to_engine_call()
        if not str(call.get("verdict_ref") or "").strip():
            raise ValueError("engine returned an empty verdict_ref")
        return [call]
    except Exception as exc:  # noqa: BLE001 - the boundary is the safety net
        failure = EngineFailure(
            engine=str(getattr(engine, "engine", "") or ENGINE_JEV),
            verb=str(verb),
            detail=f"{type(exc).__name__}: {exc}",
            lane=str(getattr(engine, "lane", "") or ""),
            model=str(getattr(engine, "model", "") or ""),
        )
        return [failure.to_engine_call()]
