"""Record-scale and retention governance (MFP-046) — pure policy, no I/O.

Two-system law: storage of record is DuckBrain. This module owns the POLICY
half only — byte caps, retention classes, revision caps, TTL evaluation,
tombstone vs hard-delete gating, namespace caps and the budget report shape.
It never persists anything and never deletes anything: cap violations refuse
BEFORE any wire I/O, and compaction/TTL produce PROPOSALS and RECEIPTS that
the store (DuckBrain) is the only party able to execute.

Fail-closed law: an unknown retention class, an unknown record kind, a
missing/ambiguous timestamp or an ambiguous policy is a typed refusal
(:class:`Refusal` with a machine-readable ``reason``), never an inferred
default that deletes. Every default here is explicit and documented in
``docs/retention.md``.

Determinism: every function is pure — same inputs, same outputs, no clock
reads (``now`` is a parameter), no randomness, no environment reads.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Dict, List, Optional, Tuple

from .record_contract import RECORD_KINDS, RECORD_MAX_CANONICAL_BYTES

# ---------------------------------------------------------------------------
# reason codes (machine-readable; the human string rides beside them)
# ---------------------------------------------------------------------------

# Pre-wire cap refusals. SIZE_OVER_CAP is the code the controller already
# reports for the canonical record cap; the retention policy is now its
# source so the same refusal carries the same code.
REASON_SIZE_OVER_CAP = "SIZE_OVER_CAP"
REASON_KIND_SIZE_OVER_CAP = "KIND_SIZE_OVER_CAP"
# Retention-class refusals (fail-closed: an unknown class is never mapped to
# a default, and a class never changes silently through update).
REASON_RETENTION_CLASS_UNKNOWN = "RETENTION_CLASS_UNKNOWN"
REASON_RETENTION_CLASS_CHANGE = "RETENTION_CLASS_CHANGE_REFUSED"
# Namespace cap signals (warnings + proposals, never silent deletion).
REASON_NAMESPACE_SOFT_CAP = "NAMESPACE_SOFT_CAP"
REASON_NAMESPACE_HARD_CAP = "NAMESPACE_HARD_CAP"
# Revision-cap compaction.
REASON_COMPACTION_PROPOSAL = "COMPACTION_PROPOSAL"
REASON_REVISION_CAP_PINNED = "REVISION_CAP_PINNED"
# TTL.
REASON_TTL_EXPIRED = "TTL_EXPIRED"
REASON_TTL_RECORD_INVALID = "TTL_RECORD_INVALID"
# Hard delete is owner-policy-gated; the default delete is a tombstone.
REASON_HARD_DELETE_REFUSED = "HARD_DELETE_REFUSED"
REASON_OWNER_POLICY_REQUIRED = "OWNER_POLICY_REQUIRED"
# Budget tool usage validation.
REASON_BUDGET_USAGE_INVALID = "BUDGET_USAGE_INVALID"
REASON_KIND_NOT_IN_ENUM = "KIND_NOT_IN_ENUM"

# The named compaction policy: oldest non-pinned revision first. Compaction
# happens ONLY through this explicit, receipted policy — never as a side
# effect of a write.
COMPACTION_POLICY_REVISION_CAP = "revision-cap:oldest-non-pinned-first"
COMPACTION_POLICY_NAMESPACE = "namespace-compaction:oldest-non-pinned-first"

SECONDS_PER_DAY = 86400

# Plugin defaults (docs/retention.md states the per-class storage cost).
DEFAULT_MAX_REVISIONS_PER_KEY = 5
DEFAULT_NAMESPACE_SOFT_BYTES = 1024 * 1024
DEFAULT_NAMESPACE_HARD_BYTES = 4 * 1024 * 1024

RETENTION_CLASSES: Tuple[str, ...] = ("ephemeral", "working", "durable")


class PolicyError(ValueError):
    """A retention policy that cannot be honoured (fail-closed at build).

    Carries the same machine-readable ``reason`` style as :class:`Refusal`;
    raised only when a policy is CONSTRUCTED with an unknown class or kind —
    an ambiguous policy is never resolved by guessing.
    """

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


# ---------------------------------------------------------------------------
# typed outcomes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Refusal:
    """A typed refusal: machine-readable ``reason`` + human ``detail``.

    ``fields`` carries the machine-readable evidence (caps, sizes, class
    names) so a caller never has to parse the human string.
    """

    reason: str
    detail: str
    fields: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"reason": self.reason, "detail": self.detail, **dict(self.fields)}


@dataclass(frozen=True)
class Proposal:
    """A receipted proposal (compaction / namespace relief).

    A proposal is NEVER an execution: it names the explicit policy that would
    act, the candidates it selected and the reason. The store executes; the
    plugin only proposes and receipts.
    """

    reason: str
    policy: str
    detail: str
    fields: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "reason": self.reason,
            "policy": self.policy,
            "detail": self.detail,
            **dict(self.fields),
        }


@dataclass(frozen=True)
class OwnerApproval:
    """The owner-policy approval signal that unlocks hard delete.

    A TYPED flag with a NAMED source (who/what approved — e.g.
    ``"owner:Bane"`` or a policy document reference), never an env guess.
    ``approved`` without a source is not an approval.
    """

    approved: bool
    source: str
    policy: str = ""

    @property
    def valid(self) -> bool:
        return bool(self.approved) and bool(str(self.source).strip())


# ---------------------------------------------------------------------------
# retention classes and the policy object
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClassPolicy:
    """One retention class: its TTL default and its storage cost (AC8).

    ``ttl_days`` of ``None`` means the class never expires by TTL (the
    ``durable`` class); expiry is still only ever a dry-run plan unless
    deletion is explicitly configured.
    """

    name: str
    ttl_days: Optional[int]
    storage_cost: str


def default_classes() -> Mapping[str, ClassPolicy]:
    """The three retention classes with their plugin defaults."""
    return MappingProxyType(
        {
            "ephemeral": ClassPolicy(
                name="ephemeral",
                ttl_days=7,
                storage_cost=(
                    "short-lived working notes; expected to be compacted or "
                    "tombstoned within days — cheapest class to keep, most "
                    "expensive to hoard"
                ),
            ),
            "working": ClassPolicy(
                name="working",
                ttl_days=90,
                storage_cost=(
                    "active project memory; kept for a quarter, then "
                    "compaction candidates — moderate storage cost"
                ),
            ),
            "durable": ClassPolicy(
                name="durable",
                ttl_days=None,
                storage_cost=(
                    "long-lived facts and decisions; no TTL expiry, pays full "
                    "storage until an explicit, receipted forget — the most "
                    "expensive class to keep"
                ),
            ),
        }
    )


@dataclass(frozen=True)
class ProjectOverride:
    """Per-project overrides of the policy defaults (AC3).

    Only the named fields move; everything else keeps the plugin default.
    Class names in ``ttl_days`` and kind names in ``per_kind_bytes`` are
    validated when the policy is built (:func:`default_policy`) — an unknown
    name is a :class:`PolicyError`, never a silently ignored key.
    """

    per_record_bytes: Optional[int] = None
    max_revisions: Optional[int] = None
    namespace_soft_bytes: Optional[int] = None
    namespace_hard_bytes: Optional[int] = None
    ttl_days: Mapping[str, Optional[int]] = field(default_factory=dict)
    per_kind_bytes: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class EffectivePolicy:
    """The policy as it applies to ONE project (defaults + overrides)."""

    project: str
    per_record_bytes: int
    per_kind_bytes: Mapping[str, int]
    max_revisions: int
    namespace_soft_bytes: int
    namespace_hard_bytes: int
    classes: Mapping[str, ClassPolicy]


@dataclass(frozen=True)
class RetentionPolicy:
    """The record-scale and retention policy (defaults + per-project overrides)."""

    per_record_bytes: int = RECORD_MAX_CANONICAL_BYTES
    per_kind_bytes: Mapping[str, int] = field(default_factory=dict)
    max_revisions: int = DEFAULT_MAX_REVISIONS_PER_KEY
    namespace_soft_bytes: int = DEFAULT_NAMESPACE_SOFT_BYTES
    namespace_hard_bytes: int = DEFAULT_NAMESPACE_HARD_BYTES
    classes: Mapping[str, ClassPolicy] = field(default_factory=default_classes)
    overrides: Mapping[str, ProjectOverride] = field(default_factory=dict)
    owner_approval: Optional[OwnerApproval] = None

    def for_project(self, project: str = "") -> EffectivePolicy:
        """Resolve the effective policy for one project (pure merge)."""
        override = self.overrides.get(str(project or ""))
        classes = dict(self.classes)
        per_kind = dict(self.per_kind_bytes)
        per_record = self.per_record_bytes
        max_revisions = self.max_revisions
        soft = self.namespace_soft_bytes
        hard = self.namespace_hard_bytes
        if override is not None:
            for name, ttl in override.ttl_days.items():
                base = classes[name]  # validated at build: name is known
                classes[name] = ClassPolicy(
                    name=base.name, ttl_days=ttl, storage_cost=base.storage_cost
                )
            per_kind.update(override.per_kind_bytes)
            if override.per_record_bytes is not None:
                per_record = int(override.per_record_bytes)
            if override.max_revisions is not None:
                max_revisions = int(override.max_revisions)
            if override.namespace_soft_bytes is not None:
                soft = int(override.namespace_soft_bytes)
            if override.namespace_hard_bytes is not None:
                hard = int(override.namespace_hard_bytes)
        return EffectivePolicy(
            project=str(project or ""),
            per_record_bytes=int(per_record),
            per_kind_bytes=MappingProxyType(per_kind),
            max_revisions=int(max_revisions),
            namespace_soft_bytes=int(soft),
            namespace_hard_bytes=int(hard),
            classes=MappingProxyType(classes),
        )


def default_policy(
    overrides: Optional[Mapping[str, ProjectOverride]] = None,
    *,
    owner_approval: Optional[OwnerApproval] = None,
) -> RetentionPolicy:
    """Build the default policy, validating every override (fail-closed).

    An override naming an unknown retention class or an unknown record kind
    raises :class:`PolicyError` — an ambiguous policy is refused at build,
    never resolved by inference.
    """
    cleaned: Dict[str, ProjectOverride] = {}
    for project, override in (overrides or {}).items():
        unknown_classes = [n for n in override.ttl_days if n not in RETENTION_CLASSES]
        if unknown_classes:
            raise PolicyError(
                REASON_RETENTION_CLASS_UNKNOWN,
                f"project {project!r} override names unknown retention "
                f"class(es) {unknown_classes} (known: {list(RETENTION_CLASSES)})",
            )
        unknown_kinds = [k for k in override.per_kind_bytes if k not in RECORD_KINDS]
        if unknown_kinds:
            raise PolicyError(
                REASON_KIND_NOT_IN_ENUM,
                f"project {project!r} override names unknown record "
                f"kind(s) {unknown_kinds} (known: {list(RECORD_KINDS)})",
            )
        cleaned[str(project)] = override
    return RetentionPolicy(
        overrides=MappingProxyType(cleaned),
        owner_approval=owner_approval,
    )


# ---------------------------------------------------------------------------
# AC1 — per-record / per-kind byte caps (pre-wire refusal)
# ---------------------------------------------------------------------------


def check_retention_class(
    name: str, policy: RetentionPolicy, project: str = ""
) -> Optional[Refusal]:
    """Refuse an unknown retention class (fail-closed, pre-wire)."""
    effective = policy.for_project(project)
    if name not in effective.classes:
        return Refusal(
            REASON_RETENTION_CLASS_UNKNOWN,
            f"retention class {name!r} is not one of "
            f"{list(effective.classes)} (fail-closed: never mapped to a default)",
            {"retention_class": name, "known": list(effective.classes)},
        )
    return None


def check_record_cap(
    body_bytes: int, kind: str, policy: RetentionPolicy, project: str = ""
) -> Optional[Refusal]:
    """Refuse a record over the per-kind or per-record byte cap (pre-wire).

    The cap is measured on the canonical request bytes (the same measure
    DuckBrain re-checks server-side). Exactly-at-cap is allowed; one byte
    over refuses. The refusal carries the cap and the measured size.
    """
    effective = policy.for_project(project)
    kind_cap = effective.per_kind_bytes.get(kind)
    if kind_cap is not None and body_bytes > kind_cap:
        return Refusal(
            REASON_KIND_SIZE_OVER_CAP,
            f"record of kind {kind!r} is {body_bytes} canonical bytes, "
            f"exceeding the per-kind cap {kind_cap}",
            {"cap": int(kind_cap), "record_bytes": int(body_bytes), "kind": kind},
        )
    if body_bytes > effective.per_record_bytes:
        return Refusal(
            REASON_SIZE_OVER_CAP,
            f"record exceeds the canonical byte cap "
            f"({effective.per_record_bytes} bytes)",
            {
                "cap": int(effective.per_record_bytes),
                "record_bytes": int(body_bytes),
            },
        )
    return None


# ---------------------------------------------------------------------------
# AC3 — a record cannot silently change class through update
# ---------------------------------------------------------------------------


def guard_class_change(current: str, requested: str) -> Optional[Refusal]:
    """Refuse a retention-class change through the update path.

    ``current`` is the class the stored record carries; ``requested`` is what
    the update asked for. Any difference is refused — changing class is a
    deliberate forget + remember (both receipted), never a silent field edit.
    """
    if requested == current:
        return None
    return Refusal(
        REASON_RETENTION_CLASS_CHANGE,
        f"retention class cannot change through update "
        f"({current!r} -> {requested!r}); forget + remember instead "
        f"(both receipted)",
        {"current": current, "requested": requested},
    )


# ---------------------------------------------------------------------------
# AC2 — revision caps and the explicit, receipted compaction policy
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CompactionProposal:
    """The receipted revision-cap compaction proposal (never an execution)."""

    policy: str
    max_revisions: int
    compact: Tuple[int, ...]  # revision numbers selected, oldest first
    kept: Tuple[int, ...]
    warnings: Tuple[Refusal, ...] = ()

    @property
    def reason(self) -> str:
        return REASON_COMPACTION_PROPOSAL

    def to_dict(self) -> Dict[str, Any]:
        return {
            "reason": self.reason,
            "policy": self.policy,
            "max_revisions": self.max_revisions,
            "compact": list(self.compact),
            "kept": list(self.kept),
            "warnings": [w.to_dict() for w in self.warnings],
        }


def select_compaction(
    revisions: Sequence[Mapping[str, Any]],
    max_revisions: int,
    *,
    policy_name: str = COMPACTION_POLICY_REVISION_CAP,
) -> CompactionProposal:
    """Select revisions to compact under the cap: oldest non-pinned first.

    ``revisions`` rows carry ``revision`` (int) and ``pinned`` (bool). Pinned
    revisions are NEVER selected — if the cap cannot be met without touching
    them the proposal says so (``REVISION_CAP_PINNED`` warning) and keeps
    them. An empty ``compact`` list means nothing may be compacted; nothing
    here deletes.
    """
    rows = sorted(
        (
            (int(row["revision"]), bool(row.get("pinned")))
            for row in revisions
            if isinstance(row, Mapping) and isinstance(row.get("revision"), int)
        ),
        key=lambda item: item[0],
    )
    over = len(rows) - int(max_revisions)
    compact: List[int] = []
    if over > 0:
        for revision, pinned in rows:
            if over <= 0:
                break
            if pinned:
                continue
            compact.append(revision)
            over -= 1
    compacted = set(compact)
    kept = tuple(revision for revision, _pinned in rows if revision not in compacted)
    warnings: List[Refusal] = []
    if over > 0:
        warnings.append(
            Refusal(
                REASON_REVISION_CAP_PINNED,
                f"revision cap {max_revisions} cannot be met: {over} "
                f"over-cap revision(s) are pinned and pinned revisions are "
                f"never compacted",
                {"max_revisions": int(max_revisions), "unresolved": over},
            )
        )
    return CompactionProposal(
        policy=policy_name,
        max_revisions=int(max_revisions),
        compact=tuple(compact),
        kept=kept,
        warnings=tuple(warnings),
    )


# ---------------------------------------------------------------------------
# AC4 / AC5 — TTL as a dry-run plan; tombstone default; owner-gated hard delete
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TtlAction:
    """One planned TTL action with its receipt (record, class, policy)."""

    record_id: str
    retention_class: str
    action: str  # "tombstone" | "hard_delete"
    receipt: Mapping[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "record_id": self.record_id,
            "retention_class": self.retention_class,
            "action": self.action,
            "receipt": dict(self.receipt),
        }


@dataclass(frozen=True)
class TtlPlan:
    """The TTL evaluation result. ``dry_run`` is the default; a dry run
    plans and receipts but deletes NOTHING (``deletions`` is 0)."""

    dry_run: bool
    policy: str
    actions: Tuple[TtlAction, ...]
    refused: Tuple[Refusal, ...]

    @property
    def deletions(self) -> int:
        """Rows actually deleted by this plan. A dry run deletes nothing;
        the plugin never deletes at all — an enforced plan is a receipt set
        for the store to execute."""
        return 0 if self.dry_run else len(self.actions)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "policy": self.policy,
            "deletions": self.deletions,
            "actions": [a.to_dict() for a in self.actions],
            "refused": [r.to_dict() for r in self.refused],
        }


def guard_hard_delete(owner_approval: Optional[OwnerApproval]) -> Optional[Refusal]:
    """Refuse a hard delete without a valid owner-policy approval (AC5)."""
    if owner_approval is not None and owner_approval.valid:
        return None
    return Refusal(
        REASON_HARD_DELETE_REFUSED,
        "hard delete requires explicit owner policy approval (a typed "
        "OwnerApproval with a named source); the default delete is a "
        "tombstone",
        {"requires": REASON_OWNER_POLICY_REQUIRED},
    )


def plan_ttl(
    records: Sequence[Mapping[str, Any]],
    now: float,
    policy: RetentionPolicy,
    project: str = "",
    *,
    enforce: bool = False,
    hard_delete: bool = False,
    owner_approval: Optional[OwnerApproval] = None,
) -> TtlPlan:
    """Evaluate TTLs as a PLAN — dry run by default (AC4).

    ``records`` rows carry ``record_id``, ``retention_class`` and
    ``updated_at`` (epoch seconds). A row missing any of them, or naming an
    unknown class, is REFUSED (fail-closed — age and class are never
    guessed). Expired rows plan a tombstone (the default delete, AC5);
    ``hard_delete=True`` is honoured only with a valid
    :class:`OwnerApproval`, otherwise each affected row is refused
    ``HARD_DELETE_REFUSED`` and falls back to the tombstone plan. With
    ``enforce=False`` (the default) the plan is a dry run: receipts are
    produced and ZERO deletions happen.
    """
    effective = policy.for_project(project)
    approval = owner_approval or policy.owner_approval
    hard_refusal = guard_hard_delete(approval) if hard_delete else None
    actions: List[TtlAction] = []
    refused: List[Refusal] = []
    for index, row in enumerate(records):
        record_id = row.get("record_id") if isinstance(row, Mapping) else None
        retention_class = (
            row.get("retention_class") if isinstance(row, Mapping) else None
        )
        updated_at = row.get("updated_at") if isinstance(row, Mapping) else None
        if (
            not isinstance(record_id, str)
            or not record_id.strip()
            or not isinstance(retention_class, str)
            or not isinstance(updated_at, (int, float))
            or isinstance(updated_at, bool)
        ):
            refused.append(
                Refusal(
                    REASON_TTL_RECORD_INVALID,
                    f"records[{index}] must carry record_id, retention_class "
                    f"and a numeric updated_at (age is never guessed)",
                    {"index": index},
                )
            )
            continue
        class_policy = effective.classes.get(retention_class)
        if class_policy is None:
            refused.append(
                Refusal(
                    REASON_RETENTION_CLASS_UNKNOWN,
                    f"record {record_id!r} names unknown retention class "
                    f"{retention_class!r} — refused (fail-closed: an unknown "
                    f"class never inherits a TTL that deletes)",
                    {"record_id": record_id, "retention_class": retention_class},
                )
            )
            continue
        if class_policy.ttl_days is None:
            continue  # durable: no TTL expiry
        expires_at = float(updated_at) + class_policy.ttl_days * SECONDS_PER_DAY
        if float(now) < expires_at:
            continue
        action = "tombstone"
        if hard_delete:
            if hard_refusal is not None:
                refused.append(
                    Refusal(
                        hard_refusal.reason,
                        f"record {record_id!r}: {hard_refusal.detail}",
                        {**dict(hard_refusal.fields), "record_id": record_id},
                    )
                )
            else:
                action = "hard_delete"
        receipt = {
            "receipt": "ttl",
            "record_id": record_id,
            "namespace": effective.project or str(project or ""),
            "retention_class": retention_class,
            "policy": f"ttl:{retention_class}",
            "action": action,
            "reason": REASON_TTL_EXPIRED,
            "expires_at": expires_at,
            "dry_run": not enforce,
        }
        actions.append(
            TtlAction(
                record_id=record_id,
                retention_class=retention_class,
                action=action,
                receipt=MappingProxyType(receipt),
            )
        )
    return TtlPlan(
        dry_run=not enforce,
        policy="ttl:class-defaults",
        actions=tuple(actions),
        refused=tuple(refused),
    )


# ---------------------------------------------------------------------------
# AC6 — namespace soft/hard caps: warning + compaction proposal, never deletion
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NamespaceVerdict:
    """The namespace-cap evaluation: status + warning + compaction proposal.

    ``status`` is ``ok`` | ``warning`` (soft cap reached) | ``refused`` (hard
    cap reached — new writes refuse). Both non-ok states carry a warning AND
    a compaction proposal; neither ever deletes anything silently.
    """

    namespace: str
    used_bytes: int
    soft_bytes: int
    hard_bytes: int
    status: str
    warning: Optional[Refusal]
    proposal: Optional[Proposal]

    @property
    def writes_allowed(self) -> bool:
        return self.status != "refused"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "namespace": self.namespace,
            "used_bytes": self.used_bytes,
            "soft_bytes": self.soft_bytes,
            "hard_bytes": self.hard_bytes,
            "status": self.status,
            "writes_allowed": self.writes_allowed,
            "warning": self.warning.to_dict() if self.warning else None,
            "proposal": self.proposal.to_dict() if self.proposal else None,
        }


def evaluate_namespace_usage(
    namespace: str,
    used_bytes: int,
    policy: RetentionPolicy,
    project: str = "",
) -> NamespaceVerdict:
    """Grade namespace usage against the soft/hard caps (AC6).

    Boundaries are inclusive: usage exactly AT the soft cap warns, exactly AT
    the hard cap refuses new writes. Both edges emit a warning and a
    compaction proposal naming the explicit policy; silent deletion is never
    an outcome.
    """
    effective = policy.for_project(project or namespace)
    used = int(used_bytes)
    soft = int(effective.namespace_soft_bytes)
    hard = int(effective.namespace_hard_bytes)
    if used < soft:
        return NamespaceVerdict(
            namespace=namespace,
            used_bytes=used,
            soft_bytes=soft,
            hard_bytes=hard,
            status="ok",
            warning=None,
            proposal=None,
        )
    reason = REASON_NAMESPACE_HARD_CAP if used >= hard else REASON_NAMESPACE_SOFT_CAP
    status = "refused" if used >= hard else "warning"
    warning = Refusal(
        reason,
        (
            f"namespace {namespace!r} uses {used} bytes "
            f"({'>= hard cap' if status == 'refused' else '>= soft cap'} "
            f"{hard if status == 'refused' else soft}); "
            f"{'new writes refuse' if status == 'refused' else 'writes continue'} "
            f"— compaction proposed, nothing is deleted silently"
        ),
        {"used_bytes": used, "soft_bytes": soft, "hard_bytes": hard},
    )
    proposal = Proposal(
        reason=reason,
        policy=COMPACTION_POLICY_NAMESPACE,
        detail=(
            f"compact namespace {namespace!r} under policy "
            f"{COMPACTION_POLICY_NAMESPACE!r}: oldest non-pinned revisions "
            f"first, tombstoned rows before live ones; execution is the "
            f"store's, receipted — the plugin never deletes"
        ),
        fields={
            "namespace": namespace,
            "used_bytes": used,
            "soft_bytes": soft,
            "hard_bytes": hard,
        },
    )
    return NamespaceVerdict(
        namespace=namespace,
        used_bytes=used,
        soft_bytes=soft,
        hard_bytes=hard,
        status=status,
        warning=warning,
        proposal=proposal,
    )


# ---------------------------------------------------------------------------
# AC7 — the budget report shape (read-only; usage is caller-supplied)
# ---------------------------------------------------------------------------


USAGE_KEYS: Tuple[str, ...] = ("record_bytes", "project_bytes", "kind_bytes")


def validate_usage(usage: Any) -> Optional[Refusal]:
    """Validate a caller-supplied usage mapping for the budget report.

    Fail-closed: a non-mapping, an unknown key, a negative/non-integer byte
    count or an unknown record kind is a typed refusal — a typo'd usage
    figure silently ignored would misreport the remaining budget.
    """
    if not isinstance(usage, Mapping):
        return Refusal(
            REASON_BUDGET_USAGE_INVALID,
            f"usage must be a mapping with keys {list(USAGE_KEYS)}, got "
            f"{type(usage).__name__}",
            {"usage_type": type(usage).__name__},
        )
    unknown = [key for key in usage if key not in USAGE_KEYS]
    if unknown:
        return Refusal(
            REASON_BUDGET_USAGE_INVALID,
            f"usage names unknown key(s) {unknown} (known: {list(USAGE_KEYS)})",
            {"unknown": [str(key) for key in unknown]},
        )
    for key in ("record_bytes", "project_bytes"):
        value = usage.get(key)
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 0
        ):
            return Refusal(
                REASON_BUDGET_USAGE_INVALID,
                f"usage.{key} must be a non-negative integer, got {value!r}",
                {"field": key},
            )
    kind_bytes = usage.get("kind_bytes")
    if kind_bytes is not None:
        if not isinstance(kind_bytes, Mapping):
            return Refusal(
                REASON_BUDGET_USAGE_INVALID,
                "usage.kind_bytes must be a mapping of record kind to bytes",
                {"field": "kind_bytes"},
            )
        for kind, value in kind_bytes.items():
            if kind not in RECORD_KINDS:
                return Refusal(
                    REASON_KIND_NOT_IN_ENUM,
                    f"usage.kind_bytes names unknown record kind {kind!r} "
                    f"(known: {list(RECORD_KINDS)})",
                    {"kind": str(kind)},
                )
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                return Refusal(
                    REASON_BUDGET_USAGE_INVALID,
                    f"usage.kind_bytes[{kind!r}] must be a non-negative "
                    f"integer, got {value!r}",
                    {"field": f"kind_bytes.{kind}"},
                )
    return None


USAGE_SOURCE_NONE = "none"
USAGE_SOURCE_CALLER = "caller-supplied"

# Why an unmeasured report says "none": the plugin holds no counter (two-system
# law — DuckBrain owns storage), and DuckBrain's fabric API serves no
# per-namespace byte usage for a caller to read (mounts/records/receipts/
# binding/scoped-records carry records and a receipt ledger, never byte
# totals; GET /api/memories returns records, not sizes). Absence of a source is
# stated, never papered over with a measured-looking zero (MFP-055).
USAGE_SOURCE_NONE_DETAIL = (
    "no usage counter is available: storage belongs to DuckBrain (two-system "
    "law) and its fabric API exposes no per-namespace byte usage, so used_bytes "
    "and remaining_bytes are null — unmeasured, not zero. A real source needs a "
    "server-side usage field (owner work in DuckBrain)."
)
USAGE_SOURCE_CALLER_DETAIL = (
    "the caller supplied the counts; the plugin stores nothing, so it can echo "
    "them but cannot verify them"
)


def _usage_bytes(container: Mapping[str, Any], key: str) -> Optional[int]:
    """A supplied byte count, or None when the caller did not supply one.

    ``0`` supplied by the caller stays ``0`` (a measured empty), while an
    omitted key stays ``None`` (unmeasured). The two are different facts and
    the report must not collapse them.
    """
    value = container.get(key)
    if value is None:
        return None
    return int(value)


def _usage_measured(usage: Mapping[str, Any]) -> bool:
    """True only when the caller supplied at least one actual count.

    An empty mapping, or one whose every key is ``None``, measured nothing;
    calling that ``caller-supplied`` would let an all-null report claim a
    source it does not have (MFP-055: unmeasured is not a measurement).
    """
    if _usage_bytes(usage, "record_bytes") is not None:
        return True
    if _usage_bytes(usage, "project_bytes") is not None:
        return True
    kind_usage = usage.get("kind_bytes") or {}
    return any(_usage_bytes(kind_usage, kind) is not None for kind in kind_usage)


def budget_report(
    policy: RetentionPolicy,
    project: str = "",
    usage: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """The remaining-budget report: per-record, per-kind, per-project.

    The plugin stores nothing (two-system law), so ``usage`` must be supplied
    by the caller (``record_bytes``, ``kind_bytes`` per kind, ``project_bytes``).
    Without it the caps are reported with ``usage_source: "none"``,
    ``measured: false`` and ``used_bytes``/``remaining_bytes`` as ``null``:
    unmeasured is not the same fact as zero-used, and this report never invents
    the latter. ``usage_source_detail`` states why no source is available.
    Supplied counts are echoed as given; a key the caller omitted stays ``null``
    rather than defaulting to zero.
    """
    effective = policy.for_project(project)
    usage = usage or {}
    measured = _usage_measured(usage)
    record_used = _usage_bytes(usage, "record_bytes")
    kind_usage = usage.get("kind_bytes") or {}
    project_used = _usage_bytes(usage, "project_bytes")

    per_kind: Dict[str, Any] = {}
    for kind in RECORD_KINDS:
        cap = effective.per_kind_bytes.get(kind)
        used = _usage_bytes(kind_usage, kind)
        per_kind[kind] = {
            "cap_bytes": cap,
            "used_bytes": used,
            "remaining_bytes": (
                max(0, int(cap) - used)
                if cap is not None and used is not None
                else None
            ),
        }
    return {
        "project": effective.project or None,
        "usage_source": USAGE_SOURCE_CALLER if measured else USAGE_SOURCE_NONE,
        "usage_source_detail": (
            USAGE_SOURCE_CALLER_DETAIL if measured else USAGE_SOURCE_NONE_DETAIL
        ),
        "measured": measured,
        "per_record": {
            "cap_bytes": effective.per_record_bytes,
            "used_bytes": record_used,
            "remaining_bytes": (
                max(0, effective.per_record_bytes - record_used)
                if record_used is not None
                else None
            ),
        },
        "per_kind": per_kind,
        "per_project": {
            "soft_bytes": effective.namespace_soft_bytes,
            "hard_bytes": effective.namespace_hard_bytes,
            "used_bytes": project_used,
            "remaining_soft_bytes": (
                max(0, effective.namespace_soft_bytes - project_used)
                if project_used is not None
                else None
            ),
            "remaining_hard_bytes": (
                max(0, effective.namespace_hard_bytes - project_used)
                if project_used is not None
                else None
            ),
        },
        "max_revisions_per_key": effective.max_revisions,
        "classes": {
            name: {
                "ttl_days": class_policy.ttl_days,
                "storage_cost": class_policy.storage_cost,
            }
            for name, class_policy in effective.classes.items()
        },
    }
