"""MFH-013: real-session seat proof — the layer-C declaration file scopes a session.

docs/tag-arrival.md layer C: a repo-local ``.memory-fabric.tags`` file (nearest
file walking up from the cwd, else the global ``session-tags.json``) is arrival
layer 4. These tests pin the seat contract a REAL session exercises, from a
scratch project workdir that carries ONLY the declaration file:

* a ``.memory-fabric.tags`` declaration (``project=<name>`` +
  ``grade=declared``) grades the session SCOPED through the plugin's lane
  grading path (:func:`memory_fabric.controller.grade_lane_scope`, the same
  path ``scripts/probe_lane_scope.py`` reports) with NO ``MEMORY_FABRIC_TAGS``
  env var and NO gateway-hosted ``session_tags`` — the declaration file alone
  carries both the project anchor and the declared grade;
* the nearest-up walk covers every subdirectory of the declared project root;
* a declaration older than ``PENDING_TTL_SECONDS`` (300s) must NOT scope: the
  single-use pending-nonce declaration form is discarded once its age exceeds
  the TTL (the clock is patched in-test; this arm was RED-proven against a
  TTL-check revert — see ``.coding-hermes/evidence/MFH-013/``);
* the chat gate is unchanged and fail-closed: a provider session graded
  through ``grade_session_tags`` with a valid declaration file but NO channel
  identity stays UNSCOPED with its typed reason (identity is never minted);
  with the gateway identity relayed, the declaration file supplies
  ``project``/``grade`` and the chat seat scopes with
  ``tag_source="session_tags+declaration_file"``.
"""

from __future__ import annotations

import time
from pathlib import Path

from memory_fabric import MemoryFabricProvider
from memory_fabric.controller import grade_lane_scope, grade_session_tags
from memory_fabric.tag_arrival import (
    PENDING_TTL_SECONDS,
    resolve_init_tags_ex,
    write_pending_nonce,
)

from tests.conftest import RecordingWireClient, write_profile

DECLARATION = "project=mfh013-seat-proj\nmode=lane\ngrade=declared\n"

# Gateway channel identity, relayed by the host exactly as
# agent/agent_init_memory_provider.py relays it (grade=verified + chat/thread).
GATEWAY_IDENTITY = {
    "grade": "verified",
    "chat_id": "chat-013",
    "thread_id": "thread-013",
}


def _project_tree(tmp_path: Path) -> Path:
    """A scratch project workdir carrying ONLY the layer-C declaration file."""
    project = tmp_path / "seat-proj"
    (project / "src").mkdir(parents=True)
    (project / ".memory-fabric.tags").write_text(DECLARATION, encoding="utf-8")
    return project


def _no_arrival_env(monkeypatch) -> None:
    """No env declaration, no cwd registry: layer C is the only source."""
    monkeypatch.delenv("MEMORY_FABRIC_TAGS", raising=False)
    monkeypatch.delenv("MEMORY_FABRIC_PROJECTS_PATH", raising=False)
    monkeypatch.delenv("MEMORY_FABRIC_CONFIG_ROOT", raising=False)


# ---------------------------------------------------------------------------
# Layer C alone scopes the session (lane grading, no env, no gateway identity)
# ---------------------------------------------------------------------------


def test_declaration_file_alone_scopes_the_lane_seat(tmp_path, monkeypatch):
    _no_arrival_env(monkeypatch)
    project = _project_tree(tmp_path)

    tags, source, refusal = resolve_init_tags_ex(
        {"cwd": str(project)}, config_root=str(tmp_path / "cfg")
    )

    assert source == "declaration_file", tags
    assert refusal == ""
    assert tags is not None
    assert tags == {"project": "mfh013-seat-proj", "mode": "lane", "grade": "declared"}

    lane = grade_lane_scope(tags)
    assert lane.scoped is True
    assert lane.grade == "declared"
    assert lane.project == "mfh013-seat-proj"
    assert lane.reason == ""


def test_declaration_file_nearest_up_walk_covers_subdirectories(tmp_path, monkeypatch):
    _no_arrival_env(monkeypatch)
    project = _project_tree(tmp_path)

    tags, source, _refusal = resolve_init_tags_ex(
        {"cwd": str(project / "src")}, config_root=str(tmp_path / "cfg")
    )

    assert source == "declaration_file"
    assert tags is not None
    assert tags["project"] == "mfh013-seat-proj"
    assert grade_lane_scope(tags).scoped is True


def test_declaration_alone_never_scopes_a_chat_gate_session(tmp_path, monkeypatch):
    """Fail-closed law, unchanged by layer C: no channel identity, no chat seat.

    A declaration file carries project + grade but never ``chat_id`` /
    ``thread_id``, so the plugin's chat-session gate refuses it with the typed
    identity-incomplete reason instead of minting identity (this is the
    consumer-side half of the SCHED-GAP-17126 producer gap).
    """
    _no_arrival_env(monkeypatch)
    project = _project_tree(tmp_path)

    tags, source, refusal = resolve_init_tags_ex(
        {"cwd": str(project)}, config_root=str(tmp_path / "cfg")
    )
    assert source == "declaration_file" and refusal == ""

    grade = grade_session_tags(tags)
    assert grade.scoped is False
    assert "chat_id" in grade.reason and "thread_id" in grade.reason


# ---------------------------------------------------------------------------
# TTL arm: a declaration older than PENDING_TTL_SECONDS must NOT scope
# ---------------------------------------------------------------------------


def test_declaration_older_than_pending_ttl_does_not_scope(tmp_path, monkeypatch):
    _no_arrival_env(monkeypatch)
    cfg = str(tmp_path / "cfg")
    nonce = write_pending_nonce(
        {"project": "mfh013-stale-proj", "grade": "declared"}, cfg
    )
    assert nonce

    # Patch the CLOCK (not the file): by the time the session initializes the
    # declaration is older than the 300s TTL and must be discarded, not used.
    real_now = time.time()
    monkeypatch.setattr(
        "memory_fabric.tag_arrival.time.time",
        lambda: real_now + PENDING_TTL_SECONDS + 1,
    )

    tags, source, refusal = resolve_init_tags_ex(
        {"cwd": str(tmp_path)}, config_root=cfg
    )

    assert tags is None, f"an expired declaration must not arrive: {tags}"
    assert source == "none" and refusal == ""
    assert grade_lane_scope(tags or {}).scoped is False


# ---------------------------------------------------------------------------
# The real chat seat: declaration file + gateway identity
# ---------------------------------------------------------------------------


def test_declaration_file_scopes_the_real_chat_seat_with_gateway_identity(
    tmp_path, monkeypatch, no_network
):
    """With channel identity relayed, layer C supplies project/grade (MFH-013).

    This is the shape of a REAL gateway chat session spawned in a non-git
    scratch workdir: the host relays ``session_tags`` (verified grade + chat +
    thread, no project) and the plugin merges the declaration file's project
    and declared grade underneath it.
    """
    _no_arrival_env(monkeypatch)
    root = write_profile(tmp_path)
    project = _project_tree(tmp_path)
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)

    provider.initialize(
        "sess-mfh013-chat",
        session_tags=dict(GATEWAY_IDENTITY),
        cwd=str(project),
    )

    assert provider.session_grade is not None
    assert provider.session_grade.scoped is True
    assert provider.session_grade.values["project"] == "mfh013-seat-proj"
    assert provider.tag_source == "session_tags+declaration_file"
