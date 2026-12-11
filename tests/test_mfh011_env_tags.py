"""MFH-011: MEMORY_FABRIC_TAGS consumer, typed unscoped reasons, lane probe.

Pins the plugin-side half of the lane-tagging contract:

* the env wire form ``project=<p>,mode=<m>,grade=<g>`` is parsed STRICTLY and
  grades a lane scoped (project anchor + declared/verified grade);
* malformed / partial / duplicate env keys fail closed with a typed reason
  naming the malformed field — never a guessed scope;
* host-relayed ``session_tags`` outrank the env var;
* the api_server DM shape (``chat_id`` set, ``thread_id`` NULL — the measured
  lane population) is exercised, not only gateway chats with topics;
* the unscoped ``fabric_mount`` refusal names its remediation (the
  ``.memory-fabric.tags`` declaration file path AND the env variable);
* ``scripts/probe_lane_scope.py`` honours its JSON/exit-0 contract.

Self-contained by design: the same module runs against the pre-change tree
(RED proof, base files exported to a scratch dir) and against this tree.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from memory_fabric import MemoryFabricProvider
from memory_fabric.controller import (
    UNSCOPED_MOUNT_REFUSAL,
    grade_lane_scope,
)
from memory_fabric.tag_arrival import (
    ENV_REFUSED,
    ENV_TAGS_VAR,
    EnvTagError,
    parse_env_tags,
    resolve_init_tags_ex,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROBE = REPO_ROOT / "scripts" / "probe_lane_scope.py"

ENV_VALUE = "project=memory-fabric,mode=lane,grade=declared"

# The api_server DM shape measured in the dogfood census: chat_id set,
# thread_id NULL (197280/197280 api_server sessions).
DM_CHAT_ID = "e38c67b1-4fb8-41a3-9bfc-9bfc7e6f64bd"
DM_SESSION_TAGS = {"chat_id": DM_CHAT_ID, "thread_id": None}

_PROFILE_YAML = """\
profile: coding
layers:
  - id: L2-project
    source: duckbrain
    uri: "duckbrain://ns/{project}/kinds/*"
    ceiling: 1200
    rules: [recent-5]
rules:
  recent-5: {on: project_load, take: "last_n_completed:5"}
