"""Scheduler-lane wake tagging (MFP-020): FAIL-CLOSED battery for the seam.

A scheduler-spawned lane session (a gateway prompt session, ``command=''``)
wakes with no relayed session tags, so the identity law grades it unscoped and
it gets zero memory. The fix is one seam the scheduler's spawn hook calls:
derive the wake tag set from the lane's project row, then hand that tag set to
the binding path as one additive row. This battery pins the two halves that
matter, **fail-closed arm first**:

* a row with NO project anchor yields NO tags and NO binding payload — an
  untagged wake can never mount anything, and nothing is inferred from the
  lane name, a workdir path, a namespace or a model name;
* ambiguity is REFUSED (:class:`LaneTagError`), never resolved by picking,
  defaulting or guessing. A missing mode/grade stays ABSENT (and an absent
  grade keeps the wake unscoped under the real identity law) instead of being
  defaulted to something guessable.

Plus the purity contract the module docstring claims: no module-level state, no
network, no file I/O — proven by an import allowlist (AST), a module-state
census, and an armed audit hook around the calls themselves.
"""

from __future__ import annotations

import ast
import importlib
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import pytest

from memory_fabric import (
    GRADE_DECLARED,
    GRADE_UNKNOWN,
    GRADE_VERIFIED,
    grade_session_tags,
)
from memory_fabric.lane_tags import (
    LaneTagError,
    binding_row_payload,
    derive_lane_tags,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
LANE_TAGS_SOURCE = REPO_ROOT / "memory_fabric" / "lane_tags.py"

# A realistic scheduler lane project row: the fields a fleet project row really
# carries (id/name/namespace/path/kind/enabled/priority/admission_mode) plus the
# two the wake seam reads (mode, grade). Extra fields must never become tags.
FOREMAN_ROW: dict[str, Any] = {
    "id": "coding-hermes",
    "name": "coding-hermes",
    "namespace": "coding-hermes",
    "path": "/home/kara/coding-hermes",
    "kind": "command",
    "mode": "foreman",
    "grade": "declared",
    "enabled": True,
    "priority": 3,
    "admission_mode": "tasks",
    "cooldown": 0,
}

# The three tag keys the seam is allowed to emit. A fourth key is a defect.
WAKE_TAG_KEYS = {"project", "mode", "grade"}

MUTABLE_CONTAINERS = (dict, list, set, bytearray)


# -- helpers ----------------------------------------------------------------


def _contains_key(value: Any, key: str) -> bool:
    """True if ``key`` appears anywhere in a nested payload (any depth)."""
    if isinstance(value, Mapping):
        return any(k == key or _contains_key(v, key) for k, v in value.items())
    if isinstance(value, (list, tuple, set, frozenset)):
        return any(_contains_key(item, key) for item in value)
    return False


class _FileIoWatcher:
    """Audit hook: any ``open`` while armed is a purity violation."""

    def __init__(self) -> None:
        self.armed = False
        self.events: list[tuple[str, Any]] = []

    def hook(self, event, args):  # pragma: no cover - only fires on violation
        if self.armed and event == "open":
            self.events.append((event, args[0] if args else None))


_IO_WATCHER = _FileIoWatcher()
sys.addaudithook(_IO_WATCHER.hook)


# ---------------------------------------------------------------------------
# FAIL-CLOSED ARM (proven first: this is the arm that must bite)
# ---------------------------------------------------------------------------


def test_row_without_a_project_anchor_derives_no_tags():
    """No project name on the row ⇒ no tags at all. Untagged = unscoped."""
    assert derive_lane_tags({}) == {}
    # mode/grade alone are NOT an identity: without a project anchor the row
    # produces nothing, not a partial tag set.
    assert derive_lane_tags({"mode": "foreman", "grade": "declared"}) == {}


def test_project_less_row_is_never_back_filled_from_other_row_fields(
    monkeypatch, tmp_path
):
    """The tempting inference paths — lane name, workdir, namespace, model,
    cwd — must not mint a project tag."""
    workdir = tmp_path / "proj-acme"
    workdir.mkdir()
    monkeypatch.chdir(workdir)

    row = {
        "lane": "proj-acme-foreman",
        "workdir": str(workdir),
        "path": str(workdir / "src"),
        "namespace": "proj-acme",
        "model": "glm-5.3-flash",
        "mode": "foreman",
        "grade": "declared",
    }
    assert derive_lane_tags(row) == {}
    assert binding_row_payload(derive_lane_tags(row), "sess-lane-1") == {}


def test_untagged_lane_emits_no_binding_payload():
    """An untagged row's wake cannot append a binding row at all."""
    tags = derive_lane_tags({"workdir": "/home/kara/x", "mode": "worker"})
    assert binding_row_payload(tags, "sess-lane-1") == {}


def test_partial_tags_emit_no_binding_payload():
    """A tag set missing the project anchor or the identity grade is not a
    binding candidate: no payload may be appended from it."""
    assert binding_row_payload({"mode": "foreman", "grade": "declared"}, "sess-1") == {}
    assert binding_row_payload({"project": "acme", "mode": "foreman"}, "sess-1") == {}
    assert binding_row_payload({"grade": "declared"}, "sess-1") == {}
    assert binding_row_payload({}, "sess-1") == {}
    assert binding_row_payload(None, "sess-1") == {}


def test_binding_payload_requires_a_session_identity():
    """A binding row without a session identity cannot be appended."""
    tags = derive_lane_tags(FOREMAN_ROW)
    for session_id in ("", "   ", None, 42):
        assert binding_row_payload(tags, session_id) == {}


def test_untagged_payload_path_never_carries_a_project_key():
    """Deep check: nothing on the refused path can look like a mount target."""
    inputs = (
        {},
        {"mode": "foreman"},
        {"mode": "foreman", "grade": "declared"},
        {"workdir": "/home/kara/coding-hermes"},
        {"project": ""},
        {"project": "   "},
        {"project": []},
    )
    for row in inputs:
        assert derive_lane_tags(row) == {}
        payload = binding_row_payload(derive_lane_tags(row), "sess-1")
        assert payload == {}
        assert not _contains_key(payload, "project")


# ---------------------------------------------------------------------------
# HAPPY PATH: a declared lane row mounts its project
# ---------------------------------------------------------------------------


def test_realistic_foreman_row_derives_the_wake_tag_set():
    tags = derive_lane_tags(FOREMAN_ROW)
    assert tags == {"project": "coding-hermes", "mode": "foreman", "grade": "declared"}
    assert set(tags) == WAKE_TAG_KEYS
    assert tags["grade"] in (GRADE_DECLARED, GRADE_VERIFIED)


def test_project_alias_and_verified_grade_are_carried_verbatim():
    """``project`` (alias ``name``) and a VERIFIED grade pass through as the
    row declares them — the seam never re-grades on its own."""
    tags = derive_lane_tags(
        {"project": "proj-acme", "mode": "worker", "grade": "verified"}
    )
    assert tags == {"project": "proj-acme", "mode": "worker", "grade": "verified"}
    assert tags["grade"] == GRADE_VERIFIED


def test_derived_wake_tags_satisfy_the_identity_grade_law():
    """The derived grade is one the controller's identity law accepts: add the
    lane's chat/thread identity and the real public grader scopes it."""
    tags = derive_lane_tags(FOREMAN_ROW)
    identity = dict(tags)
    identity.update({"chat_id": "chat-lane", "thread_id": "sess-lane-1"})

    grade = grade_session_tags(identity)
    assert grade.scoped is True
    assert grade.reason == ""
    assert grade.grade == GRADE_DECLARED
    assert grade.values["project"] == "coding-hermes"


def test_binding_payload_carries_tags_source_and_session():
    tags = derive_lane_tags(FOREMAN_ROW)
    payload = binding_row_payload(tags, "sess-lane-1")

    assert payload == {
        "session_id": "sess-lane-1",
        "source": "scheduler-lane-wake",
        "tags": {"project": "coding-hermes", "mode": "foreman", "grade": "declared"},
    }
    assert payload["tags"] is not tags  # a copy: callers cannot alias the payload


def test_binding_payload_source_is_overridable_and_never_blank():
    tags = derive_lane_tags(FOREMAN_ROW)
    assert (
        binding_row_payload(tags, "sess-1", source="ops-tick")["source"] == "ops-tick"
    )
    for blank in ("", "   ", None, 7):
        assert binding_row_payload(tags, "sess-1", source=blank)["source"] == (
            "scheduler-lane-wake"
        )


# ---------------------------------------------------------------------------
# AMBIGUITY IS REFUSED, NEVER RESOLVED
# ---------------------------------------------------------------------------


def test_conflicting_project_fields_are_refused():
    with pytest.raises(LaneTagError) as excinfo:
        derive_lane_tags({"project": "acme", "name": "other", "grade": "declared"})
    assert "conflicting" in str(excinfo.value)


def test_conflicting_mode_fields_are_refused():
    with pytest.raises(LaneTagError) as excinfo:
        derive_lane_tags(
            {
                "name": "acme",
                "mode": "foreman",
                "lane_kind": "worker",
                "grade": "declared",
            }
        )
    assert "conflicting" in str(excinfo.value)


def test_conflicting_grade_and_priority_are_refused():
    with pytest.raises(LaneTagError) as excinfo:
        derive_lane_tags({"name": "acme", "grade": "declared", "priority": "verified"})
    assert "conflicting" in str(excinfo.value)


def test_unknown_grade_token_is_refused():
    """A stated-but-invalid identity grade is refused, not dropped and not
    coerced into a gradeable value."""
    with pytest.raises(LaneTagError) as excinfo:
        derive_lane_tags({"name": "acme", "grade": "maybe"})
    message = str(excinfo.value)
    assert "grade" in message
    assert GRADE_DECLARED in message and GRADE_VERIFIED in message


def test_multi_valued_container_is_refused():
    with pytest.raises(LaneTagError) as excinfo:
        derive_lane_tags({"name": ["acme", "other"], "grade": "declared"})
    assert "ambiguous" in str(excinfo.value)


def test_single_valued_container_is_one_value_not_ambiguous():
    tags = derive_lane_tags(
        {"name": ["acme", "acme"], "grade": ["declared"], "mode": ["pm"]}
    )
    assert tags == {"project": "acme", "mode": "pm", "grade": "declared"}


def test_malformed_row_is_refused():
    for row in (None, "garbage", ["name", "acme"], 42):
        with pytest.raises(LaneTagError) as excinfo:
            # deliberately NOT a mapping: a spawn hook can hand the seam
            # anything, and the cast documents the type lie instead of hiding it
            derive_lane_tags(cast(Mapping, row))
        assert "mapping" in str(excinfo.value)


def test_mapping_valued_tag_field_is_refused():
    with pytest.raises(LaneTagError):
        derive_lane_tags({"name": {"project": "acme"}, "grade": "declared"})


# ---------------------------------------------------------------------------
# NO SILENT DEFAULTS
# ---------------------------------------------------------------------------


def test_missing_mode_is_absent_not_inferred_from_the_lane_name():
    """No mode field ⇒ no mode tag. The lane name is NOT mined for one."""
    tags = derive_lane_tags({"name": "acme-foreman", "grade": "declared"})
    assert tags == {"project": "acme-foreman", "grade": "declared"}
    assert "mode" not in tags


def test_numeric_priority_is_ordering_not_an_identity_grade():
    """A numeric priority orders dispatch; it is never converted into a grade,
    and an ungraded wake cannot bind."""
    tags = derive_lane_tags({"name": "acme", "mode": "foreman", "priority": 5})
    assert tags == {"project": "acme", "mode": "foreman"}
    assert "grade" not in tags
    assert binding_row_payload(tags, "sess-1") == {}


def test_ungraded_row_cannot_satisfy_the_identity_grade_law():
    tags = derive_lane_tags({"name": "acme", "mode": "foreman"})
    identity = dict(tags)
    identity.update({"chat_id": "chat-lane", "thread_id": "sess-1"})

    grade = grade_session_tags(identity)
    assert grade.scoped is False
    assert grade.grade == GRADE_UNKNOWN


def test_extra_row_fields_never_become_tags():
    tags = derive_lane_tags(FOREMAN_ROW)
    assert set(tags) == WAKE_TAG_KEYS
    for value in ("/home/kara/coding-hermes", "command", "tasks", "glm-5.3-flash"):
        assert value not in tags.values()


# ---------------------------------------------------------------------------
# PURITY: zero module-level state, zero network, zero file I/O
# ---------------------------------------------------------------------------


def test_lane_tags_module_holds_no_mutable_module_level_state():
    module = importlib.import_module("memory_fabric.lane_tags")
    offenders = [
        name
        for name, value in vars(module).items()
        if not name.startswith("__") and isinstance(value, MUTABLE_CONTAINERS)
    ]
    assert offenders == [], (
        f"lane_tags has module-level mutable state: {offenders} "
        f"(the seam is pure; tags live in return values, never in globals)"
    )


def _module_imports() -> set[str]:
    tree = ast.parse(LANE_TAGS_SOURCE.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                names.add("." + (node.module or ""))
            else:
                names.add((node.module or "").split(".")[0])
    return names


def test_lane_tags_module_imports_only_pure_stdlib_plus_the_grade_vocabulary():
    """An import allowlist is the static half of "zero I/O": nothing here can
    reach a socket, a file, a subprocess or a clock."""
    names = _module_imports()
    assert names <= {"__future__", "typing", ".controller"}, names
    assert ".controller" in names, (
        "the grade vocabulary must come from the controller (single source of "
        "truth), not be re-typed locally"
    )


def test_lane_tag_functions_are_wire_and_file_free(no_network):
    """Behavioural half: armed audit hook + the suite's network watcher see
    nothing while the seam runs."""
    _IO_WATCHER.events.clear()
    _IO_WATCHER.armed = True
    try:
        tags = derive_lane_tags(FOREMAN_ROW)
        payload = binding_row_payload(tags, "sess-lane-1")
    finally:
        _IO_WATCHER.armed = False

    assert payload["tags"] == tags
    assert _IO_WATCHER.events == [], (
        f"file opens during a pure seam call: {_IO_WATCHER.events}"
    )


def test_derivation_is_deterministic_and_results_are_not_shared():
    first = derive_lane_tags(FOREMAN_ROW)
    second = derive_lane_tags(FOREMAN_ROW)
    assert first == second
    assert first is not second

    first["project"] = "mutated"
    assert derive_lane_tags(FOREMAN_ROW)["project"] == "coding-hermes"

    payload = binding_row_payload(second, "sess-1")
    payload["tags"]["mode"] = "mutated"
    assert binding_row_payload(second, "sess-1")["tags"]["mode"] == "foreman"


def test_binding_payload_ignores_unknown_tag_keys():
    """Unknown tag keys are ignored, never forwarded into the row."""
    payload = binding_row_payload(
        {
            "project": "acme",
            "mode": "foreman",
            "grade": "declared",
            "workdir": "/home/kara/acme",
            "chat_id": "chat-1",
        },
        "sess-1",
    )
    assert payload["tags"] == {
        "project": "acme",
        "mode": "foreman",
        "grade": "declared",
    }
