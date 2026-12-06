"""MFP-035 AC6: four-layer tag arrival, precedence, provenance, fail-closed.

Every test is hermetic: a temporary profile root, a test registry file, and
the recording wire double. No live gateway, no live ~/.hermes writes, no
network.
"""

from __future__ import annotations

import io
import json
import argparse
import os
from pathlib import Path

import pytest

from memory_fabric import MemoryFabricProvider
from memory_fabric import cli as fabric_cli
from memory_fabric.cli import CliRefusal
from memory_fabric.config import ConfigError, load_profile
from memory_fabric.tag_arrival import (
    TagParseError,
    consume_pending_nonce,
    parse_cwd_tags,
    parse_tag_line,
    resolve_init_tags,
    write_pending_nonce,
)

from tests.conftest import (
    DEFAULT_CODING_YAML,
    RecordingWireClient,
    write_profile,
)


IDENTITY = {"grade": "verified", "chat_id": "chat-035", "thread_id": "thread-035"}


def _root(tmp_path: Path, registry: Path | None = None) -> str:
    root = write_profile(tmp_path)
    text = DEFAULT_CODING_YAML
    if registry is not None:
        text = text.replace("~/.hermes/scheduler/projects.jsonl", str(registry))
    (Path(root) / "coding.yaml").write_text(text, encoding="utf-8")
    return root


def _registry(path: Path, rows: list[dict]) -> Path:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def _provider(
    root: str, client: RecordingWireClient | None = None
) -> MemoryFabricProvider:
    return MemoryFabricProvider(
        config_root=root, client=client or RecordingWireClient()
    )


# -- A: cwd lookup ----------------------------------------------------------


def test_a_cwd_lookup_fills_project_from_profile_registry(tmp_path):
    project = tmp_path / "work" / "proj-a"
    project.mkdir(parents=True)
    registry = _registry(
        tmp_path / "projects.jsonl",
        [{"id": "proj-a", "workdir": str(project)}],
    )
    provider = _provider(_root(tmp_path, registry))
    provider.initialize("sess-a", session_tags=dict(IDENTITY), cwd=str(project / "src"))

    assert provider.session_grade is not None
    assert provider.session_grade.scoped is True
    assert provider.session_grade.values["project"] == "proj-a"
    assert provider.tag_source == "session_tags+cwd_lookup"


def test_a_unknown_cwd_stays_unscoped_with_zero_wire_io(tmp_path, no_network):
    outside = tmp_path / "outside"
    outside.mkdir()
    registry = _registry(
        tmp_path / "projects.jsonl",
        [{"id": "proj-a", "workdir": str(tmp_path / "somewhere-else")}],
    )
    client = RecordingWireClient()
    provider = _provider(_root(tmp_path, registry), client)
    provider.initialize("sess-a-unknown", cwd=str(outside))

    assert provider.session_grade is not None
    assert provider.session_grade.scoped is False
    assert provider.tag_source == "none"
    assert client.calls == []


def test_a_equal_depth_distinct_projects_are_ambiguous_never_guessed(tmp_path):
    one = tmp_path / "one"
    one.mkdir()
    # Distinct rows, same path length, different project ids.
    registry = _registry(
        tmp_path / "projects.jsonl",
        [
            {"id": "proj-one", "workdir": str(one)},
            {"id": "proj-two", "path": str(one)},
        ],
    )
    provider = _provider(_root(tmp_path, registry))
    assert parse_cwd_tags(str(one), str(registry)) is None, (
        "two distinct project ids at the same path must be ambiguous"
    )
    provider.initialize("sess-a-amb", cwd=str(one))

    assert provider.session_grade is not None
    assert provider.session_grade.scoped is False
    assert "project" not in provider.session_grade.values


def test_a_same_row_duplicate_alias_is_not_ambiguous(tmp_path):
    project = tmp_path / "same"
    project.mkdir()
    registry = _registry(
        tmp_path / "projects.jsonl",
        [{"id": "proj-same", "workdir": str(project), "path": str(project)}],
    )
    assert parse_cwd_tags(str(project), str(registry)) == {"project": "proj-same"}