"""


@pytest.fixture(autouse=True)
def _hermetic_env(monkeypatch, tmp_path):
    """No ambient env tags, no cwd registry, no declaration file above tmp."""
    monkeypatch.delenv(ENV_TAGS_VAR, raising=False)
    monkeypatch.delenv("MEMORY_FABRIC_PROJECTS_PATH", raising=False)
    monkeypatch.setenv("MEMORY_FABRIC_CONFIG_ROOT", str(tmp_path / "cfg-root"))


@pytest.fixture
def config_root(tmp_path):
    root = tmp_path / "cfg"
    root.mkdir()
    (root / "coding.yaml").write_text(_PROFILE_YAML, encoding="utf-8")
    return str(root)


# ---------------------------------------------------------------------------
# (a) env-tag parsing grades scoped with project/mode/grade
# ---------------------------------------------------------------------------


def test_env_tags_parse_and_grade_lane_scoped(monkeypatch, tmp_path):
    monkeypatch.setenv(ENV_TAGS_VAR, ENV_VALUE)
    assert parse_env_tags(ENV_VALUE) == {
        "project": "memory-fabric",
        "mode": "lane",
        "grade": "declared",
    }
    tags, source, refusal = resolve_init_tags_ex(
        {"cwd": str(tmp_path)}, config_root=str(tmp_path / "cfg")
    )
    assert refusal == ""
    assert source == "env"
    lane = grade_lane_scope(tags or {})
    assert lane.scoped is True
    assert lane.grade == "declared"
    assert lane.project == "memory-fabric"


def test_env_tags_fill_only_keys_the_host_did_not_supply(monkeypatch, tmp_path):
    """Per-key merge: env is a lower layer than host session_tags."""
    monkeypatch.setenv(ENV_TAGS_VAR, ENV_VALUE)
    tags, source, refusal = resolve_init_tags_ex(
        {
            "cwd": str(tmp_path),
            "session_tags": {"grade": "verified", "chat_id": "c-1"},
        },
        config_root=str(tmp_path / "cfg"),
    )
    assert refusal == ""
    assert source == "session_tags+env"
    assert tags is not None
    assert tags["grade"] == "verified"  # host wins
    assert tags["project"] == "memory-fabric"  # env fills
    assert tags["mode"] == "lane"


# ---------------------------------------------------------------------------
# (b) malformed env fails closed with a named reason
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,names",
    [
        ("project=memory-fabric,project=other", "duplicate key 'project'"),
        ("project=memory-fabric,bogus=1", "unknown key 'bogus'"),
        ("project=memory-fabric,mode", "not key=value"),
        ("project=,mode=lane,grade=declared", "empty value"),
        ("=x", "empty key"),
        ("project=memory-fabric,,grade=declared", "empty segment"),
    ],
)
def test_malformed_env_fails_closed_naming_field(monkeypatch, tmp_path, raw, names):
    monkeypatch.setenv(ENV_TAGS_VAR, raw)
    with pytest.raises(EnvTagError) as excinfo:
        parse_env_tags(raw)
    assert names in str(excinfo.value)

    tags, source, refusal = resolve_init_tags_ex(
        {"cwd": str(tmp_path)}, config_root=str(tmp_path / "cfg")
    )
    assert tags is None
    assert source == ENV_REFUSED
    assert ENV_TAGS_VAR in refusal
    assert names in refusal


def test_malformed_env_blocks_lower_layer_backfill(monkeypatch, tmp_path):
    """A refused env declaration must never be backfilled by the cwd registry
    or a declaration file into a (possibly different) project."""
    monkeypatch.setenv(ENV_TAGS_VAR, "project=a,project=b")
    projects = tmp_path / "projects.jsonl"
    projects.write_text(
        json.dumps({"id": "cwd-project", "workdir": str(tmp_path)}) + "\n",
        encoding="utf-8",
    )
    (tmp_path / ".memory-fabric.tags").write_text(
        "project=decl-project\n", encoding="utf-8"
    )
    tags, source, refusal = resolve_init_tags_ex(
        {"cwd": str(tmp_path)},
        config_root=str(tmp_path / "cfg"),
        projects_path=str(projects),
    )
    assert tags is None
    assert source == ENV_REFUSED
    assert "duplicate key 'project'" in refusal


def test_malformed_env_provider_reason_names_field(monkeypatch, config_root):
    monkeypatch.setenv(ENV_TAGS_VAR, "project=a,project=b")
    provider = MemoryFabricProvider(config_root=config_root)
    provider.initialize("sess-mfh011-malformed", cwd=os.path.dirname(config_root))
    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert ENV_TAGS_VAR in grade.reason
    assert "duplicate key 'project'" in grade.reason


def test_malformed_env_does_not_unscope_a_host_tagged_session(
    monkeypatch, config_root, tmp_path
):
    """Host session tags outrank env: a complete host identity stays scoped
    even when the env var is malformed."""
    monkeypatch.setenv(ENV_TAGS_VAR, "project=a,project=b")
    provider = MemoryFabricProvider(config_root=config_root)
    provider.initialize(
        "sess-mfh011-host-wins",
        cwd=str(tmp_path),
        session_tags={
            "grade": "verified",
            "chat_id": "c-1",
            "thread_id": "t-1",
            "project": "memory-fabric",
        },
    )
    grade = provider.session_grade
    assert grade is not None and grade.scoped is True


# ---------------------------------------------------------------------------
# (c) host session tags outrank env tags
# ---------------------------------------------------------------------------


def test_host_session_tags_outrank_env_tags(monkeypatch, tmp_path):
    monkeypatch.setenv(ENV_TAGS_VAR, "project=env-project,mode=lane,grade=declared")
    tags, _source, refusal = resolve_init_tags_ex(
        {
            "cwd": str(tmp_path),
            "session_tags": {"project": "host-project", "grade": "verified"},
        },
        config_root=str(tmp_path / "cfg"),
    )
    assert refusal == ""
    assert tags is not None
    assert tags["project"] == "host-project"
    assert tags["grade"] == "verified"
    assert tags["mode"] == "lane"  # env still fills what the host omitted


# ---------------------------------------------------------------------------
# (d) api_server DM shape: chat_id set, thread_id NULL
# ---------------------------------------------------------------------------


def test_api_server_dm_shape_with_env_tags_grades_scoped(monkeypatch, tmp_path):
    """AC5 population pin: the DM lane (chat_id set, thread_id NULL) scopes
    once the env declaration arrives — chat identity is not the lane gate."""
    monkeypatch.setenv(ENV_TAGS_VAR, ENV_VALUE)
    tags, source, refusal = resolve_init_tags_ex(
        {"cwd": str(tmp_path), "session_tags": dict(DM_SESSION_TAGS)},
        config_root=str(tmp_path / "cfg"),
    )
    assert refusal == ""
    assert source == "session_tags+env"
    assert tags is not None
    assert tags["chat_id"] == DM_CHAT_ID
    assert not str(tags.get("thread_id") or "")  # NULL stays NULL
    lane = grade_lane_scope(tags)
    assert lane.scoped is True
    assert lane.project == "memory-fabric"
    assert lane.grade == "declared"


def test_api_server_dm_shape_without_env_unscoped_refusal_names_remediation(
    config_root, tmp_path
):
    """Without the env declaration the same DM shape stays unscoped, and the
    fabric_mount refusal names BOTH remediations (AC4)."""
    provider = MemoryFabricProvider(config_root=config_root)
    provider.initialize(
        "sess-mfh011-dm",
        cwd=str(tmp_path),
        session_tags=dict(DM_SESSION_TAGS),
    )
    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    refusal = json.loads(
        provider.handle_tool_call(
            "fabric_mount",
            {"uri": "fabric://memory-fabric/prd", "layer_id": "L2-project"},
        )
    )
    assert refusal["status"] == "refused"
    assert refusal["ok"] is False
    assert refusal["error"].startswith(UNSCOPED_MOUNT_REFUSAL)
    assert ".memory-fabric.tags" in refusal["error"]
    assert ENV_TAGS_VAR in refusal["error"]


def test_unscoped_mount_refusal_string_pinned():
    """AC4: the exact remediation-naming refusal string."""
    assert UNSCOPED_MOUNT_REFUSAL == (
        "session is unscoped — mounts refused (fail-closed); declare tags via "
        "the .memory-fabric.tags declaration file (nearest repo-root file, or "
        "<config-root>/session-tags.json) or the MEMORY_FABRIC_TAGS "
        "environment variable (project=<p>,mode=<m>,grade=<g>)"
    )


# ---------------------------------------------------------------------------
# (e) the probe script's JSON contract via subprocess
# ---------------------------------------------------------------------------


def _run_probe(*args: str, env_extra=None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop(ENV_TAGS_VAR, None)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, str(PROBE), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )


def test_probe_without_env_typed_zero_mount_reason_exit_zero():
    proc = _run_probe("memory-fabric")
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["scoped"] is False
    assert out["mounts"] == 0
    assert out["mounted"] == 0
    # the typed zero-mount reason names BOTH the missing tag source AND the
    # missing grant (MFH-009 open)
    assert ENV_TAGS_VAR in out["zero_mount_reason"]
    assert "grant" in out["zero_mount_reason"]
    assert "MFH-009" in out["zero_mount_reason"]
    assert out["unscoped_reason"]


def test_probe_with_env_tags_scoped_declared_project():
    proc = _run_probe("memory-fabric", env_extra={ENV_TAGS_VAR: ENV_VALUE})
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["scoped"] is True
    assert out["grade"] == "declared"
    assert out["project"] == "memory-fabric"
    assert out["mounts"] == 0  # never fabricated
    assert "grant" in out["zero_mount_reason"]


def test_probe_with_malformed_env_names_field_exit_zero():
    proc = _run_probe("memory-fabric", env_extra={ENV_TAGS_VAR: "project=a,project=b"})
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["scoped"] is False
    assert "duplicate key 'project'" in out["unscoped_reason"]
    assert "MFH-009" in out["zero_mount_reason"]


def test_probe_project_mismatch_refuses_to_pick():
    proc = _run_probe("other-project", env_extra={ENV_TAGS_VAR: ENV_VALUE})
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["scoped"] is False
    assert "mismatch" in out["unscoped_reason"]
