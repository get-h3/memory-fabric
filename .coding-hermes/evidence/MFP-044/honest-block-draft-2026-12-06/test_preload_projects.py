"""Normative preload taxonomy and deliberately fail-closed preflight tests."""

from pathlib import Path

from scripts.preload_projects import KINDS, Taxonomy, classify, denied


def test_unknown_kind_is_not_inferred():
    assert classify("completed") == "completed"
    assert classify("this prose describes a completed task") == "unclassified"
    assert classify("future-kind") == "unclassified"
    assert "unclassified" in KINDS


def test_taxonomy_fields():
    assert tuple(Taxonomy.__dataclass_fields__) == (
        "kind",
        "domain",
        "source",
        "status",
        "revision",
        "effective_at",
        "supersedes",
        "owner",
    )


def test_denied_paths():
    for name in (
        "/tmp/repo/README.md",
        "/home/a/scratch/repo/doc.md",
        "/home/a/repo/tests/a.md",
        "/home/a/repo/fixtures/a.md",
        "/home/a/repo/test_foo.md",
        "/home/a/repo/.env.example",
        "/home/a/.hermes/stand-in/repo/.git",
    ):
        assert denied(Path(name)), name
    assert not denied(Path("/home/a/repo/docs/README.md"))