def test_a_repo_path_alias_is_not_a_cwd_source(tmp_path):
    project = tmp_path / "repo-only"
    project.mkdir()
    registry = _registry(
        tmp_path / "projects.jsonl",
        [{"id": "proj-repo", "repo_path": str(project)}],
    )
    assert parse_cwd_tags(str(project), str(registry)) is None


# -- B: single-use pending nonce -------------------------------------------


def test_b_pending_nonce_grades_and_is_consumed(tmp_path):
    registry = _registry(tmp_path / "projects.jsonl", [])
    root = _root(tmp_path, registry)
    tags = {**IDENTITY, "project": "proj-b"}
    nonce = write_pending_nonce(tags, root)
    assert nonce

    first = _provider(root)
    first.initialize("sess-b", cwd=str(tmp_path))
    assert first.session_grade is not None
    assert first.session_grade.scoped is True
    assert first.session_grade.values["project"] == "proj-b"
    assert first.tag_source == "pending_nonce"

    second = _provider(root)
    second.initialize("sess-b2", cwd=str(tmp_path))
    assert second.session_grade is not None
    assert second.session_grade.scoped is False
    assert second.tag_source == "none"


def test_b_expired_nonce_is_absent(tmp_path):
    registry = _registry(tmp_path / "projects.jsonl", [])
    root = _root(tmp_path, registry)
    nonce = write_pending_nonce({**IDENTITY, "project": "proj-b"}, root)
    pending = Path(root) / "pending-tags" / f"{nonce}.json"
    data = json.loads(pending.read_text(encoding="utf-8"))
    data["_created"] = 0
    pending.write_text(json.dumps(data), encoding="utf-8")

    provider = _provider(root)
    provider.initialize("sess-b-expired", cwd=str(tmp_path))
    assert provider.session_grade is not None
    assert provider.session_grade.scoped is False
    assert not pending.exists(), "expired nonce must be reaped, not retried"


# -- C: declaration file ----------------------------------------------------


def test_c_nearest_file_beats_farther_and_global(tmp_path):
    root = _root(tmp_path, None)
    repo = tmp_path / "repo"
    nested = repo / "pkg"
    nested.mkdir(parents=True)
    (Path(root) / "session-tags.json").write_text(
        json.dumps({**IDENTITY, "project": "proj-global"}), encoding="utf-8"
    )
    (repo / ".memory-fabric.tags").write_text(
        "\n".join(f"{k}={v}" for k, v in {**IDENTITY, "project": "proj-outer"}.items())
        + "\n",
        encoding="utf-8",
    )
    (nested / ".memory-fabric.tags").write_text(
        "\n".join(f"{k}={v}" for k, v in {**IDENTITY, "project": "proj-inner"}.items())
        + "\n",
        encoding="utf-8",
    )

    provider = _provider(root)
    provider.initialize("sess-c", cwd=str(nested))
    assert provider.session_grade is not None
    assert provider.session_grade.values["project"] == "proj-inner"
    assert provider.tag_source == "declaration_file"


def test_c_malformed_nearest_file_is_refused_not_trimmed(tmp_path):
    root = _root(tmp_path, None)
    repo = tmp_path / "repo-malformed"
    repo.mkdir()
    (Path(root) / "session-tags.json").write_text(
        json.dumps({**IDENTITY, "project": "proj-global"}), encoding="utf-8"
    )
    (repo / ".memory-fabric.tags").write_text(
        "project=proj-local\nnot-a-tag-line\n", encoding="utf-8"
    )

    provider = _provider(root)
    provider.initialize("sess-c-bad", cwd=str(repo))
    assert provider.session_grade is not None
    assert provider.session_grade.scoped is False
    assert provider.tag_source == "declaration_refused", (
        "a malformed nearest file must not fall through to the global file "
        "or to the cwd registry"
    )


def test_c_refused_nearest_file_blocks_cwd_backfill(tmp_path):
    """AC3/AC4: a present-but-refused declaration must not let the cwd
    registry scope the session to a different project."""
    registry = _registry(
        tmp_path / "projects.jsonl",
        [{"id": "proj-here", "workdir": str(tmp_path)}],
    )
    root = _root(tmp_path, registry)
    (tmp_path / ".memory-fabric.tags").write_text("bogus-line\n", encoding="utf-8")

    tags, source = resolve_init_tags({"cwd": str(tmp_path)}, root)
    assert tags is None
    assert source == "declaration_refused"

    provider = _provider(root)
    provider.initialize("sess-c-blocked", cwd=str(tmp_path))
    assert provider.session_grade is not None
    assert provider.session_grade.scoped is False
    assert provider.tag_source == "declaration_refused"


