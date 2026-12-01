#!/usr/bin/env python3
"""Sync or verify the Hermes plugin-directory deploy copy against this checkout.

The launcher (`hermes memory-fabric ...`) serves memory-fabric from the flat
plugin directory at ``~/.hermes/plugins/memory-fabric/`` — copies of the
``memory_fabric/`` package modules plus ``plugin.yaml`` at the directory root
(no ``memory_fabric/`` subdir). A merge to the repo does NOT update that copy;
stale deploys are the MFP-027 root cause (see docs/deploy-parity.md).

Modes:

    python3 scripts/sync_plugin_deploy.py            # verify (read-only), exit 0 when equal
    python3 scripts/sync_plugin_deploy.py --apply    # re-copy source into the deploy dir
    python3 scripts/sync_plugin_deploy.py --apply --prune
                                                     # re-copy AND delete stale deploy files
    python3 scripts/sync_plugin_deploy.py --source DIR --deploy-dir DIR

Prune is safe-by-default (MFP-029): it never runs without the explicit
``--prune`` flag, it requires ``--apply`` (``--prune`` alone is a usage
error), and every deleted path is listed in the report's ``pruned`` array —
a removal that is not listed cannot happen. Plain ``--apply`` stays
copy-only and merely reports the extras it would prune.

Exit codes: 0 equal (or applied), 1 mismatch/unequal, 2 usage error.
Output is exactly one JSON object on stdout (plugin CLI convention).
Never touches anything outside the deploy directory; user config always lives
in ``~/.hermes/memory-fabric/`` and is never written or read here.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Sequence

DEFAULT_DEPLOY_DIR = Path("~/.hermes/plugins/memory-fabric").expanduser()
SOURCE_SUBTREE = "memory_fabric"
MANIFEST_NAME = "plugin.yaml"
IGNORE_DIRS = {"__pycache__"}
IGNORE_SUFFIXES = {".pyc", ".pyo"}


def _iter_source_files(source_dir: Path) -> list[Path]:
    """Files this script owns in the deploy copy: manifest + flat package files."""
    files: list[Path] = []
    manifest = source_dir / MANIFEST_NAME
    if manifest.is_file():
        files.append(manifest)
    package = source_dir / SOURCE_SUBTREE
    if package.is_dir():
        for path in sorted(package.rglob("*")):
            if (
                path.is_file()
                and not any(part in IGNORE_DIRS for part in path.parts)
                and path.suffix not in IGNORE_SUFFIXES
            ):
                files.append(path)
    return files


def _deploy_target(deploy_dir: Path, source_file: Path, source_dir: Path) -> Path:
    """Deploy path of *source_file*: ``memory_fabric/...`` flattens to dir root."""
    rel = source_file.relative_to(source_dir)
    parts = rel.parts
    if parts and parts[0] == SOURCE_SUBTREE:
        return deploy_dir.joinpath(*parts[1:])
    return deploy_dir / rel


def _classify(source_dir: Path, deploy_dir: Path) -> dict:
    """Per-file state: ``same``, ``missing``, ``diff`` plus deploy-only extras."""
    files = [
        {
            "rel": str(f.relative_to(source_dir)),
            "deploy": str(_deploy_target(deploy_dir, f, source_dir)),
        }
        for f in _iter_source_files(source_dir)
    ]
    result: dict = {"files": [], "missing_deploy_parts": []}
    for row in files:
        rel, target = row["rel"], Path(row["deploy"])
        if not target.exists():
            state = "missing"
        elif target.read_bytes() != (source_dir / rel).read_bytes():
            state = "diff"
        else:
            state = "same"
        result["files"].append({"path": rel, "state": state})
    package = source_dir / SOURCE_SUBTREE
    if package.is_dir():
        for rel_part in (SOURCE_SUBTREE,):
            if not (deploy_dir).is_dir() or not all(
                (deploy_dir / p.name).exists()
                for p in sorted(package.iterdir())
                if p.is_file() and not p.name.startswith("__")
            ):
                result["missing_deploy_parts"].append(rel_part)
    seen_targets = {Path(r["deploy"]) for r in files}
    extras = []
    if deploy_dir.is_dir():
        for path in sorted(deploy_dir.rglob("*")):
            if (
                path.is_file()
                and path not in seen_targets
                and path.suffix not in IGNORE_SUFFIXES
            ):
                extras.append(str(path))
    result["extras"] = extras
    return result


def verify(source_dir: Path, deploy_dir: Path) -> dict:
    """Read-only parity report between *source_dir* and *deploy_dir*."""
    report = _classify(source_dir, deploy_dir)
    bad = [f["path"] for f in report["files"] if f["state"] != "same"]
    # Deploy-only extras are a parity failure too: a stale module left at the
    # deploy root is still imported by the launcher (MFP-029), so parity is
    # only true when nothing extra exists. Extras go away only via
    # ``--apply --prune``; here they are reported, never deleted.
    report.update(
        {
            "status": "ok" if not bad and not report["extras"] else "mismatch",
            "source": str(source_dir),
            "deploy_dir": str(deploy_dir),
            "unequal": bad,
        }
    )
    return report


def apply_sync(source_dir: Path, deploy_dir: Path, prune: bool = False) -> dict:
    """Copy the owned source files into the deploy dir, then verify.

    With *prune*, files in the deploy dir that no source file maps to (the
    parity report's ``extras`` — e.g. a module deleted from
    ``memory_fabric/`` upstream) are deleted first; every removed path is
    returned in ``report["pruned"]``. Without the flag nothing is deleted and
    ``pruned`` is empty.
    """
    deploy_dir.mkdir(parents=True, exist_ok=True)
    pruned: list[str] = []
    refused: list[str] = []
    prune_errors: list[dict[str, str]] = []
    if prune:
        # Prune exactly what the parity report calls an extra, and list each
        # removal path as it happens: an unlisted deletion is a bug (MFP-029).
        # MFP-033: every candidate is containment-checked against deploy_dir
        # BEFORE unlink (defense in depth — never trust the producer), and any
        # unlink/cleanup failure is surfaced as an error rather than a traceback.
        deploy_root = deploy_dir.resolve()
        for stale in _classify(source_dir, deploy_dir)["extras"]:
            candidate = Path(stale).resolve()
            if not candidate.is_relative_to(deploy_root):
                refused.append(stale)
                continue
            try:
                Path(stale).unlink()
            except OSError as exc:
                prune_errors.append({"path": stale, "error": str(exc)})
                continue
            pruned.append(stale)
            # Remove any directory the deletion emptied (MFP-030), but only
            # within the deploy dir and only when truly empty: never recurse
            # into a still-populated subtree and never touch outside it.
            parent = Path(stale).parent
            while parent != deploy_dir and parent.is_relative_to(deploy_dir):
                try:
                    if not parent.exists() or any(parent.iterdir()):
                        break
                    parent.rmdir()
                except OSError as exc:
                    prune_errors.append({"path": str(parent), "error": str(exc)})
                    break
                parent = parent.parent
    copied: list[str] = []
    for src in _iter_source_files(source_dir):
        target = _deploy_target(deploy_dir, src, source_dir)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        copied.append(str(src.relative_to(source_dir)))
    report = verify(source_dir, deploy_dir)
    report["copied"] = copied
    report["pruned"] = pruned
    report["refused"] = refused
    if prune_errors:
        report["prune_errors"] = prune_errors
        report["status"] = "error"
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sync_plugin_deploy",
        description="Verify or refresh the Hermes plugin-directory deploy copy of memory-fabric.",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Checkout root holding memory_fabric/ and plugin.yaml (default: this repo)",
    )
    parser.add_argument(
        "--deploy-dir",
        type=Path,
        default=DEFAULT_DEPLOY_DIR,
        help=f"Deploy directory (default: {DEFAULT_DEPLOY_DIR})",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Copy source files into the deploy directory (default is read-only verify)",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help=(
            "With --apply: also delete deploy files no source file maps to "
            "(stale modules); every removed path is listed in the report's "
            "'pruned' array. Requires --apply; never deletes otherwise."
        ),
    )
    args = parser.parse_args(argv)
    source_dir = args.source.resolve()
    if (
        not (source_dir / SOURCE_SUBTREE).is_dir()
        or not (source_dir / MANIFEST_NAME).is_file()
    ):
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": f"no {SOURCE_SUBTREE}/ or {MANIFEST_NAME} under {source_dir}",
                }
            ),
        )
        return 2
    if args.prune and not args.apply:
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": "--prune requires --apply; nothing deleted",
                }
            )
        )
        return 2
    report = (
        apply_sync(source_dir, args.deploy_dir, prune=args.prune)
        if args.apply
        else verify(source_dir, args.deploy_dir)
    )
    print(json.dumps(report))
    if report["status"] == "ok":
        return 0
    if report["status"] == "error":
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
