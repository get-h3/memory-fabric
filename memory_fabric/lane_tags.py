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
* **Missing stays missing.** No mode field ⇒ no ``mode`` tag; no grade field
  and no grade-valued priority ⇒ no ``grade`` tag, so the real identity law
  keeps the wake unscoped rather than the seam inventing a gradeable value.
* **Declarations are declared.** Additional namespaces to declare (MFP-019)
  are read ONLY from the row's explicit namespace fields — no path, lane
  name, singular ``namespace`` field, layer config or prompt is ever mined
  into a declaration. The wake emits the controller's ``declared_projects``
  tag (plugin declaration shape: namespaces joined by comma) and the value is
  validated against the controller's own declaration grammar, so it grades
  SCOPED and fans out exactly as a session-side declaration would. Blank
  entries, path-shaped namespaces, non-string items, mappings and
  contradictory fields are REFUSED, not trimmed.

FIELD MAP (the only reads this module performs):

===================  ========================  =================================
tag                  row fields                notes
===================  ========================  =================================
``project``          ``project``/``name``      carried verbatim, stripped
``mode``             ``mode``/``lane_kind``    carried verbatim (foreman/worker/
                                               sync/pm families and siblings)
``grade``            ``grade``, then           must be ``declared``/``verified``;
                     ``priority``              a numeric priority is dispatch
                                               ordering and never a grade
``declared_          ``declared_projects``/    additional namespaces, joined by
projects``           ``declared_namespaces``/  comma; validated against the
                     ``namespaces``            controller's declaration grammar
===================  ========================  =================================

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

from typing import Any, Dict, List, Mapping, Optional, Tuple

from .controller import (
    GRADE_DECLARED,
    GRADE_VERIFIED,
    parse_declared_namespaces,
)

#: Default ``source`` stamped on a scheduler-lane wake binding row.
SOURCE_SCHEDULER_LANE_WAKE = "scheduler-lane-wake"

#: The closed wake tag vocabulary (project, mode, grade, declared_projects) —
#: nothing else rides.
TAG_PROJECT = "project"
TAG_MODE = "mode"
TAG_GRADE = "grade"
#: The plugin declaration shape (MFP-019): the controller's explicit
#: ``declared_projects`` spelling, its accepted sources being the members of
#: ``memory_fabric.controller.DECLARATION_TAGS``. The wake emits THAT key;
#: the bare ``projects`` alias is a session-side spelling and is never
#: minted from a row field.
TAG_DECLARED_PROJECTS = "declared_projects"
WAKE_TAG_KEYS = (TAG_PROJECT, TAG_MODE, TAG_GRADE, TAG_DECLARED_PROJECTS)

#: The identity grades the controller's law scopes on (imported, not re-typed).
GRADE_VALUES = (GRADE_DECLARED, GRADE_VERIFIED)

# Row fields, by alias. Everything not listed here is ignored, never guessed.
_PROJECT_FIELDS = ("project", "name")
_MODE_FIELDS = ("mode", "lane_kind")
_GRADE_FIELD = "grade"
_PRIORITY_FIELD = "priority"

#: Row fields that name ADDITIONAL namespaces the wake must declare. The
#: singular ``namespace``/``namespace_id`` fields are the row's OWN project
#: namespace and are NEVER read for the declaration; every other field is
#: ignored, so nothing is inferred from paths, lane names, models or hints.
_DECLARED_NAMESPACES_FIELDS = (
    "declared_projects",
    "declared_namespaces",
    "namespaces",
)


class LaneTagError(ValueError):
    """A lane row cannot be turned into tags without guessing (fail-closed).

    Raised for a malformed row (not a mapping), conflicting aliases, an
    ambiguous container value, a mapping-valued identity field, an
    identity grade outside :data:`GRADE_VALUES`, and a malformed or
    contradictory additional-namespace declaration (blank/path-shaped
    namespaces, non-string items, mappings). The caller (the scheduler's
    spawn hook) is expected to treat it as "this wake stays untagged": it
    must never catch it and substitute a guessed project, mode, grade or
    declaration.
    """


