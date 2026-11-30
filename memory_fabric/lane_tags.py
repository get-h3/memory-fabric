"""Scheduler-lane wake tagging — pure seam for the spawn hook (MFP-020).

A scheduler-spawned lane session (a gateway prompt session, ``command=''``)
starts with no relayed session tags. Under the fail-closed identity law that
means it grades unscoped: no mounts, no system base, quarantined writes — a
lane wake with zero memory. The fix belongs on the spawn side (the schedulerd
hook lives in the scheduler repo); THIS module is the plugin-side seam that
hook calls: turn the lane's project row into the wake tag set, and turn that
tag set into the additive binding row the hook appends through the existing
binding path.

THE LAW THIS MODULE ENCODES (fail-closed, tags are never inferred):

* **No project anchor ⇒ no tags.** A row with no project name produces ``{}``
  — not a partial set, not a guess. Untagged means unscoped, and an unscoped
  wake mounts nothing.
* **Nothing is mined from other fields.** Lane names, workdir/path, namespace,
  model names, ids and kinds are NEVER parsed into a project, a mode or a
  grade. Only the fields named below are read; every other field is ignored.
* **Ambiguity is refused.** Two aliases disagreeing, a container naming more
  than one value, a mapping-valued field, or an identity grade outside the
  controller's grade vocabulary raises :class:`LaneTagError`. The seam never
  picks one, never defaults, never coerces.
* **Missing stays missing.** No mode field ⇒ no ``mode`` tag (the lane name is
  not a mode). No grade field and no grade-valued priority ⇒ no ``grade`` tag,
  so the real identity law keeps the wake unscoped rather than the seam
  inventing a gradeable value.

FIELD MAP (the only reads this module performs):

===============  ==================  =======================================
tag              row fields          notes
===============  ==================  =======================================
``project``      ``project``/``name``  carried verbatim, stripped
``mode``         ``mode``/``lane_kind``  carried verbatim (foreman/worker/
                                       sync/pm families and siblings)
``grade``        ``grade``, then      must be ``declared``/``verified``; a
                 ``priority``        numeric priority is dispatch ordering
                                     and is never converted into a grade
===============  ==================  =======================================

The grade vocabulary is imported from :mod:`memory_fabric.controller` so there
is one source of truth (``declared``/``verified`` are the only grades the
identity law scopes on); a locally re-typed copy would drift.

TWO-SYSTEM LAW: this module is layer logic only. It performs no storage call,
no wire I/O, no filesystem access, keeps no module-level state and logs
nothing; both functions are pure functions of their arguments and return fresh
objects. DuckBrain owns rows — the scheduler hook owns the append, the plugin
owns only what the payload says.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from .controller import GRADE_DECLARED, GRADE_VERIFIED

#: Default ``source`` stamped on a scheduler-lane wake binding row.
SOURCE_SCHEDULER_LANE_WAKE = "scheduler-lane-wake"

#: The closed wake tag vocabulary (project, mode, grade) — nothing else rides.
TAG_PROJECT = "project"
TAG_MODE = "mode"
TAG_GRADE = "grade"
WAKE_TAG_KEYS = (TAG_PROJECT, TAG_MODE, TAG_GRADE)

#: The identity grades the controller's law scopes on (imported, not re-typed).
GRADE_VALUES = (GRADE_DECLARED, GRADE_VERIFIED)

# Row fields, by alias. Everything not listed here is ignored, never guessed.
_PROJECT_FIELDS = ("project", "name")
_MODE_FIELDS = ("mode", "lane_kind")
_GRADE_FIELD = "grade"
_PRIORITY_FIELD = "priority"


class LaneTagError(ValueError):
    """A lane row cannot be turned into tags without guessing (fail-closed).

    Raised for a malformed row (not a mapping), conflicting aliases, an
    ambiguous container value, a mapping-valued identity field, and an
    identity grade outside :data:`GRADE_VALUES`. The caller (the scheduler's
    spawn hook) is expected to treat it as "this wake stays untagged": it must
    never catch it and substitute a guessed project, mode or grade.
    """


def derive_lane_tags(project_row: Mapping) -> Dict[str, str]:
    """Derive the wake tag set (project, mode, grade) from a lane project row.

    Returns only the keys the row actually declares, always including
    ``project`` (its anchor) or nothing at all: a row without a project name
    yields ``{}`` — the fail-closed, untagged-unscoped result — and no further
    field is consulted, so no partial set can ever look mountable. ``mode``
    and ``grade`` are omitted when absent; an omitted grade keeps the wake
    unscoped under the identity law instead of defaulting to something
    guessable. Conflicts and malformed/ambiguous values raise
    :class:`LaneTagError`.
    """
    row = _row_mapping(project_row)

    project = _declared_text(row, _PROJECT_FIELDS, TAG_PROJECT)
    if project is None:
        return {}

    tags: Dict[str, str] = {TAG_PROJECT: project}
    mode = _declared_text(row, _MODE_FIELDS, TAG_MODE)
    if mode is not None:
        tags[TAG_MODE] = mode
    grade = _grade_tag(row)
    if grade is not None:
        tags[TAG_GRADE] = grade
    return tags


def binding_row_payload(
    tags: Any,
    session_id: Any,
    source: Any = SOURCE_SCHEDULER_LANE_WAKE,
) -> Dict[str, Any]:
    """Shape the additive binding row for a lane wake, or ``{}`` when refused.

    ``{}`` means "append nothing": the tag set is not a complete wake identity
    (no project anchor or no grade), or there is no session identity to bind.
    A refused payload therefore cannot carry a project tag at any depth, so
    nothing downstream can mount from it. Unknown tag keys are dropped, never
    forwarded; the returned ``tags`` mapping and payload are fresh copies. A
    supplied grade outside :data:`GRADE_VALUES` raises :class:`LaneTagError`
    (refused, never re-graded), and a blank/non-string ``source`` falls back
    to :data:`SOURCE_SCHEDULER_LANE_WAKE` so a row never carries an empty
    provenance stamp.
    """
    normalized = _normalized_tags(tags)
    if TAG_PROJECT not in normalized or TAG_GRADE not in normalized:
        return {}

    identity = _session_text(session_id)
    if identity is None:
        return {}

    return {
        "session_id": identity,
        "source": _source_text(source),
        "tags": normalized,
    }


# ---------------------------------------------------------------------------
# normalization helpers (pure; the only place a value is read)
# ---------------------------------------------------------------------------


def _row_mapping(project_row: Any) -> Mapping:
    """The lane row, or :class:`LaneTagError` for a non-mapping shape."""
    if not isinstance(project_row, Mapping):
        raise LaneTagError(
            "lane project row is malformed: not a mapping "
            f"(got {type(project_row).__name__}; fail-closed)"
        )
    return project_row


def _declared_text(row: Mapping, names: tuple, label: str) -> Optional[str]:
    """Resolve one logical field across its aliases to a single value.

    ``None`` when no alias names a value. Aliases naming DIFFERENT values are
    a conflict (:class:`LaneTagError`) — the seam refuses rather than picking.
    """
    found = []
    for name in names:
        if name not in row:
            continue
        value = _scalar_text(row[name], f"{label} field {name!r}")
        if value is not None:
            found.append(value)
    distinct = sorted(set(found))
    if len(distinct) > 1:
        raise LaneTagError(
            f"conflicting {label} fields {names!r}: {len(distinct)} distinct "
            f"values {distinct!r} (fail-closed: refusing to pick one)"
        )
    return distinct[0] if distinct else None


def _scalar_text(raw: Any, what: str) -> Optional[str]:
    """One stripped non-empty string, or ``None`` for an absent value.

    A container with exactly one distinct value is that value; more than one
    is ambiguous (:class:`LaneTagError`). A mapping value, or a non-string
    scalar, is malformed — identity fields are strings — and refused too.
    """
    if raw is None:
        return None
    if isinstance(raw, (list, tuple, set, frozenset)):
        distinct = sorted(
            {
                str(item).strip()
                for item in raw
                if item is not None and str(item).strip()
            }
        )
        if len(distinct) > 1:
            raise LaneTagError(
                f"ambiguous {what}: {len(distinct)} distinct values "
                f"(fail-closed: refusing to pick one)"
            )
        return distinct[0] if distinct else None
    if isinstance(raw, Mapping):
        raise LaneTagError(f"malformed {what}: mapping value (fail-closed)")
    if not isinstance(raw, str):
        raise LaneTagError(
            f"malformed {what}: {type(raw).__name__} value {raw!r} "
            "(identity fields are strings; fail-closed)"
        )
    text = raw.strip()
    return text or None


def _grade_tag(row: Mapping) -> Optional[str]:
    """The identity grade, from the explicit ``grade`` field, else a grade-
    valued ``priority`` string.

    A numeric (or otherwise non-grade) priority is dispatch ordering, not an
    identity: it is ignored rather than converted, so an ungraded row keeps
    the wake unscoped. Disagreement between the two raises; an explicit grade
    outside :data:`GRADE_VALUES` raises.
    """
    explicit = _declared_text(row, (_GRADE_FIELD,), TAG_GRADE)
    priority = row.get(_PRIORITY_FIELD)
    priority_grade = None
    if isinstance(priority, str) and priority.strip() in GRADE_VALUES:
        priority_grade = priority.strip()

    if (
        explicit is not None
        and priority_grade is not None
        and explicit != priority_grade
    ):
        raise LaneTagError(
            f"conflicting identity grade: {_GRADE_FIELD}={explicit!r} but "
            f"{_PRIORITY_FIELD}={priority_grade!r} "
            "(fail-closed: refusing to pick one)"
        )

    grade = explicit if explicit is not None else priority_grade
    if grade is None:
        return None
    _require_grade(grade)
    return grade


def _require_grade(value: str) -> None:
    """Refuse a grade the controller's identity law would not scope on."""
    if value not in GRADE_VALUES:
        raise LaneTagError(
            f"identity grade {value!r} is not {GRADE_DECLARED!r} or "
            f"{GRADE_VERIFIED!r} — refusing to grade a lane wake on an "
            "unknown identity level (fail-closed)"
        )


def _normalized_tags(tags: Any) -> Dict[str, str]:
    """The wake tag vocabulary carried by ``tags``; unknown keys dropped.

    ``None`` means "no tags" and normalizes to ``{}`` (no payload). A
    non-mapping is malformed and raises.
    """
    if tags is None:
        return {}
    if not isinstance(tags, Mapping):
        raise LaneTagError("wake tags are malformed: not a mapping (fail-closed)")
    normalized: Dict[str, str] = {}
    for name in WAKE_TAG_KEYS:
        if name not in tags:
            continue
        value = _scalar_text(tags[name], f"tag {name!r}")
        if value is None:
            continue
        if name == TAG_GRADE:
            _require_grade(value)
        normalized[name] = value
    return normalized


def _session_text(session_id: Any) -> Optional[str]:
    """The session identity to bind, or ``None`` when there is none."""
    if not isinstance(session_id, str):
        return None
    text = session_id.strip()
    return text or None


def _source_text(source: Any) -> str:
    """The provenance stamp: the caller's non-blank string, else the default."""
    if isinstance(source, str) and source.strip():
        return source.strip()
    return SOURCE_SCHEDULER_LANE_WAKE
