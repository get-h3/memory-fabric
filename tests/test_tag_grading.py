"""FAIL-CLOSED LAW: identity/tag grading.

Missing or ambiguous session tags grade UNSCOPED: no mounts, no system base,
writes quarantined. Tags are never inferred from cwd / agent_workspace /
basename (handbook HMF4 sec 1.1.2, sec 4 amendment 4; protocol doc sec 3 item 3.1).
"""

from __future__ import annotations

from memory_fabric import MemoryFabricProvider, grade_session_tags
from memory_fabric.controller import (
    GRADE_DECLARED,
    GRADE_UNKNOWN,
    GRADE_VERIFIED,
    effective_session_id,
)
from typing import Any
from collections.abc import Callable

from tests.conftest import RecordingWireClient, SCOPED_TAGS


# -- grading unit -----------------------------------------------------------


def test_missing_tags_grades_unscoped():
    grade = grade_session_tags(None)
    assert grade.scoped is False
    assert grade.grade == GRADE_UNKNOWN
    assert "fail-closed" in grade.reason
    assert grade.values == {}


def test_unknown_grade_grades_unscoped():
    grade = grade_session_tags({"grade": "unknown", "chat_id": "c", "thread_id": "t"})
    assert grade.scoped is False
    assert grade.grade == GRADE_UNKNOWN
    assert "unscoped" in grade.reason


def test_missing_grade_grades_unscoped():
    grade = grade_session_tags({"chat_id": "c", "thread_id": "t"})
    assert grade.scoped is False
    assert grade.grade == GRADE_UNKNOWN


def test_ambiguous_container_tag_grades_unscoped():
    grade = grade_session_tags(
        {"grade": "verified", "chat_id": ["chat-a", "chat-b"], "thread_id": "t"}
    )
    assert grade.scoped is False
    assert "ambiguous" in grade.reason
    assert grade.values == {}  # nothing partially trusted


def test_single_valued_container_is_one_value_not_ambiguous():
    grade = grade_session_tags(
        {"grade": "verified", "chat_id": ["chat-a", "chat-a"], "thread_id": "t"}
    )
    assert grade.scoped is True
    assert grade.values["chat_id"] == "chat-a"


def test_incomplete_identity_grades_unscoped():
    grade = grade_session_tags({"grade": "verified", "chat_id": "c"})
    assert grade.scoped is False
    assert "thread_id" in grade.reason


def test_malformed_tags_grades_unscoped():
    grade = grade_session_tags("garbage")
    assert grade.scoped is False
    assert "not a mapping" in grade.reason


def test_declared_and_verified_grade_scoped():
    for level in (GRADE_DECLARED, GRADE_VERIFIED):
        tags = dict(SCOPED_TAGS)
        tags["grade"] = level
        grade = grade_session_tags(tags)
        assert grade.scoped is True
        assert grade.grade == level
        assert grade.reason == ""


# -- binding identity (MFP-012) ----------------------------------------------


def test_effective_session_id_is_stable_and_thread_distinct():
    base = {"chat_id": "chat-1", "thread_id": "thread-1"}
    first = effective_session_id("sess-1", base)
    assert first == effective_session_id("sess-1", dict(base))
    assert first != effective_session_id("sess-1", {**base, "thread_id": "thread-2"})
    assert first != effective_session_id("sess-2", base)


def test_effective_session_id_does_not_concatenate_ambiguously():
    # with naive joining these two (caller, chat, thread) triples collide;
    # the canonical JSON triple may not.
    assert effective_session_id("a|b", {"chat_id": "c", "thread_id": "d"}) != (
        effective_session_id("a", {"chat_id": "b|c", "thread_id": "d"})
    )


def test_effective_session_id_keeps_a_raw_identity_unchanged():
    assert effective_session_id("sess-raw", {}) == "sess-raw"
    assert effective_session_id("sess-raw", {"chat_id": "chat-1"}) == "sess-raw"
    assert effective_session_id("sess-raw", {"thread_id": "thread-1"}) == "sess-raw"


# -- fail-closed at initialize() --------------------------------------------