def test_c_blank_declared_value_blocks_cwd_backfill(tmp_path):
    """AC4: `project=` in the nearest file is a SUPPLIED-BLANK declaration:
    retained, grading refuses it, and the cwd registry never backfills."""
    registry = _registry(
        tmp_path / "projects.jsonl",
        [{"id": "proj-here", "workdir": str(tmp_path)}],
    )
    root = _root(tmp_path, registry)
    (tmp_path / ".memory-fabric.tags").write_text("project=   \n", encoding="utf-8")

    tags, source = resolve_init_tags({"cwd": str(tmp_path)}, root)
    assert source == "declaration_file+declaration_refused"
    assert tags is not None
    assert tags.get("project", "missing") in ("", None), (
        f"cwd registry backfilled a supplied-but-blank declaration: {tags!r}"
    )

    provider = _provider(root)
    provider.initialize("sess-c-blank", cwd=str(tmp_path))
    assert provider.session_grade is not None
    assert provider.session_grade.scoped is False


def test_c_refused_file_blocks_cwd_even_with_identity_only_tags(tmp_path):
    """AC3/AC5 (judge reproduction): identity-only session_tags + refused
    declaration + matching registry must NOT yield a cwd project."""
    registry = _registry(
        tmp_path / "projects.jsonl",
        [{"id": "proj-wrong", "workdir": str(tmp_path)}],
    )
    root = _root(tmp_path, registry)
    (tmp_path / ".memory-fabric.tags").write_text("bogus-line\n", encoding="utf-8")

    tags, source = resolve_init_tags(
        {"session_tags": dict(IDENTITY), "cwd": str(tmp_path)}, root
    )
    assert tags is not None
    assert "project" not in tags, f"cwd backfilled a foreign project: {tags!r}"
    assert source.endswith("declaration_refused")

    provider = _provider(root)
    provider.initialize("sess-c-identity", cwd=str(tmp_path))
    assert provider.session_grade is not None
    assert provider.session_grade.scoped is False


def test_c_refused_file_does_not_block_higher_layers(tmp_path):
    """Precedence: explicit session_tags keep their project; the refusal is
    still receipted in tag_source."""
    registry = _registry(
        tmp_path / "projects.jsonl",
        [{"id": "proj-here", "workdir": str(tmp_path)}],
    )
    root = _root(tmp_path, registry)
    (tmp_path / ".memory-fabric.tags").write_text("bogus-line\n", encoding="utf-8")

    tags, source = resolve_init_tags(
        {
            "session_tags": {**IDENTITY, "project": "proj-explicit"},
            "cwd": str(tmp_path),
        },
        root,
    )
    assert source.startswith("session_tags")
    assert source.endswith("declaration_refused")
    assert tags is not None and tags.get("project") == "proj-explicit"


def test_c_parse_tag_line_refuses_malformed_with_typed_error():
    with pytest.raises(TagParseError):
        parse_tag_line("project")
    with pytest.raises(TagParseError):
        parse_tag_line("=value")
    assert parse_tag_line("  # comment") is None
    assert parse_tag_line("") is None


# -- precedence -------------------------------------------------------------


def test_precedence_session_tags_beat_file_and_registry(tmp_path):
    project = tmp_path / "work" / "proj-a"
    project.mkdir(parents=True)
    registry = _registry(
        tmp_path / "projects.jsonl", [{"id": "proj-a", "workdir": str(project)}]
    )
    root = _root(tmp_path, registry)
    (project / ".memory-fabric.tags").write_text(
        "\n".join(f"{k}={v}" for k, v in {**IDENTITY, "project": "proj-file"}.items())
        + "\n",
        encoding="utf-8",
    )

    provider = _provider(root)
    provider.initialize(
        "sess-prec-a",
        session_tags={**IDENTITY, "project": "proj-session"},
        cwd=str(project),
    )
    assert provider.session_grade is not None
    assert provider.session_grade.values["project"] == "proj-session"


