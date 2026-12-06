"""MFP-044: preload taxonomy + idempotent project seeder (offline tests).

Every test here is bind-free: the network audit hook in ``tests/conftest.py``
forbids sockets, and the seeder's wire is either a duck-typed fake or a
function seam. Since INT-CI-001 the fixtures are also git-free: the clean CI
container has no ``git`` binary, so repository fixtures are ``.git``-marked
directories with fabricated sha-shaped commits and the commit-existence seam
is stubbed (``commit_seam``). The live proof lives outside the suite (scratch
probes recorded in the committed evidence manifest).

Coverage map (AC -> test):
  AC1  test_taxonomy_* , test_unknown_kind_*, test_normative_doc_matches_the_code
  AC2  test_discovery_*
  AC3  test_cli_dry_run_manifest_has_no_mutation
  AC5  test_apply_is_idempotent_by_content_hash, ..._changed_source_adds_a_revision
  AC6  test_denylist_*, test_main_fails_closed_on_a_denylisted_plan
  AC7  test_verify_*
  AC8  test_manifest_lists_empty_projects_with_a_reason
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest

from memory_fabric import record_contract
from memory_fabric.client import FabricRefused
from scripts import preload_projects as pp

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# fixtures: a synthetic registry + real repositories (no wire, no network)
# ---------------------------------------------------------------------------


def _registry(path: Path, rows: list[tuple[str, str, int]]) -> Path:
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE projects (name TEXT PRIMARY KEY, workdir TEXT, enabled INTEGER)"
    )
    db.executemany("INSERT INTO projects VALUES (?, ?, ?)", rows)
    db.commit()
    db.close()
    return path


def _repo(root: Path, name: str, board: list[dict] | None = None) -> Path:
    workdir = root / name
    (workdir / ".git").mkdir(parents=True)
    (workdir / "README.md").write_text(
        f"# {name}\n\nA real project readme.\n", encoding="utf-8"
    )
    docs = workdir / "docs"
    docs.mkdir()
    (docs / "design.md").write_text("# Design\n\nHow it works.\n", encoding="utf-8")
    if board is not None:
        bb = workdir / pp.BOARD_REL
        bb.parent.mkdir(parents=True)
        bb.write_text(
            "".join(json.dumps(row) + "\n" for row in board), encoding="utf-8"
        )
    return workdir


def _completed_row(
    board_id: str,
    commit: str,
    *,
    title: str = "a finished task",
    updated_at: str = "2026-12-01T00:00:00Z",
    **extra,
) -> dict:
    return {
        "id": board_id,
        "title": title,
        "status": "complete",
        "type": "task",
        "commit_hash": commit,
        "updated_at": updated_at,
        **extra,
    }


class FakeWriter:
    """In-memory stand-in for ``ScopedWriter`` (create/revision/read)."""

    def __init__(self, *, fail_create_with: str = "") -> None:
        self.records: dict[tuple[str, str], dict] = {}
        self.calls: list[tuple[str, str, str]] = []
        self.fail_create_with = fail_create_with

    def read(self, namespace: str, record_id: str):
        self.calls.append(("GET", namespace, record_id))
        stored = self.records.get((namespace, record_id))
        return dict(stored) if stored is not None else None

    def create(self, record: pp.PlannedRecord):
        self.calls.append(("POST", record.namespace, record.record_id))
        if self.fail_create_with:
            raise FabricRefused("scoped_record", self.fail_create_with, 409, "forced")
        stored = {
            "record_id": record.record_id,
            "namespace": record.namespace,
            "kind": record.store_kind,
            "content": record.content,
            "revision": 1,
            "persisted": True,
            "receipt_id": f"receipt-{record.record_id}-1",
        }
        self.records[(record.namespace, record.record_id)] = stored
        return dict(stored)

    def update(self, record: pp.PlannedRecord, expected_revision: int):
        self.calls.append(("PATCH", record.namespace, record.record_id))
        stored = self.records[(record.namespace, record.record_id)]
        assert stored["revision"] == expected_revision
        envelope = json.loads(record.content)
        stored.update(
            {
                "content": record.content,
                "revision": expected_revision + 1,
                "supersedes": envelope["supersedes"],
            }
        )
        return dict(stored)


def _fixture_sha(name: str) -> str:
    """A deterministic, sha-shaped (but fabricated) commit id for a fixture."""
    return hashlib.sha256(name.encode("utf-8")).hexdigest()


def _git_repo(
    root: Path, name: str, board_builder: Callable[[str], list[dict]]
) -> tuple[Path, str]:
    """A repository fixture whose board cites one commit sha.

    Hermetic on purpose (INT-CI-001): no ``git`` binary is invoked. The clean
    CI container has no git, and the suite must behave identically there and
    on the dev host, so the repository is a ``.git``-marked directory and the
    board cites a fabricated (sha-shaped) commit; the commit-existence seam is
    stubbed by the ``commit_seam`` fixture on every code path that consumes it.
    """
    workdir = _repo(root, name, board_builder(_fixture_sha(name)))
    return workdir, _fixture_sha(name)


@pytest.fixture
def commit_seam(monkeypatch):
    """Stub the module-level commit-existence seam for ``pp.main`` runs.

    Hermeticity (INT-CI-001): the real ``commit_exists`` shells out to
    ``git cat-file``, which cannot exist in a clean CI container. The seam
    accepts exactly the fixture shas registered with it and nothing else.
    """
    accepted: set[str] = set()
    monkeypatch.setattr(pp, "commit_exists", lambda _workdir, sha: sha in accepted)
    return accepted.add


# ---------------------------------------------------------------------------
# AC1: normative taxonomy
# ---------------------------------------------------------------------------


def test_taxonomy_declares_the_eight_fields_in_order():
    assert tuple(pp.PreloadRecord.__dataclass_fields__) == (
        "kind",
        "domain",
        "source",
        "status",
        "revision",
        "effective_at",
        "supersedes",
        "owner",
    )


def test_taxonomy_kinds_are_the_store_enum_plus_unclassified():
    assert pp.TAXONOMY_KINDS == (*record_contract.RECORD_KINDS, "unclassified")
    assert set(record_contract.LIFECYCLE_RECORD_KINDS) <= set(
        record_contract.RECORD_KINDS
    )


def test_unknown_kind_is_stored_as_unclassified_never_inferred():
    assert pp.classify("completed") == "completed"
    assert pp.classify("lesson") == "lesson"
    for declared in (None, "", "   ", "spec_packet", "decision", "COMPLETED", 7):
        assert pp.classify(declared) == "unclassified"
    assert pp.store_kind("unclassified") == "raw_note"
    assert pp.store_kind("completed") == "completed"


def test_normative_doc_matches_the_code():
    """AC1: the taxonomy is normative in docs AND code, in lockstep."""
    doc = (REPO_ROOT / "docs/preload-taxonomy.md").read_text(encoding="utf-8")
    for name in pp.PreloadRecord.__dataclass_fields__:
        assert f"`{name}`" in doc, f"docs/preload-taxonomy.md omits field {name!r}"
    kind_block = doc.split("```")[1]
    for kind in record_contract.RECORD_KINDS:
        assert kind in kind_block, f"the normative kind block omits {kind!r}"
    assert pp.UNCLASSIFIED in doc
    assert "never inferred from prose" in doc
    profiles = (REPO_ROOT / "docs/profiles.md").read_text(encoding="utf-8")
    assert "all nine record kinds" in profiles
    assert "all six record kinds" not in profiles
    driver = (REPO_ROOT / "DRIVER.md").read_text(encoding="utf-8")
    enum_row = next(
        line for line in driver.splitlines() if line.startswith("| `kind` |")
    )
    for kind in record_contract.RECORD_KINDS:
        assert kind in enum_row, f"DRIVER.md kind enum omits {kind!r}"


def test_plan_never_promotes_prose_into_a_kind(tmp_path):
    workdir = _repo(tmp_path, "demo")
    row = _completed_row("D-1", "a" * 40, kind="spec_packet")
    record = pp.plan_board_record("demo", "demo", row)
    assert record is not None
    assert record.classification == "unclassified"
    assert record.store_kind == "raw_note"
    envelope = json.loads(record.content)
    assert envelope["kind"] == "unclassified"
    assert envelope["status"] == pp.VERIFIED
    assert workdir.is_dir()


# ---------------------------------------------------------------------------
# denylist (AC6)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/tmp/repo/README.md",
        "/home/x/scratch/repo/doc.md",
        "/home/x/repo/tests/a.md",
        "/home/x/repo/fixtures/a.md",
        "/home/x/.hermes/stand-in/perf/boardctl/x.md",
        "/home/x/.hermes/sync-workdirs/helios-sync/x.md",
        "/home/x/repo/docs/evidence/a.md",
    ],
)
def test_denied_path_covers_fixtures_scratch_and_standins(path):
    assert pp.denied_path(path) is True


@pytest.mark.parametrize(
    "path",
    [
        "/home/x/repo/README.md",
        "/home/x/repo/docs/design.md",
        # A temp-named parent deeper in the tree is NOT a scratch root: the
        # test runner's own tmp tree must stay seedable (precision, not luck).
        "/mnt/ssd/tmp/pytest-of-kara/x/README.md",
    ],
)
def test_denied_path_allows_real_project_documents(path):
    assert pp.denied_path(path) is False


@pytest.mark.parametrize(
    "path",
    [
        # INT-CI-001: in CI containers pytest's tmp root IS the system temp
        # root (/tmp/pytest-of-<user>), and its fixtures are real repos.
        "/tmp/pytest-of-runner/pytest-0/test_x0/good/README.md",
        "/tmp/pytest-of-kara/good",
        "/TMP/pytest-of-root/x",
    ],
)
def test_denied_path_allows_the_pytest_tree_on_a_temp_root(path):
    assert pp.denied_path(path) is False


def test_denied_path_still_applies_other_rules_inside_the_pytest_tree():
    assert pp.denied_path("/tmp/pytest-of-runner/x/.hermes/stand-in/y") is True
    assert pp.denied_path("/tmp/pytest-of-runner/x/scratch/y") is True


def test_discovery_seeds_a_repo_under_a_ci_style_temp_root(tmp_path):
    """INT-CI-001 regression: discovery is independent of where temp is mounted.

    A registry row whose workdir resolves under pytest's managed tree at the
    system temp root (the CI container shape, ``/tmp/pytest-of-<user>/...``)
    must be discovered, not denied as a scratch checkout. The fixture builds
    that real shape at the live system temp root and removes it afterwards.
    """
    base = Path(tempfile.gettempdir()) / f"pytest-of-intci001-{os.getpid()}"
    workdir = base / "repro" / "ci-like"
    workdir.mkdir(parents=True)
    (workdir / ".git").mkdir()
    board = workdir / pp.BOARD_REL
    board.parent.mkdir(parents=True)
    board.write_text(
        json.dumps(_completed_row("C-1", "c" * 40)) + "\n", encoding="utf-8"
    )
    try:
        projects, excluded = pp.discover_projects(
            [pp.RegistryRow("ci-like", str(workdir), True)],
            exists=lambda _w, _c: True,
            with_docs=False,
        )
        assert excluded == []
        assert [p.name for p in projects] == ["ci-like"]
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_commit_exists_is_fail_closed_on_a_malformed_sha(monkeypatch):
    """A sha the regex rejects never reaches the git subprocess at all."""
    calls: list[list[str]] = []

    def fake_run(argv, **_kwargs):
        calls.append(argv)

        class Proc:
            returncode = 0

        return Proc()

    monkeypatch.setattr(pp.subprocess, "run", fake_run)
    assert pp.commit_exists(Path("/anywhere"), "not-a-sha") is False
    assert pp.commit_exists(Path("/anywhere"), "") is False
    assert pp.commit_exists(Path("/anywhere"), "A" * 40) is False  # uppercase: no
    assert calls == []
    assert pp.commit_exists(Path("/anywhere"), "a" * 40) is True
    assert len(calls) == 1


@pytest.mark.parametrize(
    "name",
    ["smoke-test-project", "boardctl-standin", "fixture-lane", "scratch-lane"],
)
def test_denied_name_excludes_standins_and_fixtures(name):
    assert pp.denied_name(name) is True


def test_denied_content_names_the_rule_and_never_echoes_the_secret():
    secret = "sk-live-" + "A1b2C3d4E5f6G7h8"
    reason = pp.denied_content(f'{{"note": "{secret}"}}')
    assert reason.startswith("denied content rule")
    assert secret not in reason
    assert pp.denied_content('{"note": "ordinary content"}') == ""


def test_denylist_findings_fail_the_run_before_any_write(tmp_path, commit_seam):
    workdir, sha = _git_repo(
        tmp_path,
        "demo",
        lambda commit: [
            _completed_row(
                "D-1", commit, title="leak " + "sk-" + "live-" + "A1b2C3d4E5f6G7h8"
            )
        ],
    )
    commit_seam(sha)
    registry = _registry(tmp_path / "scheduler.db", [("demo", str(workdir), 1)])
    token_file = tmp_path / "token.json"
    token_file.write_text(json.dumps({"token": "t"}), encoding="utf-8")
    out = tmp_path / "manifest.json"
    code = pp.main(
        [
            "--registry",
            str(registry),
            "--apply",
            "--token-file",
            str(token_file),
            "--manifest",
            str(out),
        ]
    )
    assert code == pp.EXIT_DENYLIST
    manifest = json.loads(out.read_text(encoding="utf-8"))
    assert manifest["mode"] == "apply"
    assert manifest["denylist_findings"]
    # Nothing was created: the failure happens before the writer runs.
    assert manifest["totals"]["created"] == 0
    assert manifest["totals"]["revised"] == 0


# ---------------------------------------------------------------------------
# AC2: active-project discovery
# ---------------------------------------------------------------------------


def test_namespace_derivation_is_fail_closed():
    assert pp.namespace_for("memory-fabric-foreman") == "memory-fabric-foreman"
    assert pp.namespace_for("Kobayashi-Maru") == "kobayashi-maru"
    assert pp.namespace_for("spec.lang") == "spec-lang"
    assert pp.namespace_for("  Weird  Name!!  ") == "weird-name"
    long = pp.namespace_for("x" * 300)
    assert len(long) <= 128 and pp.NAMESPACE_RE.fullmatch(long)
    with pytest.raises(ValueError):
        pp.namespace_for("...")


def test_discovery_excludes_non_repositories_standins_and_empty_boards(tmp_path):
    good = _repo(tmp_path, "good", [_completed_row("G-1", "c" * 40)])
    standin = _repo(tmp_path, "boardctl-standin", [_completed_row("S-1", "d" * 40)])
    no_board = _repo(tmp_path, "no-board")
    empty = _repo(tmp_path, "empty", [{"id": "E-1", "status": "pending"}])
    not_repo = tmp_path / "not-repo"
    not_repo.mkdir()
    rows = [
        pp.RegistryRow("good", str(good), True),
        pp.RegistryRow("boardctl-standin", str(standin), True),
        pp.RegistryRow("no-board", str(no_board), True),
        pp.RegistryRow("empty", str(empty), True),
        pp.RegistryRow("not-repo", str(not_repo), True),
        pp.RegistryRow("disabled", str(good), False),
    ]
    projects, excluded = pp.discover_projects(rows, exists=lambda _w, _c: True)
    assert [p.name for p in projects] == ["good"]
    reasons = {row["name"]: row["reason"] for row in excluded}
    assert "denylisted" in reasons["boardctl-standin"]
    assert "not a real repository" in reasons["not-repo"]
    assert "no JSONL board" in reasons["no-board"]
    assert "no completed board row" in reasons["empty"]


def test_discovery_dedupes_lanes_sharing_one_workdir_and_skips_unverified_rows(
    tmp_path,
):
    workdir = _repo(
        tmp_path,
        "shared",
        [
            _completed_row("S-1", "", title="no commit"),
            _completed_row("S-2", "f" * 40, updated_at="2026-11-01T00:00:00Z"),
            _completed_row("S-3", "e" * 40, updated_at="2026-12-01T00:00:00Z"),
        ],
    )
    rows = [
        pp.RegistryRow("shared-foreman", str(workdir), True),
        pp.RegistryRow("shared-qa", str(workdir), True),
    ]
    projects, excluded = pp.discover_projects(
        rows, exists=lambda _w, sha: sha == "e" * 40, records_per_project=5
    )
    assert excluded == []
    assert len(projects) == 1  # one resolved workdir == one preload unit
    project = projects[0]
    assert project.name == "shared-qa"  # canonical = shortest lane name
    assert [record.board_id for record in project.planned] == ["S-3", "docs:index"]
    assert any("S-1" in refusal for refusal in project.refusals)


def test_discovery_excludes_a_namespace_collision(tmp_path):
    upper = _repo(tmp_path, "SpecLang", [_completed_row("U-1", "a" * 40)])
    lower = _repo(tmp_path, "speclang", [_completed_row("L-1", "b" * 40)])
    rows = [
        pp.RegistryRow("SpecLang", str(upper), True),
        pp.RegistryRow("speclang", str(lower), True),
    ]
    projects, excluded = pp.discover_projects(rows, exists=lambda _w, _c: True)
    assert len(projects) == 1
    assert any("namespace collision" in row["reason"] for row in excluded)


def test_manifest_lists_empty_projects_with_a_reason(tmp_path):
    workdir = _repo(tmp_path, "silent", [_completed_row("X-1", "")])
    rows = [pp.RegistryRow("silent", str(workdir), True)]
    projects, _ = pp.discover_projects(
        rows, exists=lambda _w, _c: False, with_docs=False
    )
    manifest = pp.build_manifest(
        projects,
        [],
        mode="dry-run",
        registry="r",
        base_url="u",
        records_per_project=3,
        with_docs=False,
        token_supplied=False,
    )
    assert manifest["totals"]["empty_projects"] == 1
    assert projects[0].planned == []
    assert projects[0].refusals


# ---------------------------------------------------------------------------
# AC3: dry-run manifest, no mutation
# ---------------------------------------------------------------------------


def test_cli_dry_run_manifest_has_no_mutation(tmp_path, commit_seam):
    workdir, sha = _git_repo(
        tmp_path, "demo", lambda commit: [_completed_row("D-1", commit)]
    )
    commit_seam(sha)
    registry = _registry(tmp_path / "scheduler.db", [("demo", str(workdir), 1)])
    out = tmp_path / "manifest.json"
    code = pp.main(["--registry", str(registry), "--manifest", str(out)])
    assert code == pp.EXIT_OK
    manifest = json.loads(out.read_text(encoding="utf-8"))
    assert manifest["mode"] == "dry-run"
    assert manifest["totals"]["projects"] == 1
    assert manifest["totals"]["planned_writes"] == 2  # one row + doc index
    assert manifest["totals"]["refusals"] == 0
    assert manifest["duplicates_measured"] is False
    assert manifest["totals"]["duplicates"] is None
    project = manifest["projects"][0]
    assert project["namespace"] == "demo"
    assert project["workdir"] == str(workdir.resolve())
    assert project["docs"] == ["README.md", "docs/design.md"]
    assert {row["kind"] for row in project["planned_writes"]} == {"completed", "prd"}
    assert project["planned_writes"][0]["commit"] == sha


# ---------------------------------------------------------------------------
# AC5: idempotency by content hash
# ---------------------------------------------------------------------------


def _projects_with(tmp_path: Path, row: dict) -> list[pp.ProjectPlan]:
    workdir = _repo(tmp_path, "demo", [row])
    projects, _ = pp.discover_projects(
        [pp.RegistryRow("demo", str(workdir), True)],
        exists=lambda _w, _c: True,
        with_docs=False,
    )
    return projects


def test_apply_is_idempotent_by_content_hash(tmp_path):
    projects = _projects_with(tmp_path, _completed_row("D-1", "a" * 40))
    writer = FakeWriter()
    actions: list[dict] = []
    first = pp.apply_plans(projects, writer, actions)
    assert first.created == 1 and first.revised == 0 and first.duplicates == 0
    second = pp.apply_plans(projects, writer, actions)
    assert second.created == 0 and second.revised == 0 and second.duplicates == 1
    assert len(writer.records) == 1
    post_calls = [call for call in writer.calls if call[0] != "GET"]
    assert len(post_calls) == 1  # exactly one write, ever


def test_apply_changed_source_adds_a_revision_not_a_duplicate(tmp_path):
    projects = _projects_with(tmp_path, _completed_row("D-1", "a" * 40))
    writer = FakeWriter()
    actions: list[dict] = []
    pp.apply_plans(projects, writer, actions)
    changed = _projects_with(
        tmp_path / "second", _completed_row("D-1", "a" * 40, title="retitled")
    )
    second = pp.apply_plans(changed, writer, actions)
    assert second.created == 0 and second.revised == 1
    stored = writer.records[("demo", changed[0].planned[0].record_id)]
    stored_envelope = json.loads(stored["content"])
    assert stored["revision"] == 2
    assert stored_envelope["supersedes"] == "1"
    assert stored_envelope["title"] == "retitled"


def test_apply_adopts_a_409_record_exists_as_a_duplicate(tmp_path):
    projects = _projects_with(tmp_path, _completed_row("D-1", "a" * 40))
    writer = FakeWriter(fail_create_with="RECORD_EXISTS")
    writer.records[("demo", projects[0].planned[0].record_id)] = {
        "record_id": projects[0].planned[0].record_id,
        "namespace": "demo",
        "kind": "completed",
        "content": projects[0].planned[0].content,
        "revision": 1,
    }
    actions: list[dict] = []
    totals = pp.apply_plans(projects, writer, actions)
    assert totals.created == 0 and totals.duplicates == 1


def test_apply_does_not_swallow_other_wire_refusals(tmp_path):
    projects = _projects_with(tmp_path, _completed_row("D-1", "a" * 40))
    writer = FakeWriter(fail_create_with="FORBIDDEN")
    with pytest.raises(FabricRefused):
        pp.apply_plans(projects, writer, [])


# ---------------------------------------------------------------------------
# AC7: verification read-back + keyword recall
# ---------------------------------------------------------------------------


def test_verify_reports_record_and_recall_evidence(tmp_path, monkeypatch):
    projects = _projects_with(tmp_path, _completed_row("D-1", "a" * 40))
    writer = FakeWriter()
    pp.apply_plans(projects, writer, [])

    def fake_recall(base_url, token, namespace, query, limit=5):
        record_id = projects[0].planned[0].record_id
        return [{"id": "mem-1", "key": f"/fabric/scoped/{record_id}", "score": 0.42}]

    monkeypatch.setattr(
        pp,
        "recall_hits",
        lambda base_url, token, namespace, query, limit=5: fake_recall(
            base_url, token, namespace, query, limit
        ),
    )
    record_checks, recall_checks = pp.verify_plans(
        projects, writer, base_url="http://127.0.0.1:3000", token="t"
    )
    assert record_checks[0]["found"] is True
    assert record_checks[0]["source_hash_matches"] is True
    assert record_checks[0]["kind"] == "completed"
    assert recall_checks[0]["query"] == "D-1"
    assert recall_checks[0]["found"] is True
    assert recall_checks[0]["score"] == 0.42


def test_verify_flags_a_missing_recall_match(tmp_path, monkeypatch):
    projects = _projects_with(tmp_path, _completed_row("D-1", "a" * 40))
    writer = FakeWriter()
    pp.apply_plans(projects, writer, [])
    monkeypatch.setattr(pp, "recall_hits", lambda *a, **k: [])
    _, recall_checks = pp.verify_plans(
        projects, writer, base_url="http://127.0.0.1:3000", token="t"
    )
    assert recall_checks[0]["found"] is False


# ---------------------------------------------------------------------------
# planning details
# ---------------------------------------------------------------------------


def test_doc_index_records_path_hash_and_size_but_never_prose(tmp_path):
    workdir = _repo(tmp_path, "demo")
    record = pp.plan_docs_record("demo", "demo", workdir, pp.project_documents(workdir))
    assert record is not None
    assert (record.store_kind, record.classification) == ("prd", "prd")
    envelope = json.loads(record.content)
    assert [doc["path"] for doc in envelope["documents"]] == [
        "README.md",
        "docs/design.md",
    ]
    assert all(len(doc["sha256"]) == 64 for doc in envelope["documents"])
    assert all(set(doc) == {"path", "sha256", "bytes"} for doc in envelope["documents"])
    assert '"headings"' not in record.content


def test_planned_body_carries_provenance_and_a_snapshot_hash(tmp_path):
    projects = _projects_with(tmp_path, _completed_row("D-1", "a" * 40))
    record = projects[0].planned[0]
    body = record.body("create")
    envelope = json.loads(record.content)
    assert envelope["source"] == f"board:{pp.BOARD_REL}#D-1"
    assert envelope["commit"] == "a" * 40
    assert envelope["status"] == pp.VERIFIED
    assert body["sources"][0]["snapshot_hash"] == record.source_hash
    assert body["kind"] == "completed"
    assert body["project_ns"] == "demo"
    assert record_contract.RECORD_ID_RE.fullmatch(record.record_id)


def test_content_stays_under_the_store_cap(tmp_path):
    projects = _projects_with(
        tmp_path, _completed_row("D-1", "a" * 40, title="x" * 4000)
    )
    for record in projects[0].planned:
        assert not record_contract.over_cap({"content": record.content})
