#!/usr/bin/env python3
"""Read-only preflight for project preload; application is deliberately disabled."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

KINDS = frozenset(
    {"prd", "spec", "decision", "completed", "lesson", "probe-result", "unclassified"}
)
DENIED_CONTENT = re.compile(r"sk-|api_key\s*=|BEGIN PRIVATE KEY|x-api-key\s*:", re.I)


@dataclass(frozen=True)
class Taxonomy:
    kind: str
    domain: str
    source: str
    status: str
    revision: int
    effective_at: str
    supersedes: str
    owner: str


def classify(kind: str) -> str:
    return kind if kind in KINDS else "unclassified"


def denied(path: Path) -> bool:
    parts = [p.lower() for p in path.parts]
    return any(
        p in {"tmp", "tests", "fixtures", "evidence"}
        or p in {"stand-in", "standins", "fixture"}
        or "scratch" in p
        or p.startswith("test_")
        or ".env" in p
        for p in parts
    )


def completed_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{number}: malformed board JSON") from exc
        if not isinstance(row, dict):
            raise ValueError(f"{path}:{number}: board row is not an object")
        if str(row.get("status", "")).lower() in {"complete", "completed", "done"}:
            rows.append(row)
    return rows


def discover(registry: Path) -> dict:
    projects = []
    excluded = []
    uri = registry.resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as db:
        entries = db.execute(
            "SELECT name, namespace_id, workdir FROM projects WHERE enabled=1 ORDER BY name"
        ).fetchall()
    for name, namespace, workdir in entries:
        path = Path(workdir).resolve() if workdir else None
        if not path or denied(path) or not (path / ".git").exists():
            excluded.append(
                {"name": name, "reason": "excluded path or missing git root"}
            )
            continue
        board = path / ".coding-hermes/board/tasks.jsonl"
        markdown = path / ".coding-hermes/tasks.md"
        if not board.is_file():
            if markdown.is_file():
                excluded.append(
                    {"name": name, "reason": "markdown board not yet supported"}
                )
            continue
        rows = completed_rows(board)
        if not rows:
            continue
        refusals = []
        docs = []
        for doc in [path / "README.md", *sorted((path / "docs").glob("*.md"))]:
            if not doc.is_file():
                continue
            if denied(doc.resolve()):
                refusals.append(f"denied path: {doc}")
                continue
            if DENIED_CONTENT.search(doc.read_text(encoding="utf-8")):
                refusals.append(f"denied content: {doc}")
                continue
            docs.append(str(doc.relative_to(path)))
        if not namespace:
            refusals.append("registry namespace_id is empty")
        refusals.append(
            "apply unavailable: taxonomy conflicts with scoped-record kind enum"
        )
        projects.append(
            {
                "name": name,
                "namespace": namespace,
                "workdir": str(path),
                "completed_rows": len(rows),
                "docs": docs,
                "planned_writes": 0,
                "duplicates": None,
                "refusals": refusals,
            }
        )
    return {"mode": "dry-run-only", "projects": projects, "excluded": excluded}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--registry",
        type=Path,
        default=Path.home() / ".hermes/coding-hermes/scheduler.db",
    )
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.apply:
        print(
            "refused: no safe apply implementation; taxonomy/wire contract unresolved",
            file=sys.stderr,
        )
        return 1
    try:
        manifest = discover(args.registry)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"preload preflight failed: {exc}", file=sys.stderr)
        return 1
    text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    if args.manifest:
        args.manifest.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return int(any(p["refusals"] for p in manifest["projects"]))


if __name__ == "__main__":
    raise SystemExit(main())
