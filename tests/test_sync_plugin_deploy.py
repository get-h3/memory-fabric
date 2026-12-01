"""Tests for scripts/sync_plugin_deploy.py (the MFP-027 deploy-parity helper).

The helper is exercised as a subprocess (the deployed-copy refresh path is a
CLI surface, not an import), against throwaway source and deploy trees so the
live deploy directory is never touched by the suite.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from typing import Any, cast

import importlib.util

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sync_plugin_deploy.py"


def _make_source(root: Path, manifest: str = "name: memory-fabric\n") -> None:
    root.mkdir(parents=True)
    (root / "plugin.yaml").write_text(manifest, encoding="utf-8")
    (root / "memory_fabric").mkdir()
    (root / "memory_fabric" / "__init__.py").write_text(
        "PKG = 'init'\n", encoding="utf-8"
    )
    (root / "memory_fabric" / "cli.py").write_text("# cli\n", encoding="utf-8")
    (root / "memory_fabric" / "defaults").mkdir()
    (root / "memory_fabric" / "defaults" / "coding.yaml").write_text(
        "layers: {}\n", encoding="utf-8"
    )


def _run(*args: str) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=60
    )
    return proc.returncode, json.loads(proc.stdout)


def test_verify_is_read_only_and_reports_missing_deploy(tmp_path: Path) -> None:
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    rc, report = _run("--source", str(source), "--deploy-dir", str(deploy))
    assert rc == 1, report
    assert report["status"] == "mismatch"
    assert all(f["state"] == "missing" for f in report["files"])
    # Read-only mode created nothing under the deploy path.
    assert not deploy.exists()


def test_verify_stale_copy_names_the_file_and_exits_one(tmp_path: Path) -> None:
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    # Simulate the MFP-027 lag: the deploy dir predates a --fabric-profile merge.
    deploy.mkdir()
    (deploy / "__init__.py").write_text("PKG = 'init'\n", encoding="utf-8")
    (deploy / "cli.py").write_text("# stale cli without the flag\n", encoding="utf-8")
    rc, report = _run("--source", str(source), "--deploy-dir", str(deploy))
    assert rc == 1, report
    assert report["status"] == "mismatch"
    stale = {f["path"] for f in report["files"] if f["state"] != "same"}
    assert "memory_fabric/cli.py" in stale
    assert "plugin.yaml" in stale


def test_apply_flattens_package_tree_and_then_verifies_equal(tmp_path: Path) -> None:
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    rc, applied = _run("--source", str(source), "--deploy-dir", str(deploy), "--apply")
    assert rc == 0, applied
    assert applied["status"] == "ok"
    # memory_fabric/ flattens: modules and defaults/ land at the deploy root.
    assert (deploy / "cli.py").read_text(encoding="utf-8") == "# cli\n"
    assert (deploy / "defaults" / "coding.yaml").is_file()
    assert not (deploy / "memory_fabric").exists()
    rc2, again = _run("--source", str(source), "--deploy-dir", str(deploy))
    assert rc2 == 0, again
    assert all(f["state"] == "same" for f in again["files"])


def test_apply_ignores_pycache_and_bytecode(tmp_path: Path) -> None:
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    cache = source / "memory_fabric" / "__pycache__"
    cache.mkdir()
    (cache / "cli.cpython-312.pyc").write_bytes(b"\x00")
    rc, report = _run("--source", str(source), "--deploy-dir", str(deploy), "--apply")
    assert rc == 0, report
    assert not (deploy / "__pycache__").exists()
    assert not any(f["path"].endswith(".pyc") for f in report["files"])


def test_usage_error_on_missing_source_subtree(tmp_path: Path) -> None:
    rc, report = _run(
        "--source", str(tmp_path / "nowhere"), "--deploy-dir", str(tmp_path / "d")
    )
    assert rc == 2
    assert report["status"] == "error"


def _make_deploy_with_stale(deploy: Path) -> None:
    """A deployed tree holding one file the source no longer ships (MFP-029)."""
    deploy.mkdir(parents=True)
    (deploy / "__init__.py").write_text("PKG = 'init'\n", encoding="utf-8")
    (deploy / "cli.py").write_text("# cli\n", encoding="utf-8")
    (deploy / "defaults").mkdir()
    (deploy / "defaults" / "coding.yaml").write_text("layers: {}\n", encoding="utf-8")
    # The stale module: shipped once, since deleted from memory_fabric/.
    (deploy / "legacy_module.py").write_text(
        "# removed from the repo\n", encoding="utf-8"
    )


def test_apply_prune_removes_stale_deploy_file_and_lists_it(tmp_path: Path) -> None:
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    _make_deploy_with_stale(deploy)
    rc, report = _run(
        "--source", str(source), "--deploy-dir", str(deploy), "--apply", "--prune"
    )
    assert rc == 0, report
    assert report["status"] == "ok"
    stale_path = str(deploy / "legacy_module.py")
    assert not (deploy / "legacy_module.py").exists()
    # FAILIF: a removal that is not listed. Every deleted path must be named.
    assert report["pruned"] == [stale_path]
    assert stale_path in json.dumps(report)


def test_apply_without_prune_keeps_stale_deploy_file(tmp_path: Path) -> None:
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    _make_deploy_with_stale(deploy)
    rc, report = _run("--source", str(source), "--deploy-dir", str(deploy), "--apply")
    assert rc == 1, report  # extras keep parity red, but nothing is deleted
    assert report["status"] == "mismatch"
    assert (deploy / "legacy_module.py").exists()
    assert report["pruned"] == []
    assert str(deploy / "legacy_module.py") in report["extras"]
    # Read-only verify also names the stale extra instead of claiming parity.
    rc_v, verified = _run("--source", str(source), "--deploy-dir", str(deploy))
    assert rc_v == 1, verified
    assert str(deploy / "legacy_module.py") in verified["extras"]


def test_prune_without_apply_is_a_usage_error_and_deletes_nothing(
    tmp_path: Path,
) -> None:
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    _make_deploy_with_stale(deploy)
    rc, report = _run("--source", str(source), "--deploy-dir", str(deploy), "--prune")
    assert rc == 2
    assert report["status"] == "error"
    assert (deploy / "legacy_module.py").exists()


def test_apply_prune_on_clean_deploy_lists_nothing(tmp_path: Path) -> None:
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    rc, report = _run(
        "--source", str(source), "--deploy-dir", str(deploy), "--apply", "--prune"
    )
    assert rc == 0, report
    assert report["status"] == "ok"
    assert report["pruned"] == []


def test_apply_prune_removes_emptyed_deploy_subdirectory(tmp_path: Path) -> None:
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    stale_dir = deploy / "oldpkg"
    stale_dir.mkdir(parents=True, exist_ok=True)
    stale_file = stale_dir / "thing.py"
    stale_file.write_text("# removed upstream\n", encoding="utf-8")
    rc, report = _run(
        "--source", str(source), "--deploy-dir", str(deploy), "--apply", "--prune"
    )
    assert rc == 0, report
    assert report["status"] == "ok"
    assert not stale_file.exists()
    assert not stale_dir.exists()
    assert str(stale_file) in report["pruned"]


def test_apply_prune_keeps_nonempty_parent_directory(tmp_path: Path) -> None:
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    _make_deploy_with_stale(deploy)
    rc, report = _run(
        "--source", str(source), "--deploy-dir", str(deploy), "--apply", "--prune"
    )
    assert rc == 0, report
    assert deploy.exists()


def _load_sync_module():
    spec = importlib.util.spec_from_file_location("sync_plugin_deploy", SCRIPT)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_apply_prune_refuses_out_of_bounds_extras(tmp_path: Path) -> None:
    sync = _load_sync_module()
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    deploy.mkdir()
    # In-bounds stale file that SHOULD be pruned.
    in_bounds = deploy / "stale_ok.py"
    in_bounds.write_text("# stale\n", encoding="utf-8")
    # Out-of-bounds file that must survive.
    outside = tmp_path / "outside_escape.py"
    outside.write_text("# do not delete\n", encoding="utf-8")

    original_classify = sync._classify

    def patched_classify(source_dir, deploy_dir):
        report = original_classify(source_dir, deploy_dir)
        report["extras"] = [str(outside), str(in_bounds)]
        return report

    sync_mod: Any = sync
    sync_mod._classify = patched_classify
    try:
        report = sync.apply_sync(source, deploy, prune=True)
    finally:
        sync_mod._classify = original_classify

    assert outside.exists(), "out-of-bounds extras must not be deleted"
    assert not in_bounds.exists(), "in-bounds extras must be pruned"
    assert str(in_bounds) in report["pruned"]
    assert str(outside) in report.get("refused", [])
    assert str(outside) not in report["pruned"]


def test_readme_documents_prune_refresh_command() -> None:
    readme = Path(__file__).resolve().parent.parent / "README.md"
    text = readme.read_text(encoding="utf-8")
    assert "python3 scripts/sync_plugin_deploy.py --apply --prune" in text, (
        "README Update/refresh must list the prune refresh command (MFP-031)"
    )


def test_apply_prune_surfaces_unlink_failure_as_error(tmp_path: Path) -> None:
    sync = _load_sync_module()
    source = tmp_path / "src"
    deploy = tmp_path / "deploy"
    _make_source(source)
    deploy.mkdir()
    target = deploy / "stale_ok.py"
    target.write_text("# stale\n", encoding="utf-8")

    original_classify = sync._classify
    original_unlink = sync.Path.unlink

    def patched_classify(source_dir, deploy_dir):
        report = original_classify(source_dir, deploy_dir)
        report["extras"] = [str(target)]
        return report

    def raising_unlink(self, *args, **kwargs):
        raise OSError("permission denied (simulated)")

    sync_mod = sync  # type: Any
    sync_mod._classify = patched_classify
    sync.Path.unlink = raising_unlink
    try:
        report = sync.apply_sync(source, deploy, prune=True)
    finally:
        sync_mod._classify = original_classify
        cast(Any, sync).Path.unlink = original_unlink

    assert target.exists()
    assert report["status"] == "error"
    assert report["pruned"] == []
    assert report["prune_errors"], "failure must be reported"
    assert report["prune_errors"][0]["path"] == str(target)