def test_precedence_nonce_beats_file(tmp_path):
    root = _root(tmp_path, None)
    repo = tmp_path / "repo-b"
    repo.mkdir()
    (repo / ".memory-fabric.tags").write_text(
        "\n".join(f"{k}={v}" for k, v in {**IDENTITY, "project": "proj-file"}.items())
        + "\n",
        encoding="utf-8",
    )
    write_pending_nonce({**IDENTITY, "project": "proj-nonce"}, root)

    provider = _provider(root)
    provider.initialize("sess-prec-b", cwd=str(repo))
    assert provider.session_grade is not None
    assert provider.session_grade.values["project"] == "proj-nonce"


def test_precedence_file_beats_registry(tmp_path):
    repo = tmp_path / "repo-c"
    repo.mkdir()
    registry = _registry(
        tmp_path / "projects.jsonl", [{"id": "proj-reg", "workdir": str(repo)}]
    )
    root = _root(tmp_path, registry)
    (repo / ".memory-fabric.tags").write_text(
        "\n".join(f"{k}={v}" for k, v in {**IDENTITY, "project": "proj-file"}.items())
        + "\n",
        encoding="utf-8",
    )

    provider = _provider(root)
    provider.initialize("sess-prec-c", cwd=str(repo))
    assert provider.session_grade is not None
    assert provider.session_grade.values["project"] == "proj-file"


# -- D: runtime declaration does not override the graded project ------------


def test_d_declared_projects_does_not_override_project(tmp_path):
    root = _root(tmp_path, None)
    client = RecordingWireClient()
    provider = _provider(root, client)
    provider.initialize(
        "sess-d",
        session_tags={
            **IDENTITY,
            "project": "proj-own",
            "declared_projects": "proj-foreign",
        },
        cwd=str(tmp_path),
    )

    assert provider.session_grade is not None
    assert provider.session_grade.values["project"] == "proj-own"
    scope = provider.namespace_scope
    assert scope is not None
    assert scope.write_ns == "proj-own"
    assert scope.declared == ("proj-foreign",)


def test_receipt_carries_tag_source_provenance(tmp_path):
    project = tmp_path / "work" / "proj-a"
    project.mkdir(parents=True)
    registry = _registry(
        tmp_path / "projects.jsonl", [{"id": "proj-a", "workdir": str(project)}]
    )
    client = RecordingWireClient()
    provider = _provider(_root(tmp_path, registry), client)
    provider.initialize("sess-receipt", session_tags=dict(IDENTITY), cwd=str(project))

    receipts = client.calls_of("append_receipt")
    assert receipts, "scoped session must receipt"
    assert receipts[0]["receipt"]["tag_source"] == "session_tags+cwd_lookup"


# -- CLI refusal ------------------------------------------------------------


def test_cli_malformed_memory_tags_is_typed_refusal(tmp_path):
    args = argparse.Namespace(memory_tags="project", config_root=str(tmp_path))
    with pytest.raises(CliRefusal):
        fabric_cli._cmd_tag_arrival(args, None)


def test_cli_memory_tags_writes_nonce_and_prints_it(tmp_path):
    args = argparse.Namespace(
        memory_tags="project=proj-cli,grade=verified,chat_id=c,thread_id=t",
        config_root=str(tmp_path),
    )
    import io

    out = io.StringIO()
    code = fabric_cli._cmd_tag_arrival(args, out)
    assert code == 0
    payload = json.loads(out.getvalue())
    assert payload["status"] == "ok"
    assert payload["nonce"]
    pending = Path(tmp_path) / "pending-tags" / f"{payload['nonce']}.json"
    assert pending.exists()


# -- AC1 config surface -----------------------------------------------------


def test_profile_defaults_declare_the_cwd_registry_path(tmp_path):
    cfg = load_profile("coding", _root(tmp_path, None))
    assert cfg.tag_sources["projects_path"] == "~/.hermes/scheduler/projects.jsonl"


