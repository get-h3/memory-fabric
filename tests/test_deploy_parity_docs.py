"""MFP-053: the deploy-parity docs must name the automated check, and the
check itself must actually work.

docs/deploy-parity.md §7 documents the automated parity surfaces (host
wrapper, CI job legs, escape-hatch marker). This module binds the docs to the
artifacts: a renamed/deleted wrapper, a lost doc mention, or a non-executable
script fails the suite — the same silent-drift class the check exists to
catch. The wrapper is additionally exercised end-to-end (GREEN parity, RED
corruption, escape-hatch semantics) against throwaway trees, so the live
deploy directory is never touched by the suite (same rule as
test_sync_plugin_deploy.py).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS_PARITY = REPO / "docs" / "deploy-parity.md"
WRAPPER = REPO / "scripts" / "check_deploy_parity.sh"
SYNC = REPO / "scripts" / "sync_plugin_deploy.py"

# Far-future/past ISO stamps for the escape-hatch marker's "until" date.
ACTIVE_UNTIL = "2999-01-01T00:00:00+00:00"
EXPIRED_UNTIL = "2020-01-01T00:00:00+00:00"


def _make_source(repo: Path) -> None:
    """Minimal source tree the sync script owns (manifest + flat package)."""
    (repo / "plugin.yaml").write_text("name: memory-fabric\n", encoding="utf-8")
    (repo / "memory_fabric").mkdir()
    (repo / "memory_fabric" / "__init__.py").write_text(
        "PKG = 'init'\n", encoding="utf-8"
    )
    (repo / "memory_fabric" / "cli.py").write_text("# cli\n", encoding="utf-8")


def _mini_repo(tmp_path: Path) -> Path:
    """A throwaway copy of the wrapper + sync script over a synthetic source.

    The wrapper derives its repo root (and therefore the escape-hatch marker
    path) from its own location, so the marker tests can write one without
    dirtying the real checkout.
    """
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy2(WRAPPER, repo / "scripts" / "check_deploy_parity.sh")
    shutil.copy2(SYNC, repo / "scripts" / "sync_plugin_deploy.py")
    _make_source(repo)
    return repo


def _bootstrap_deploy(repo: Path, deploy: Path) -> None:
    proc = subprocess.run(
        [
            sys.executable,
            str(repo / "scripts" / "sync_plugin_deploy.py"),
            "--source",
            str(repo),
            "--apply",
            "--prune",
            "--deploy-dir",
            str(deploy),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def _run_wrapper(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(repo / "scripts" / "check_deploy_parity.sh"), *args],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=str(repo),
    )


# --- docs binding (the grep-based pattern used for prior docs contracts) ---


def test_docs_name_the_automated_check() -> None:
    text = DOCS_PARITY.read_text(encoding="utf-8")
    for required in (
        "check_deploy_parity.sh",
        "sync_plugin_deploy.py",
        ".deploy-parity-exception.json",
    ):
        assert required in text, (
            f"docs/deploy-parity.md stopped naming {required!r}; the automated "
            "check docs have drifted (MFP-053)"
        )


def test_wrapper_exists_and_is_executable() -> None:
    assert WRAPPER.is_file(), "scripts/check_deploy_parity.sh is missing"
    assert os.access(WRAPPER, os.X_OK), (
        "scripts/check_deploy_parity.sh is not executable"
    )


# --- wrapper behaviour (GREEN / RED / escape hatch), throwaway trees only ---


def test_wrapper_green_on_parity(tmp_path: Path) -> None:
    repo = _mini_repo(tmp_path)
    deploy = tmp_path / "deploy"
    _bootstrap_deploy(repo, deploy)
    proc = _run_wrapper(repo, "--deploy-dir", str(deploy))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "DEPLOY-PARITY OK" in proc.stdout


def test_wrapper_fails_on_drifted_deploy(tmp_path: Path) -> None:
    repo = _mini_repo(tmp_path)
    deploy = tmp_path / "deploy"
    _bootstrap_deploy(repo, deploy)
    (deploy / "plugin.yaml").write_bytes((deploy / "plugin.yaml").read_bytes() + b"X")
    proc = _run_wrapper(repo, "--deploy-dir", str(deploy))
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "DEPLOY-PARITY FAIL" in proc.stderr


def test_wrapper_help_exits_zero(tmp_path: Path) -> None:
    repo = _mini_repo(tmp_path)
    proc = _run_wrapper(repo, "--help")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "Usage:" in proc.stdout


def _write_marker(repo: Path, payload: str) -> Path:
    marker = repo / ".deploy-parity-exception.json"
    marker.write_text(payload, encoding="utf-8")
    return marker


def _drifted(repo: Path, deploy: Path) -> None:
    (deploy / "plugin.yaml").write_bytes((deploy / "plugin.yaml").read_bytes() + b"X")


def test_active_marker_skips_even_when_drifted(tmp_path: Path) -> None:
    repo = _mini_repo(tmp_path)
    deploy = tmp_path / "deploy"
    _bootstrap_deploy(repo, deploy)
    _drifted(repo, deploy)
    marker = _write_marker(
        repo, json.dumps({"until": ACTIVE_UNTIL, "reason": "intentional divergence"})
    )
    proc = _run_wrapper(repo, "--deploy-dir", str(deploy))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "DEPLOY-PARITY SKIPPED" in proc.stdout
    assert str(marker) in proc.stdout
    assert ACTIVE_UNTIL in proc.stdout


def test_expired_marker_fails_strict(tmp_path: Path) -> None:
    repo = _mini_repo(tmp_path)
    deploy = tmp_path / "deploy"
    _bootstrap_deploy(repo, deploy)
    _drifted(repo, deploy)
    _write_marker(repo, json.dumps({"until": EXPIRED_UNTIL, "reason": "long gone"}))
    proc = _run_wrapper(repo, "--deploy-dir", str(deploy))
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "not active" in proc.stderr


def test_corrupt_marker_fails_strict(tmp_path: Path) -> None:
    repo = _mini_repo(tmp_path)
    deploy = tmp_path / "deploy"
    _bootstrap_deploy(repo, deploy)
    _drifted(repo, deploy)
    _write_marker(repo, "{definitely not json")
    proc = _run_wrapper(repo, "--deploy-dir", str(deploy))
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "corrupt" in proc.stderr


def test_deleting_marker_reenables_strict(tmp_path: Path) -> None:
    """The hatch cannot be silenced by deletion: gone marker = strict check.

    Same drifted tree, twice: with an active marker the wrapper skips (exit 0);
    after deleting the marker the identical tree fails strict.
    """
    repo = _mini_repo(tmp_path)
    deploy = tmp_path / "deploy"
    _bootstrap_deploy(repo, deploy)
    _drifted(repo, deploy)
    marker = _write_marker(
        repo, json.dumps({"until": ACTIVE_UNTIL, "reason": "temporary"})
    )
    skipped = _run_wrapper(repo, "--deploy-dir", str(deploy))
    assert skipped.returncode == 0, skipped.stdout + skipped.stderr
    assert "DEPLOY-PARITY SKIPPED" in skipped.stdout
    marker.unlink()
    strict = _run_wrapper(repo, "--deploy-dir", str(deploy))
    assert strict.returncode != 0, strict.stdout + strict.stderr
    assert "DEPLOY-PARITY FAIL" in strict.stderr
