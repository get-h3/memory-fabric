"""Release tree gate admits only untracked wave manifest JSON files."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

DRIVER = Path(__file__).resolve().parents[1] / "scripts" / "release.sh"


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    # The stock python:3.12-slim container gate image ships no git binary; the
    # sibling driver tests declare the same skip (RELEASE-014 posture), so this
    # module skips identically instead of erroring inside the container arm.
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
    shutil.copy2(DRIVER, repo / "scripts/release.sh")
    (repo / "pyproject.toml").write_text('version = "1.0.0"\n')
    (repo / "product.py").write_text("VALUE = 1\n")
    tracked = repo / ".coding-hermes/waves/tracked.json"
    tracked.parent.mkdir(parents=True)
    tracked.write_text("{}\n")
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
    return repo


def run_driver(repo: Path, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    # The build stub exits with a distinct code, proving the driver reached it.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    uv = bin_dir / "uv"
    uv.write_text("#!/bin/sh\necho BUILD_REACHED\nexit 42\n")
    uv.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "RELEASE_TAG": "v1.0.0",
        "RELEASE_DRY_RUN": "1",
        "RELEASE_SKIP_CONTAINER_GATE": "1",
        "RELEASE_OUT_DIR": str(tmp_path / "out"),
    }
    return subprocess.run(
        ["bash", "scripts/release.sh"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
    )


def test_wave_manifest_admitted_but_real_dirt_refused(
    release_repo: Path, tmp_path: Path
) -> None:
    wave = release_repo / ".coding-hermes/waves/manifest with spaces.json"
    wave.write_text("{}\n")
    assert (
        ".coding-hermes/waves/manifest with spaces.json"
        in git(release_repo, "status", "--porcelain", "--untracked-files=all").stdout
    )
    admitted = run_driver(release_repo, tmp_path)
    assert admitted.returncode == 42
    assert "BUILD_REACHED" in admitted.stdout
    assert wave.exists()
    assert (
        ".coding-hermes/waves/manifest with spaces.json"
        in git(release_repo, "status", "--porcelain", "--untracked-files=all").stdout
    )

    (release_repo / "product.py").write_text("VALUE = 2\n")
    refused = run_driver(release_repo, tmp_path)
    assert refused.returncode == 2
    assert "working tree is dirty" in refused.stderr
    assert "product.py" in refused.stderr

    (release_repo / "product.py").write_text("VALUE = 1\n")
    (release_repo / ".coding-hermes/waves/tracked.json").write_text(
        '{"changed": true}\n'
    )
    refused = run_driver(release_repo, tmp_path)
    assert refused.returncode == 2
    assert ".coding-hermes/waves/tracked.json" in refused.stderr

    (release_repo / ".coding-hermes/waves/tracked.json").write_text("{}\n")
    (release_repo / ".coding-hermes/waves/not-a-manifest.txt").write_text("dirt\n")
    refused = run_driver(release_repo, tmp_path)
    assert refused.returncode == 2
    assert ".coding-hermes/waves/not-a-manifest.txt" in refused.stderr