def test_unknown_tag_sources_key_fails_closed(tmp_path):
    root = _root(tmp_path, None)
    profile = Path(root) / "coding.yaml"
    profile.write_text(
        profile.read_text(encoding="utf-8").replace("  projects_path:", "  bogus_key:"),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="unknown tag_sources key"):
        load_profile("coding", root)


# -- AC2/AC4 hardenings (tier-2 judge findings, graded tree f78674b) ---------


def test_b_undeletable_nonce_yields_no_tags(tmp_path, monkeypatch):
    """AC2 single-use: if the nonce cannot be deleted it must NOT be consumed."""
    registry = _registry(tmp_path / "projects.jsonl", [])
    root = _root(tmp_path, registry)
    nonce = write_pending_nonce({**IDENTITY, "project": "proj-b"}, root)
    target = os.path.join(root, "pending-tags", f"{nonce}.json")
    real_remove = os.remove

    def deny(path, *a, **kw):
        if str(path) == target:
            raise PermissionError("delete denied")
        return real_remove(path, *a, **kw)

    monkeypatch.setattr(os, "remove", deny)
    assert consume_pending_nonce(root) is None, (
        "a nonce whose deletion failed was returned anyway — it is replayable"
    )


def test_b_existing_pending_dir_is_forced_private(tmp_path):
    """AC2: a pre-existing 0755 pending dir is re-secured to 0700; file is 0600."""
    root = _root(tmp_path, None)
    pending = Path(root) / "pending-tags"
    pending.mkdir(mode=0o755)
    os.chmod(pending, 0o755)

    nonce = write_pending_nonce({**IDENTITY, "project": "proj-b"}, root)
    assert oct(pending.stat().st_mode & 0o777) == oct(0o700)
    created = pending / f"{nonce}.json"
    assert oct(created.stat().st_mode & 0o777) == oct(0o600)


def test_precedence_blank_session_tag_blocks_lower_layers(tmp_path):
    """AC4: a SUPPLIED-but-blank session tag must not fall through to a file."""
    (tmp_path / ".memory-fabric.tags").write_text(
        "project=from-file\n", encoding="utf-8"
    )
    root = _root(tmp_path, None)

    tags, source = resolve_init_tags(
        {"session_tags": {"project": "   "}, "cwd": str(tmp_path)}, root
    )
    assert tags is not None
    assert source == "session_tags"
    assert tags.get("project", "missing") in ("", None), (
        f"lower layer filled a supplied-but-blank key: {tags!r}"
    )

    provider = _provider(root)
    provider.initialize("sess-blank", cwd=str(tmp_path))
    assert provider.session_grade is not None
    assert provider.session_grade.scoped is False


def test_precedence_blank_nonce_tag_blocks_declaration_file(tmp_path):
    """AC4: a blank project supplied by the nonce must not be backfilled."""
    (tmp_path / ".memory-fabric.tags").write_text(
        "project=from-file\n", encoding="utf-8"
    )
    root = _root(tmp_path, None)
    assert write_pending_nonce({"project": "   "}, root)

    tags, source = resolve_init_tags({"cwd": str(tmp_path)}, root)
    assert source == "pending_nonce"
    assert tags is not None
    assert tags.get("project", "missing") in ("", None), (
        f"declaration file backfilled a supplied-but-blank nonce key: {tags!r}"
    )


def test_precedence_blank_global_json_blocks_cwd_lookup(tmp_path):
    """AC4: a blank project in the global JSON must not fall through to cwd."""
    registry = _registry(
        tmp_path / "projects.jsonl",
        [{"id": "proj-here", "workdir": str(tmp_path)}],
    )
    root = _root(tmp_path, registry)
    (Path(root) / "session-tags.json").write_text(
        json.dumps({"project": " "}), encoding="utf-8"
    )

    tags, source = resolve_init_tags({"cwd": str(tmp_path)}, root)
    assert source == "declaration_file+declaration_refused"
    assert tags is not None
    assert tags.get("project", "missing") in ("", None), (
        f"cwd lookup backfilled a supplied-but-blank global key: {tags!r}"
    )


