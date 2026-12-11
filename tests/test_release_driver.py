"""Release dirty-tree gate: transient untracked evidence is the sole exception."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

DRIVER = Path(__file__).resolve().parents[1] / "scripts" / "release.sh"


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    executable = shutil.which("git")
    if executable is None:
        pytest.skip("git executable unavailable in this environment")
    return subprocess.run(
        [executable, "-c", "core.hooksPath=/dev/null", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def release_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy2(DRIVER, repo / "scripts" / "release.sh")
    (repo / "pyproject.toml").write_text('version = "1.0.0"\n')
    (repo / "product.py").write_text("VALUE = 1\n")
    tracked = repo / ".coding-hermes/evidence/tracked/record.txt"
    tracked.parent.mkdir(parents=True)
    tracked.write_text("original\n")
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(
        repo,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-qm",
        "fixture",
    )
    git(repo, "tag", "v1.0.0")
    return repo


def run_driver(repo: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "RELEASE_TAG": "v1.0.0", "RELEASE_DRY_RUN": "1"}
    return subprocess.run(
        ["bash", "scripts/release.sh"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
    )


def test_untracked_evidence_is_admitted_but_product_change_is_refused(
    release_repo: Path,
) -> None:
    evidence = release_repo / ".coding-hermes/evidence/transient run/result.txt"
    evidence.parent.mkdir(parents=True)
    evidence.write_text("scratch\n")
    assert (
        ".coding-hermes/evidence/" in git(release_repo, "status", "--porcelain").stdout
    )
    admitted = run_driver(release_repo)
    assert "tag v1.0.0 already exists" in admitted.stderr, admitted.stderr
    assert "working tree is dirty" not in admitted.stderr

    (release_repo / "product.py").write_text("VALUE = 2\n")
    git(release_repo, "add", "product.py")
    refused = run_driver(release_repo)
    assert refused.returncode == 2
    assert "working tree is dirty" in refused.stderr
    assert "product.py" in refused.stderr


def test_tracked_evidence_and_other_untracked_files_are_refused(
    release_repo: Path,
) -> None:
    tracked = release_repo / ".coding-hermes/evidence/tracked/record.txt"
    tracked.write_text("modified\n")
    refused = run_driver(release_repo)
    assert refused.returncode == 2
    assert ".coding-hermes/evidence/tracked/record.txt" in refused.stderr
    assert "working tree is dirty" in refused.stderr
    tracked.write_text("original\n")

    (release_repo / "untracked.txt").write_text("product dirt\n")
    refused = run_driver(release_repo)
    assert refused.returncode == 2
    assert "untracked.txt" in refused.stderr
    assert "working tree is dirty" in refused.stderr