def test_unscoped_session_gets_no_mounts_no_wire_calls(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-1")  # no session tags at all

    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert provider.mount_entries == ()
    assert provider.system_base == ""
    assert client.calls == []  # nothing mounted, nothing receipted


def test_unscoped_session_never_infers_tags_from_cwd_or_workspace(
    make_provider, tmp_path, monkeypatch
):
    """The tempting inference paths — cwd basename, agent_workspace, hermes_home
    — must not produce a scoped session."""
    project_dir = tmp_path / "proj-acme"
    project_dir.mkdir()
    monkeypatch.chdir(project_dir)

    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize(
        "sess-2",
        agent_workspace=str(project_dir),
        hermes_home=str(tmp_path),
        platform="cli",
        parent_session_id="sess-0",
    )
    assert provider.session_grade.scoped is False
    assert provider.mount_entries == ()
    assert provider.system_base == ""
    assert client.calls == []


def test_ambiguous_session_tags_reach_initialize_as_unscoped(
    make_provider: Callable[..., Any],
) -> None:
    client = RecordingWireClient()
    provider = make_provider(client=client)
    tags: dict[str, Any] = dict(SCOPED_TAGS)
    tags["thread_id"] = ["thread-a", "thread-b"]  # two possible threads: refuse
    provider.initialize("sess-3", session_tags=tags)

    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert grade is not None and "ambiguous" in grade.reason
    assert provider.mount_entries == ()
    # MFP-013: the shipped template enables engines.typed_decisions, so the
    # ambiguity decision is RECEIPTED — and that receipt is the ONLY wire
    # verb: no mounts, no binding read, nothing user-visible.
    assert [verb for verb, _payload in client.calls] == ["append_receipt"]
    receipts = client.calls_of("append_receipt")
    assert len(receipts) == 1
    body = receipts[0]["receipt"]
    assert body["trigger"] == "T0"
    engine_calls = body.get("engine_calls") or []
    assert engine_calls and engine_calls[0]["engine"] == "jev"
    assert engine_calls[0].get("verdict_ref")


def test_scoped_session_is_mounted_from_graded_values(make_provider):
    """A complete VERIFIED identity mounts the T0 set, and the mount uri is
    resolved from graded values only."""
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-4", session_tags=dict(SCOPED_TAGS))

    assert provider.session_grade.scoped is True
    assert provider.session_grade.grade == GRADE_VERIFIED
    mounts = client.calls_of("apply_mounts")
    assert len(mounts) == 1
    uris = [m["uri"] for m in mounts[0]["mounts"]]
    assert "duckbrain://ns/proj-acme/kinds/*" in uris
    assert provider.system_base.startswith("Memory Fabric active")


def test_layer_with_unresolved_placeholder_is_skipped_fail_closed(
    make_provider, tmp_path
):
    """A T0 rule whose uri needs a tag the session does not carry skips only
    that layer, with a surfaced reason — it never guesses a value."""
    from tests.conftest import write_profile

    yaml_text = """
profile: coding
layers:
  - id: L-file
    source: file
    uri: "file://{workspace}/MEMORY.md"
    ceiling: 2000
    rules: [project-load-file]
  - id: L2-project
    source: duckbrain
    uri: "duckbrain://ns/{project}/kinds/*"
    ceiling: 1200
    rules: [recent-5]
rules:
  project-load-file: {on: project_load, take: whole}
  recent-5: {on: project_load, take: "last_n_completed:5"}
"""
    root = write_profile(tmp_path, yaml_text)
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    tags = {k: v for k, v in SCOPED_TAGS.items() if k != "workspace"}
    provider.initialize("sess-5", session_tags=tags)

    entries = {m.layer_id: m for m in provider.mount_entries}
    assert entries["L-file"].status == "skipped"
    assert "placeholder" in entries["L-file"].detail
    assert entries["L2-project"].status == "applied"
    uris = [m["uri"] for m in client.calls_of("apply_mounts")[0]["mounts"]]
    assert uris == ["duckbrain://ns/proj-acme/kinds/*"]


def test_missing_config_still_never_mounts_and_reports_reason(make_provider, tmp_path):
    """No usable config → deterministic fail-closed session (unscoped), even
    with a perfect identity."""
    empty_root = tmp_path / "empty-root"
    empty_root.mkdir()
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=str(empty_root), client=client)
    provider.initialize("sess-6", session_tags=dict(SCOPED_TAGS))

    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert provider.config_error
    assert provider.mount_entries == ()
    assert client.calls == []