def test_c_blank_declaration_is_receipted_even_when_scoped(tmp_path):
    """AC5 (judge reproduction): explicit valid session tags + a nearest file
    with `project=` stays scoped by session_tags, and the unusable declaration
    is still visible in tag_source."""
    registry = _registry(
        tmp_path / "projects.jsonl",
        [{"id": "proj-here", "workdir": str(tmp_path)}],
    )
    root = _root(tmp_path, registry)
    (tmp_path / ".memory-fabric.tags").write_text("project=\n", encoding="utf-8")

    tags, source = resolve_init_tags(
        {
            "session_tags": {**IDENTITY, "project": "proj-explicit"},
            "cwd": str(tmp_path),
        },
        root,
    )
    assert source == "session_tags+declaration_refused", source
    assert tags is not None and tags.get("project") == "proj-explicit"

    provider = _provider(root)
    provider.initialize(
        "sess-c-marked",
        session_tags={**IDENTITY, "project": "proj-explicit"},
        cwd=str(tmp_path),
    )
    assert provider.session_grade is not None
    assert provider.session_grade.scoped is True
    assert provider.tag_source == "session_tags+declaration_refused"


def test_a_root_registry_entry_matches_descendants(tmp_path):
    """AC1 (task-complete judge reproduction): a registry entry for the
    filesystem root is the longest-prefix fallback for cwds under it, and a
    deeper entry still wins."""
    registry = _registry(
        tmp_path / "projects.jsonl",
        [
            {"id": "proj-root", "workdir": "/"},
            {"id": "proj-deep", "workdir": str(tmp_path / "sub")},
        ],
    )
    root = _root(tmp_path, registry)

    tags, source = resolve_init_tags(
        {"cwd": str(tmp_path / "sub" / "deeper")},
        root,
        projects_path=str(registry),
    )
    assert source == "cwd_lookup"
    assert tags is not None and tags.get("project") == "proj-deep"

    tags, source = resolve_init_tags(
        {"cwd": str(tmp_path / "other")}, root, projects_path=str(registry)
    )
    assert source == "cwd_lookup"
    assert tags is not None and tags.get("project") == "proj-root"


# -- AC2/AC6: malformed --memory-tags at the CLI BOUNDARY -------------------
#
# Main's helper-level tests above call ``_cmd_tag_arrival`` directly; the
# shipped defect class lives one layer out, in how ``main``/``_dispatch``
# surfaces a ``CliRefusal``. These arms drive ``cli.main`` — the real
# process boundary — so a traceback or a silently-coerced subset cannot
# hide behind a helper that was never reached.


@pytest.mark.parametrize("raw", ["project", "a,,b", "k=v,", "k=", "=v", "a=b,,c=d"])
def test_cli_malformed_memory_tags_exits_typed_no_traceback_no_file(tmp_path, raw):
    """Malformed input exits 2 with exactly one typed JSON refusal — never an
    uncaught ``CliRefusal`` traceback, and never a coerced subset written to
    disk (an empty chunk must refuse the whole argument, not be skipped)."""
    out = io.StringIO()
    rc = fabric_cli.main(
        ["--config-root", str(tmp_path), "--memory-tags", raw, "status"], out=out
    )

    assert rc == 2, f"{raw!r} must be a typed usage refusal"
    text = out.getvalue()
    assert "Traceback" not in text
    payload = json.loads(text)  # raises if stdout is not exactly one JSON object
    assert payload["status"] == "error" and payload["ok"] is False
    assert payload["code"] == "USAGE"
    assert not (tmp_path / "pending-tags").exists(), "no file on refusal"


def test_cli_well_formed_memory_tags_exits_zero_with_nonce(tmp_path):
    """The positive control on the same boundary: a well-formed flag exits 0,
    the printed nonce names a real pending-tag file, and exactly one nonce
    file was written."""
    out = io.StringIO()
    rc = fabric_cli.main(
        [
            "--config-root",
            str(tmp_path),
            "--memory-tags",
            "project=proj-cli,grade=verified,chat_id=c,thread_id=t",
            "status",
        ],
        out=out,
    )

    assert rc == 0
    payload = json.loads(out.getvalue())
    assert payload["status"] == "ok" and payload["nonce"]
    pending = tmp_path / "pending-tags"
    nonce_files = list(pending.glob("*.json"))
    assert len(nonce_files) == 1, "exactly one pending-tag file"
    assert (pending / f"{payload['nonce']}.json").is_file()