def derive_lane_tags(project_row: Mapping) -> Dict[str, str]:
    """Derive the wake tag set from a lane project row.

    Returns only the keys the row actually declares, always including
    ``project`` (its anchor) or nothing at all: a row without a project name
    yields ``{}`` — the fail-closed, untagged-unscoped result — and no further
    field is consulted, so no partial set can ever look mountable. ``mode``
    and ``grade`` are omitted when absent; an omitted grade keeps the wake
    unscoped under the identity law instead of defaulting to something
    guessable. ``declared_projects`` (the plugin declaration shape, MFP-019)
    is minted ONLY from the row's explicit additional-namespace fields
    (:data:`_DECLARED_NAMESPACES_FIELDS`) as a namespace list joined by a
    comma — a value that round-trips through the controller's
    ``grade_session_tags``/``grade_namespace_scope`` without refusal. A blank
    scalar field is missing (no declaration); a value with a blank entry, a
    path-shaped namespace or any malformed shape raises
    :class:`LaneTagError` (refused, never trimmed into a guess).
    Conflicts and malformed/ambiguous values raise :class:`LaneTagError`.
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
    declared = _declared_namespaces_tag(row)
    if declared is not None:
        tags[TAG_DECLARED_PROJECTS] = declared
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


def _declared_namespaces_tag(row: Mapping) -> Optional[str]:
    """The comma-joined ``declared_projects`` value for the wake, or ``None``.

    Read ONLY from :data:`_DECLARED_NAMESPACES_FIELDS`; those fields disagree
    ⟹ refuse (:class:`LaneTagError`), never pick. Each value must be either a
    real namespace list (strings; order preserved, first occurrence wins) or a
    joined string shape the controller's own parser accepts — one source of
    truth even for validation: a value ``parse_declared_namespaces`` refuses
    is refused here too. The joined value is therefore guaranteed to
    round-trip through ``grade_session_tags``/``grade_namespace_scope``
    without refusal.
    """
    candidates: List[Tuple[str, ...]] = []
    for field in _DECLARED_NAMESPACES_FIELDS:
        if field not in row:
            continue
        names = _namespace_declaration(row[field], field)
        if names is not None:
            candidates.append(names)

    distinct = sorted(set(candidates))
    if len(distinct) > 1:
        raise LaneTagError(
            f"conflicting declared-projects fields {_DECLARED_NAMESPACES_FIELDS!r}: "
            f"{len(distinct)} distinct namespaces {distinct!r} "
            "(fail-closed: refusing to pick one)"
        )
    return ",".join(distinct[0]) if distinct else None


def _namespace_declaration(raw: Any, field: str) -> Optional[Tuple[str, ...]]:
    """One alias's declared namespaces, or ``None`` when it names none.

    A blank scalar field is missing (mirrors the identity fields: missing
    stays missing). A joined string is validated by the controller's parser —
    an empty entry or a path/NUL/brace character is refused. A container
    enumerates namespaces: items must be non-blank path-free strings (a blank
    entry is not trimmed into absence — a hole is a refusal), non-string
    items and mappings are refused, an empty container names nothing.
    """
    what = f"declared-projects field {field!r}"
    if raw is None:
        return None
    if isinstance(raw, Mapping):
        raise LaneTagError(f"malformed {what}: mapping value (fail-closed)")
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        names = parse_declared_namespaces(text)
        if names is None:
            raise LaneTagError(
                f"malformed {what}: value {text!r} is not a namespace list "
                "joined by ',' or '+' (fail-closed)"
            )
        return names
    if isinstance(raw, (list, tuple, set, frozenset)):
        items = sorted(raw, key=str) if isinstance(raw, (set, frozenset)) else raw
        ordered: List[str] = []
        for item in items:
            if not isinstance(item, str):
                raise LaneTagError(
                    f"malformed {what}: {type(item).__name__} namespace "
                    f"{item!r} (namespaces are strings; fail-closed)"
                )
            token = item.strip()
            if not token:
                raise LaneTagError(
                    f"malformed {what}: blank namespace entry (fail-closed)"
                )
            if "/" in token or "\x00" in token or "{" in token or "}" in token:
                raise LaneTagError(
                    f"malformed {what}: namespace {token!r} is not a "
                    "path-free token (fail-closed)"
                )
            if token not in ordered:
                ordered.append(token)
        return tuple(ordered) if ordered else None
    raise LaneTagError(
        f"malformed {what}: {type(raw).__name__} value {raw!r} "
        "(a declaration is a namespace list joined by ',' or '+' or a real "
        "namespace list; fail-closed)"
    )


def _normalized_tags(tags: Any) -> Dict[str, str]:
    """The wake tag vocabulary carried by ``tags``; unknown keys dropped.

    ``None`` means "no tags" and normalizes to ``{}`` (no payload). A
    non-mapping is malformed and raises. A ``declared_projects`` value must
    be a declaration shape the controller's own parser accepts (fail-closed:
    the payload may never ride into a binding row something the grader would
    refuse as malformed).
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
        if name == TAG_DECLARED_PROJECTS and parse_declared_namespaces(value) is None:
            raise LaneTagError(
                f"malformed tag {name!r}: value {value!r} is not a namespace "
                "list joined by ',' or '+' (fail-closed)"
            )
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
