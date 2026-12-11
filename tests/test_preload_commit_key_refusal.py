"""Board commit field diagnostics and the supported field's happy path."""

import json

import pytest

from scripts import preload_projects as pp


SHA = "a1b2c3d4" * 5


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path, monkeypatch):
    """Use an explicit, isolated profile rather than host configuration."""
    (tmp_path / "coding.yaml").write_text(
        "profile: coding\nprojects: {}\n", encoding="utf-8"
    )
    monkeypatch.setenv("MEMORY_FABRIC_CONFIG_ROOT", str(tmp_path))


def _discover(tmp_path, row):
    repo = tmp_path / "project"
    (repo / ".git").mkdir(parents=True)
    board = repo / pp.BOARD_REL
    board.parent.mkdir(parents=True)
    board.write_text(json.dumps(row) + "\n", encoding="utf-8")
    calls = []

    def exists(workdir, sha):
        calls.append((workdir, sha))
        return sha == SHA

    projects, excluded = pp.discover_projects(
        [pp.RegistryRow("project", str(repo), True)],
        with_docs=False,
        exists=exists,
        allowed_roots=(tmp_path,),
    )
    assert excluded == []
    assert len(projects) == 1
    return projects[0], calls, repo


def test_wrong_commit_key_refusal_names_required_field(tmp_path):
    row = {"id": "GAP-001", "title": "Finished", "status": "complete", "commit": SHA}
    project, calls, _ = _discover(tmp_path, row)
    assert project.planned == []
    assert calls == []
    assert any(
        "GAP-001" in reason and "commit_hash" in reason for reason in project.refusals
    )
    assert not any("without a commit" in reason for reason in project.refusals)


def test_commit_hash_row_resolves_and_is_planned(tmp_path):
    row = {
        "id": "GAP-001",
        "title": "Finished",
        "status": "complete",
        "commit_hash": SHA,
    }
    project, calls, repo = _discover(tmp_path, row)
    assert calls == [(repo.resolve(), SHA)]
    assert project.refusals == []
    assert len(project.planned) == 1
    assert project.planned[0].commit == SHA
    assert json.loads(project.planned[0].content)["commit"] == SHA
