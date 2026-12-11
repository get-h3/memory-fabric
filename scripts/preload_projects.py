#!/usr/bin/env python3
"""MFP-044 project preload: classify, plan, seed and verify project memory.

The seeder derives the ACTIVE PROJECT SET from the scheduler registry (an
enabled row whose workdir is a real repository and whose JSONL board carries at
least one completed row), classifies each fact with the normative taxonomy
(``docs/preload-taxonomy.md``), and seeds DuckBrain through the plugin's own
scoped-record wire path.

Safety contract (every mode, no exceptions):

* ``--dry-run`` (the default) prints/writes a coverage manifest and performs
  NO mutation. Read-only GETs are used when a token is supplied so the
  ``duplicates`` column is measured, never guessed.
* ``--apply`` is the only mutating mode and requires a token file.
* ``--verify`` is read-only: it re-reads every planned record and runs the
  keyword recall per project (query, namespace, record id, score).
* A denylist hit among planned records is a REAL failing exit (code 4) and
  nothing is written — test fixtures, scratch paths, secret-looking content
  and unverified claims never reach a namespace.
* Seeding is idempotent by content hash: an identical source (same
  ``source_hash``) is a duplicate and writes nothing; a changed source adds a
  revision (``PATCH`` with ``expected_revision``) instead of a second record.

Usage:
    python3 scripts/preload_projects.py --dry-run --manifest OUT.json
    python3 scripts/preload_projects.py --apply --token-file T --run-log LOG.json
    python3 scripts/preload_projects.py --verify --token-file T --recall-out R.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:  # direct execution (not an installed import)
    sys.path.insert(0, str(REPO_ROOT))


def _contract() -> Any:
    """Import the plugin's record contract.

    The repo root only joins ``sys.path`` when the script runs from a checkout,
    so this runtime import cannot sit with the stdlib block at the top of the
    module (E402) — and it must not be suppressed with ``noqa``.
    """
    from memory_fabric import record_contract

    return record_contract


def _wire() -> tuple[Any, Any, Any]:
    """Import the plugin's wire classes lazily, for runtime use only.

    ``FabricHttpClient``/``FabricRefused``/``WireUnavailable`` are annotated via
    the TYPE_CHECKING block below; the classes themselves are needed only inside
    function bodies (construct, catch, raise).
    """
    from memory_fabric.client import FabricHttpClient, FabricRefused
    from memory_fabric.client_stub import WireUnavailable

    return FabricHttpClient, FabricRefused, WireUnavailable


if TYPE_CHECKING:  # pragma: no cover - annotation names for the type checker
    from memory_fabric.client import FabricHttpClient


record_contract = _contract()

DEFAULT_REGISTRY = Path.home() / ".hermes/coding-hermes/scheduler.db"
DEFAULT_BASE_URL = "http://127.0.0.1:3000"
BOARD_REL = ".coding-hermes/board/tasks.jsonl"
DOMAIN = "lifecycle"
OWNER = "coding-hermes-foreman"
ACTOR = "mfp044-preload"
PRELOAD_MARKER = "mfp044-preload"

# The store's closed kind enum owns the wire vocabulary; ``unclassified`` is a
# TAXONOMY classification that is stored under the neutral ``raw_note`` kind so
# an unknown declared kind can never be promoted into a semantic one.
UNCLASSIFIED = "unclassified"
TAXONOMY_KINDS: tuple[str, ...] = (*record_contract.RECORD_KINDS, UNCLASSIFIED)

COMPLETE_STATUSES = frozenset({"complete", "completed", "done"})
VERIFIED = "verified"

# Default seeding budget per project (verified completed board rows + one
# document-index record). Both are explicit CLI flags so the manifest is always
# reproducible from the command line that produced it.
DEFAULT_RECORDS_PER_PROJECT = 3
MAX_BOARD_SCAN = 60

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_TOKEN = 3
EXIT_DENYLIST = 4
EXIT_VERIFY = 5

# ---------------------------------------------------------------------------
# denylist — paths, names and content that must never be seeded
# ---------------------------------------------------------------------------

DENIED_PATH_PARTS = frozenset(
    {
        ".hermes",
        "scratch",
        "evidence",
        "tests",
        "test",
        "fixtures",
        "fixture",
        "stand-in",
        "standins",
        "sync-workdirs",
        "node_modules",
        ".venv",
        "venv",
    }
)
# A system temp ROOT is a scratch checkout by definition. Two spellings count:
# the conventional root-level names below, and the directory the OS actually
# resolves for temp (``tempfile.gettempdir()``, i.e. ``TMPDIR``) — the dev host
# mounts temp at ``/mnt/ssd/tmp``, CI containers use ``/tmp``, and a rule that
# knew only the first-component names would silently disagree between the two.
# A directory merely NAMED tmp deeper in an UNRELATED tree is not a temp root.
#
# EXEMPTION (MFP-063): ownership, never a name. pytest's own managed tree is
# wherever the OS mounts temp and its fixtures are real repositories, so the run
# that OWNS a subtree hands that root to ``denied_path``/``discover_projects``
# as ``allowed_roots`` — the production entry point supplies nothing. A
# directory that merely CARRIES the name ``pytest-of-*`` is scratch like any
# other: a name is not evidence that the test runner owns it, so a real scratch
# checkout parked at ``/tmp/pytest-of-evil/repo`` stays denied. Every other rule
# still applies inside an owned root.
TEMP_ROOTS = frozenset({"tmp", "temp"})
DENIED_NAME_PARTS = ("stand-in", "standin", "fixture", "scratch", "smoke-test", "dummy")
# Secret-looking content. The match itself is NEVER echoed (fail-closed law):
# refusals name the rule, not the token.
DENIED_CONTENT = re.compile(
    r"(?:"
    r"\bsk-[A-Za-z0-9_-]{8,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|api[_-]?key\s*[:=]\s*\S+"
    r"|x-api-key\s*:"
    r"|BEGIN [A-Z ]*PRIVATE KEY"
    r"|bearer\s+[A-Za-z0-9._-]{16,}"
    r")",
    re.IGNORECASE,
)

NAMESPACE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,127}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{7,40}$")


def _path_parts(path: str | Path) -> list[str]:
    """Lowercased path components, root separators dropped."""
    return [part.lower() for part in Path(path).parts if part not in ("/", "\\")]


def _system_temp_roots() -> tuple[Path, ...]:
    """The temp directories THIS process would actually use.

    ``tempfile.gettempdir()`` honours ``TMPDIR``/``TEMP``/``TMP``, so this is
    where scratch checkouts land on this host — ``/mnt/ssd/tmp`` on the dev box,
    ``/tmp`` in a CI container. Resolved at call time, never frozen into a
    module constant, so the rule follows the environment it runs in.
    """
    return (Path(tempfile.gettempdir()).resolve(),)


def _inside(path: str | Path, roots: Iterable[str | Path]) -> bool:
    """True when ``path`` IS one of ``roots`` or lives below it.

    ``Path.resolve()`` is non-strict, so a caller may declare a root that does
    not exist yet (a basetemp about to be created). A filesystem root is never
    accepted as ownership evidence: passing ``/`` would otherwise exempt every
    temp path with one word.
    """
    target = Path(path).resolve()
    for root in roots:
        anchor = Path(root).resolve()
        if anchor == anchor.parent:  # "/" (or a drive root): not ownership evidence
            continue
        if target == anchor or anchor in target.parents:
            return True
    return False


def denied_path(path: str | Path, *, allowed_roots: Iterable[str | Path] = ()) -> bool:
    """True when the path is a denied location (fixture/scratch/stand-in).

    Rule: a system temp ROOT is scratch — the root-level spelling (first
    component ``tmp``/``temp``) and the directory the OS actually resolves for
    temp (``TMPDIR``). The ONLY exemption is OWNERSHIP: a caller that knows it
    owns a subtree (the pytest run passing its own basetemp) names that root in
    ``allowed_roots``. A component that merely reads ``pytest-of-*`` grants
    nothing — a name is not evidence that the test runner owns the tree, so a
    real scratch checkout parked at ``/tmp/pytest-of-evil/repo`` stays denied.

    Any component in ``DENIED_PATH_PARTS`` remains a fixture/stand-in location,
    inside an owned root too. The production entry point supplies no
    ``allowed_roots``, so every temp-root path is denied there regardless of
    what its components are called.
    """
    parts = _path_parts(path)
    in_temp_root = (bool(parts) and parts[0] in TEMP_ROOTS) or _inside(
        path, _system_temp_roots()
    )
    if in_temp_root and not _inside(path, allowed_roots):
        return True
    return any(part in DENIED_PATH_PARTS for part in parts)


def denied_name(name: str) -> bool:
    lowered = name.lower()
    return any(part in lowered for part in DENIED_NAME_PARTS)


def denied_content(text: str) -> str:
    """Return a non-leaking refusal description, or "" when the text is clean."""
    match = DENIED_CONTENT.search(text or "")
    if match is None:
        return ""
    return f"denied content rule at offset {match.start()} (secret-looking token)"


# ---------------------------------------------------------------------------
# taxonomy
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PreloadRecord:
    """Normative preload taxonomy (docs/preload-taxonomy.md).

    Field order is part of the contract: the doc, the seeder and the tests
    name the same eight fields in the same order.
    """

    kind: str
    domain: str
    source: str
    status: str
    revision: int
    effective_at: str
    supersedes: str
    owner: str


def classify(declared: object) -> str:
    """Classify an EXPLICIT declared kind; unknown/absent is ``unclassified``.

    Kind is never inferred from prose: only a declared value that is a member
    of the store's closed enum keeps its name.
    """
    kind = declared.strip() if isinstance(declared, str) else ""
    return kind if kind in record_contract.RECORD_KINDS else UNCLASSIFIED


def store_kind(classification: str) -> str:
    """Wire kind for a classification: unknown taxonomy kinds ride ``raw_note``."""
    return (
        classification if classification in record_contract.RECORD_KINDS else "raw_note"
    )


def namespace_for(name: str) -> str:
    """Derive a fabric namespace from a project name (fail-closed).

    Fabric namespaces are arbitrary strings constrained by the daemon's
    NAMESPACE_PATTERN: lowercase letters, digits, ``-`` and ``_``. ``.`` and
    every other run of invalid characters becomes ``-``.
    """
    slug = re.sub(r"[^a-z0-9_-]+", "-", str(name).lower())
    slug = re.sub(r"-{2,}", "-", slug).strip("-_")
    slug = slug[:128].rstrip("-_")
    if not NAMESPACE_RE.fullmatch(slug):
        raise ValueError(f"cannot derive a fabric namespace from {name!r}")
    return slug


# ---------------------------------------------------------------------------
# registry + board discovery
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RegistryRow:
    name: str
    workdir: str
    enabled: bool


def read_registry(path: Path) -> list[RegistryRow]:
    """Read the scheduler registry READ-ONLY (never touches the live DB)."""
    uri = Path(path).expanduser().resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as db:
        rows = db.execute(
            "SELECT name, coalesce(workdir, ''), coalesce(enabled, 0) FROM projects"
        ).fetchall()
    return [
        RegistryRow(str(name), str(workdir), bool(enabled))
        for name, workdir, enabled in rows
    ]


def load_board_rows(board: Path) -> list[dict]:
    """Parse a JSONL board; a malformed line is a loud error, never skipped."""
    rows: list[dict] = []
    text = board.read_text(encoding="utf-8", errors="replace")
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{board}:{number}: malformed board JSON") from exc
        if not isinstance(row, dict):
            raise ValueError(f"{board}:{number}: board row is not an object")
        rows.append(row)
    return rows


def completed_rows(rows: Iterable[Mapping[str, Any]]) -> list[dict]:
    return [
        dict(row)
        for row in rows
        if str(row.get("status", "")).strip().lower() in COMPLETE_STATUSES
    ]


def commit_exists(workdir: Path, sha: str) -> bool:
    """True when the board row's commit is a real object in this repository."""
    if not COMMIT_RE.fullmatch(sha):
        return False
    try:
        proc = subprocess.run(
            ["git", "-C", str(workdir), "cat-file", "-e", f"{sha}^{{commit}}"],
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def project_documents(
    workdir: Path, *, allowed_roots: Iterable[str | Path] = ()
) -> list[Path]:
    """README + top-level ``docs/*.md``, minus denied locations.

    ``allowed_roots`` is the caller's ownership declaration (see
    ``denied_path``); the production entry point supplies none.
    """
    roots = tuple(allowed_roots)
    candidates: list[Path] = []
    for candidate in [workdir / "README.md", *sorted((workdir / "docs").glob("*.md"))]:
        if not candidate.is_file():
            continue
        if denied_path(candidate, allowed_roots=roots) or denied_name(candidate.name):
            continue
        candidates.append(candidate)
    return candidates


# ---------------------------------------------------------------------------
# planning
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PlannedRecord:
    namespace: str
    key: str
    record_id: str
    board_id: str
    commit: str
    classification: str
    store_kind: str
    content: str
    source_hash: str
    effective_at: str

    def manifest_view(self) -> dict:
        return {
            "key": self.key,
            "record_id": self.record_id,
            "board_id": self.board_id,
            "commit": self.commit,
            "kind": self.classification,
            "store_kind": self.store_kind,
            "source_hash": self.source_hash,
        }

    def body(self, verb: str = "create") -> dict:
        envelope = json.loads(self.content)
        body: dict[str, Any] = {
            "project_ns": self.namespace,
            "project": self.namespace,
            "id": self.record_id,
            "kind": self.store_kind,
            "domain": envelope["domain"],
            "content": self.content,
            "actor": ACTOR,
            "session": f"{PRELOAD_MARKER}:{self.namespace}",
            "sources": [
                {
                    "uri": envelope["source"],
                    "snapshot_hash": self.source_hash,
                }
            ],
        }
        if self.effective_at:
            body["effective_at"] = self.effective_at
        return body


@dataclass
class ProjectPlan:
    name: str
    namespace: str
    workdir: str
    completed_rows: int
    docs: list[str]
    planned: list[PlannedRecord] = field(default_factory=list)
    refusals: list[str] = field(default_factory=list)
    duplicates: int | None = None

    def manifest_view(self) -> dict:
        docs_record = next(
            (r for r in self.planned if r.board_id == "docs:index"), None
        )
        docs_indexed = (
            json.loads(docs_record.content)["docs_indexed"] if docs_record else 0
        )
        return {
            "name": self.name,
            "namespace": self.namespace,
            "workdir": self.workdir,
            "completed_rows": self.completed_rows,
            "docs": list(self.docs),
            "docs_total": len(self.docs),
            "docs_indexed": docs_indexed,
            "planned_writes": [record.manifest_view() for record in self.planned],
            "duplicates": self.duplicates,
            "refusals": list(self.refusals),
        }


def _source_payload(
    project: str,
    namespace: str,
    board_id: str,
    commit: str,
    title: str,
    classification: str,
    kind_hint: str,
) -> dict:
    return {
        "project": project,
        "namespace": namespace,
        "board_id": board_id,
        "commit": commit,
        "title": title,
        "classification": classification,
        "kind_hint": kind_hint,
        "marker": PRELOAD_MARKER,
    }


def plan_board_record(
    project: str,
    namespace: str,
    row: Mapping[str, Any],
) -> PlannedRecord | None:
    """Build the record for one verified completed board row (None = refused)."""
    board_id = str(row.get("id") or "").strip()
    commit = str(row.get("commit_hash") or "").strip()
    title = str(row.get("title") or "").strip()
    classification = classify(row.get("kind") if row.get("kind") else "completed")
    source_payload = _source_payload(
        project,
        namespace,
        board_id,
        commit,
        title,
        classification,
        str(row.get("kind") or ""),
    )
    source_hash = hashlib.sha256(
        record_contract.canonical_json(source_payload).encode("utf-8")
    ).hexdigest()
    key = f"preload:{board_id}"
    envelope = {
        "kind": classification,
        "domain": DOMAIN,
        "source": f"board:{BOARD_REL}#{board_id}",
        "status": VERIFIED,
        "revision": 1,
        "effective_at": str(row.get("updated_at") or ""),
        "supersedes": "",
        "owner": OWNER,
        "project": project,
        "namespace": namespace,
        "board_id": board_id,
        "commit": commit,
        "title": title,
        "board_status": str(row.get("status") or ""),
        "type": str(row.get("type") or ""),
        "source_hash": source_hash,
        "marker": PRELOAD_MARKER,
    }
    content = record_contract.canonical_json(envelope)
    return PlannedRecord(
        namespace=namespace,
        key=key,
        record_id=record_contract.derive_record_id(namespace, key, content),
        board_id=board_id,
        commit=commit,
        classification=classification,
        store_kind=store_kind(classification),
        content=content,
        source_hash=source_hash,
        effective_at=str(row.get("updated_at") or ""),
    )


def plan_docs_record(
    project: str,
    namespace: str,
    workdir: Path,
    documents: Sequence[Path],
) -> PlannedRecord | None:
    """One ``prd`` record indexing the project's source documents.

    The index carries VERIFIED BYTES ONLY (path, sha256, size). Document prose is
    never copied into a record: an index of hashes is checkable, a copied
    paragraph is an unverified claim, and a heading can carry a key-shaped
    string that would fail the denylist for a whole run.
    """
    entries: list[dict] = []
    for document in documents[:10]:
        try:
            raw = document.read_bytes()
        except OSError:
            continue
        entries.append(
            {
                "path": str(document.relative_to(workdir)),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw),
            }
        )
    if not entries:
        return None
    counts = {"docs_total": len(documents), "docs_indexed": len(entries)}
    source_payload = {
        "project": project,
        "namespace": namespace,
        "documents": entries,
        **counts,
        "kind_hint": "prd",
        "marker": PRELOAD_MARKER,
    }
    source_hash = hashlib.sha256(
        record_contract.canonical_json(source_payload).encode("utf-8")
    ).hexdigest()
    key = "preload:documents"
    envelope = {
        "kind": "prd",
        "domain": DOMAIN,
        "source": "docs:index",
        "status": VERIFIED,
        "revision": 1,
        "effective_at": "",
        "supersedes": "",
        "owner": OWNER,
        "project": project,
        "namespace": namespace,
        "documents": entries,
        **counts,
        "source_hash": source_hash,
        "marker": PRELOAD_MARKER,
    }
    content = record_contract.canonical_json(envelope)
    return PlannedRecord(
        namespace=namespace,
        key=key,
        record_id=record_contract.derive_record_id(namespace, key, content),
        board_id="docs:index",
        commit="",
        classification="prd",
        store_kind="prd",
        content=content,
        source_hash=source_hash,
        effective_at="",
    )


def discover_projects(
    rows: Sequence[RegistryRow],
    *,
    records_per_project: int = DEFAULT_RECORDS_PER_PROJECT,
    with_docs: bool = True,
    exists: Callable[[Path, str], bool] | None = None,
    board_loader: Callable[[Path], list[dict]] = load_board_rows,
    allowed_roots: Iterable[str | Path] = (),
) -> tuple[list[ProjectPlan], list[dict]]:
    """Derive the active-project set; returns ``(projects, excluded)``.

    ``exists`` defaults to the module-level ``commit_exists`` resolved at call
    time (not at definition time) so the seam stays monkeypatchable.

    ``allowed_roots`` is the caller's OWNERSHIP declaration for the denylist
    (see ``denied_path``): the pytest run passes the basetemp it created, so
    its fixture repositories under a system temp root stay discoverable. The
    production entry point passes nothing, so a temp-root workdir is denied
    there regardless of its component names.
    """
    from memory_fabric.config import load_profile
    from memory_fabric.controller import canonical_project_values

    aliases = load_profile("coding").projects
    exists_fn = commit_exists if exists is None else exists
    roots = tuple(allowed_roots)
    groups: dict[Path, list[RegistryRow]] = {}
    excluded: list[dict] = []
    for row in rows:
        if not row.enabled or not row.workdir.strip():
            continue
        workdir = Path(row.workdir).expanduser()
        try:
            resolved = workdir.resolve()
        except OSError:
            excluded.append({"name": row.name, "reason": "unresolvable workdir"})
            continue
        if not (resolved / ".git").exists():
            excluded.append(
                {
                    "name": row.name,
                    "workdir": str(resolved),
                    "reason": "workdir is not a real repository",
                }
            )
            continue
        if denied_name(row.name):
            excluded.append(
                {
                    "name": row.name,
                    "workdir": str(resolved),
                    "reason": "denylisted project name (stand-in/fixture/scratch)",
                }
            )
            continue
        if denied_path(resolved, allowed_roots=roots):
            excluded.append(
                {
                    "name": row.name,
                    "workdir": str(resolved),
                    "reason": "denylisted workdir path (stand-in/sync/fixture)",
                }
            )
            continue
        groups.setdefault(resolved, []).append(row)

    projects: list[ProjectPlan] = []
    claimed: dict[str, str] = {}
    for resolved in sorted(groups):
        entries = sorted(groups[resolved], key=lambda r: (len(r.name), r.name))
        canonical = entries[0].name
        try:
            namespace = canonical_project_values({"project": canonical}, aliases)[
                "project"
            ]
            if not NAMESPACE_RE.fullmatch(namespace):
                raise ValueError(f"invalid fabric namespace {namespace!r}")
        except ValueError as exc:
            excluded.append(
                {
                    "name": canonical,
                    "workdir": str(resolved),
                    "reason": str(exc),
                }
            )
            continue
        if namespace in claimed:
            excluded.append(
                {
                    "name": canonical,
                    "workdir": str(resolved),
                    "reason": (
                        f"namespace collision: {namespace!r} already claimed by "
                        f"{claimed[namespace]}"
                    ),
                }
            )
            continue
        board = resolved / BOARD_REL
        if not board.is_file():
            excluded.append(
                {
                    "name": canonical,
                    "workdir": str(resolved),
                    "reason": "no JSONL board (stand-in or markdown-only board)",
                }
            )
            continue
        rows_done = completed_rows(board_loader(board))
        if not rows_done:
            excluded.append(
                {
                    "name": canonical,
                    "workdir": str(resolved),
                    "reason": "no completed board row",
                }
            )
            continue
        documents = project_documents(resolved, allowed_roots=roots)
        project = ProjectPlan(
            name=canonical,
            namespace=namespace,
            workdir=str(resolved),
            completed_rows=len(rows_done),
            docs=[str(path.relative_to(resolved)) for path in documents],
        )
        ordered = sorted(
            enumerate(rows_done),
            key=lambda pair: (str(pair[1].get("updated_at") or ""), pair[0]),
            reverse=True,
        )
        scanned = 0
        for _, board_row in ordered:
            if len(project.planned) >= records_per_project:
                break
            if scanned >= MAX_BOARD_SCAN:
                break
            scanned += 1
            board_id = str(board_row.get("id") or "").strip()
            commit = str(board_row.get("commit_hash") or "").strip()
            if not board_id:
                project.refusals.append("board row without an id (unverified)")
                continue
            if not commit:
                project.refusals.append(
                    f"{board_id}: completed row missing required commit_hash field"
                )
                continue
            if not exists_fn(resolved, commit):
                project.refusals.append(
                    f"{board_id}: commit {commit[:12]} is not present in the repository"
                )
                continue
            planned = plan_board_record(canonical, namespace, board_row)
            if planned is not None:
                project.planned.append(planned)
        if not project.planned:
            project.refusals.append(
                "no completed board row with a verifiable commit to seed"
            )
        if with_docs:
            docs_record = plan_docs_record(canonical, namespace, resolved, documents)
            if docs_record is not None:
                project.planned.append(docs_record)
        claimed[namespace] = str(resolved)
        projects.append(project)
    return projects, excluded


# ---------------------------------------------------------------------------
# denylist audit over planned records (fails the run)
# ---------------------------------------------------------------------------


def denylist_findings(projects: Sequence[ProjectPlan]) -> list[dict]:
    findings: list[dict] = []
    for project in projects:
        for record in project.planned:
            reason = ""
            if denied_path(record.namespace) or denied_name(record.namespace):
                reason = "denylisted namespace"
            elif not record.content or not record.content.strip():
                reason = "empty record content"
            else:
                reason = denied_content(record.content)
            if reason:
                findings.append(
                    {
                        "namespace": record.namespace,
                        "record_id": record.record_id,
                        "board_id": record.board_id,
                        "reason": reason,
                    }
                )
    return findings


# ---------------------------------------------------------------------------
# wire writer
# ---------------------------------------------------------------------------


class Writer(Protocol):
    """The write surface the planner needs.

    Declared as a protocol rather than an ABC so the offline tests can hand in a
    duck-typed stand-in without inheriting from the live client adapter; the
    type checkers still verify that ``ScopedWriter`` implements it.
    """

    def read(self, namespace: str, record_id: str) -> Mapping[str, Any] | None: ...

    def create(self, record: PlannedRecord) -> Mapping[str, Any]: ...

    def update(
        self, record: PlannedRecord, expected_revision: int
    ) -> Mapping[str, Any]: ...


class ScopedWriter:
    """Thin adapter over the plugin's scoped-record client (no local storage)."""

    def __init__(self, client: FabricHttpClient) -> None:
        self._client = client

    def read(self, namespace: str, record_id: str) -> Mapping[str, Any] | None:
        _, refused, _ = _wire()
        try:
            result = self._client.scoped_record("GET", namespace, record_id)
        except refused as exc:
            if exc.code == "RECORD_NOT_FOUND":
                return None
            raise
        if result.get("absent"):
            return None
        return result

    def create(self, record: PlannedRecord) -> Mapping[str, Any]:
        return self._client.scoped_record(
            "POST", record.namespace, record.record_id, record.body("create")
        )

    def update(
        self, record: PlannedRecord, expected_revision: int
    ) -> Mapping[str, Any]:
        body = {
            "expected_revision": expected_revision,
            "content": record.content,
            "actor": ACTOR,
            "session": f"{PRELOAD_MARKER}:{record.namespace}",
            "reason": f"source changed (source_hash {record.source_hash[:12]})",
        }
        return self._client.scoped_record(
            "PATCH", record.namespace, record.record_id, body
        )


def stored_source_hash(stored: Mapping[str, Any]) -> str:
    content = stored.get("content")
    if not isinstance(content, str):
        return ""
    try:
        envelope = json.loads(content)
    except json.JSONDecodeError:
        return ""
    if not isinstance(envelope, dict):
        return ""
    value = envelope.get("source_hash")
    return value if isinstance(value, str) else ""


def content_with_revision(
    record: PlannedRecord, revision: int, supersedes: int | None
) -> PlannedRecord:
    """Re-render a planned record at a new revision (content hash unchanged)."""
    envelope = json.loads(record.content)
    envelope["revision"] = revision
    envelope["supersedes"] = "" if supersedes is None else str(supersedes)
    content = record_contract.canonical_json(envelope)
    return PlannedRecord(
        namespace=record.namespace,
        key=record.key,
        record_id=record.record_id,
        board_id=record.board_id,
        commit=record.commit,
        classification=record.classification,
        store_kind=record.store_kind,
        content=content,
        source_hash=record.source_hash,
        effective_at=record.effective_at,
    )


def measure_duplicates(projects: Sequence[ProjectPlan], writer: Writer) -> None:
    """Read-only duplicate census (default ``--dry-run --token-file``)."""
    for project in projects:
        duplicates = 0
        for record in project.planned:
            stored = writer.read(record.namespace, record.record_id)
            if stored is not None and stored_source_hash(stored) == record.source_hash:
                duplicates += 1
        project.duplicates = duplicates


@dataclass
class ApplyTotals:
    created: int = 0
    revised: int = 0
    duplicates: int = 0
    failed: int = 0

    def view(self) -> dict:
        return {
            "created": self.created,
            "revised": self.revised,
            "duplicates": self.duplicates,
            "failed": self.failed,
        }


def apply_plans(
    projects: Sequence[ProjectPlan],
    writer: Writer,
    actions: list[dict],
) -> ApplyTotals:
    """Seed every planned record: create / duplicate-skip / revision.

    The read-before-write is what makes a rerun idempotent: the wire itself
    answers an identical create replay with ``409 RECORD_EXISTS`` (measured
    2026-12-06), which is a refusal the client never retries — so a lost
    response must be adopted by re-reading and comparing the content hash
    rather than surfaced as an error.
    """
    totals = ApplyTotals()
    _, refused, _ = _wire()
    for project in projects:
        duplicates = 0
        for record in project.planned:
            stored = writer.read(record.namespace, record.record_id)
            if stored is None:
                try:
                    result = writer.create(record)
                except refused as exc:
                    if exc.code != "RECORD_EXISTS":
                        raise
                    stored = writer.read(record.namespace, record.record_id)
                    if stored is None:
                        raise
                else:
                    totals.created += 1
                    actions.append(
                        {
                            "namespace": record.namespace,
                            "record_id": record.record_id,
                            "board_id": record.board_id,
                            "action": "created",
                            "revision": result.get("revision"),
                            "source_hash": record.source_hash,
                        }
                    )
                    continue
            if stored_source_hash(stored) == record.source_hash:
                duplicates += 1
                continue
            revision = int(stored.get("revision") or 1)
            updated = content_with_revision(record, revision + 1, revision)
            result = writer.update(updated, revision)
            totals.revised += 1
            actions.append(
                {
                    "namespace": record.namespace,
                    "record_id": record.record_id,
                    "board_id": record.board_id,
                    "action": "revised",
                    "revision": result.get("revision"),
                    "supersedes": result.get("supersedes"),
                    "source_hash": record.source_hash,
                }
            )
        project.duplicates = duplicates
        totals.duplicates += duplicates
    return totals


# ---------------------------------------------------------------------------
# verification (read-only): records + per-project keyword recall
# ---------------------------------------------------------------------------


def recall_hits(
    base_url: str, token: str, namespace: str, query: str, limit: int = 5
) -> list[dict]:
    """Keyword recall against DuckBrain's memories surface (offline FTS leg)."""
    _, _, unavailable = _wire()
    params = urllib.parse.urlencode(
        {"namespace": namespace, "contains": query, "limit": limit}
    )
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/memories?{params}",
        headers={"x-api-key": token},
        method="GET",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:200]
        raise unavailable("recall", f"http {exc.code} {detail}") from exc
    rows = payload.get("memories") if isinstance(payload, dict) else None
    return [row for row in rows or [] if isinstance(row, dict)]


def verify_plans(
    projects: Sequence[ProjectPlan],
    writer: Writer,
    *,
    base_url: str,
    token: str,
) -> tuple[list[dict], list[dict]]:
    """Read back every planned record and prove one keyword hit per project."""
    record_checks: list[dict] = []
    recall_checks: list[dict] = []
    for project in projects:
        for record in project.planned:
            stored = writer.read(record.namespace, record.record_id)
            ok = (
                stored is not None
                and stored_source_hash(stored) == record.source_hash
                and stored.get("kind") == record.store_kind
            )
            record_checks.append(
                {
                    "namespace": record.namespace,
                    "record_id": record.record_id,
                    "board_id": record.board_id,
                    "kind": record.store_kind,
                    "classification": record.classification,
                    "revision": (stored or {}).get("revision"),
                    "source_hash_matches": bool(ok),
                    "found": stored is not None,
                }
            )
        if not project.planned:
            recall_checks.append(
                {
                    "namespace": project.namespace,
                    "query": "",
                    "hits": [],
                    "record_id": "",
                    "score": None,
                    "found": False,
                    "reason": "project has no seeded record",
                }
            )
            continue
        target = project.planned[0]
        query = target.board_id
        hits = recall_hits(base_url, token, project.namespace, query)
        match = next(
            (
                hit
                for hit in hits
                if str(hit.get("key") or "").endswith(target.record_id)
            ),
            None,
        )
        recall_checks.append(
            {
                "namespace": project.namespace,
                "query": query,
                "record_id": target.record_id,
                "memory_id": (match or {}).get("id"),
                "score": (match or {}).get("score"),
                "hits": len(hits),
                "found": match is not None,
            }
        )
    return record_checks, recall_checks


# ---------------------------------------------------------------------------
# manifest / CLI
# ---------------------------------------------------------------------------


def build_manifest(
    projects: Sequence[ProjectPlan],
    excluded: Sequence[dict],
    *,
    mode: str,
    registry: str,
    base_url: str,
    records_per_project: int,
    with_docs: bool,
    token_supplied: bool,
    actions: Sequence[dict] | None = None,
    denylist: Sequence[dict] | None = None,
) -> dict:
    planned = sum(len(project.planned) for project in projects)
    duplicates = sum(project.duplicates or 0 for project in projects)
    refusals = sum(len(project.refusals) for project in projects)
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": mode,
        "registry": str(registry),
        "base_url": base_url,
        "records_per_project": records_per_project,
        "with_docs": with_docs,
        "duplicates_measured": bool(token_supplied),
        "totals": {
            "projects": len(projects),
            "planned_writes": planned,
            "duplicates": duplicates if token_supplied else None,
            "refusals": refusals,
            "excluded": len(excluded),
            "empty_projects": sum(1 for project in projects if not project.planned),
            "created": sum(1 for a in actions or [] if a.get("action") == "created"),
            "revised": sum(1 for a in actions or [] if a.get("action") == "revised"),
        },
        "denylist_findings": list(denylist or []),
        "projects": [project.manifest_view() for project in projects],
        "excluded": list(excluded),
    }


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def read_token(path: Path) -> str:
    data = json.loads(path.expanduser().read_text(encoding="utf-8"))
    token = data.get("token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token.strip():
        raise ValueError("token file missing .token")
    return token


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--token-file", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="manifest only (default)")
    mode.add_argument("--apply", action="store_true", help="seed the live fabric")
    mode.add_argument("--verify", action="store_true", help="read-only verification")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--run-log", type=Path)
    parser.add_argument("--recall-out", type=Path)
    parser.add_argument(
        "--records-per-project", type=int, default=DEFAULT_RECORDS_PER_PROJECT
    )
    parser.add_argument("--no-docs", action="store_true", help="skip the doc index")
    parser.add_argument("--limit-projects", type=int, default=0)
    return parser.parse_args(argv)


def main(argv: Sequence[str]) -> int:
    from memory_fabric.config import ConfigError

    args = parse_args(argv)
    if args.records_per_project < 1:
        print("preload: --records-per-project must be >= 1", file=sys.stderr)
        return EXIT_USAGE
    mode = "apply" if args.apply else "verify" if args.verify else "dry-run"

    try:
        rows = read_registry(args.registry)
    except (OSError, sqlite3.Error) as exc:
        print(f"preload: registry unreadable: {exc}", file=sys.stderr)
        return EXIT_ERROR
    try:
        projects, excluded = discover_projects(
            rows,
            records_per_project=args.records_per_project,
            with_docs=not args.no_docs,
        )
    except (ConfigError, OSError, ValueError) as exc:
        print(f"preload: discovery failed: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if args.limit_projects:
        projects = projects[: args.limit_projects]

    findings = denylist_findings(projects)
    token = ""
    if args.token_file is not None:
        try:
            token = read_token(args.token_file)
        except (OSError, ValueError, json.JSONDecodeError):
            print("preload: token file unreadable or invalid", file=sys.stderr)
            return EXIT_TOKEN
    if mode in {"apply", "verify"} and not token:
        print(f"preload: --{mode} requires --token-file", file=sys.stderr)
        return EXIT_TOKEN

    http_client, refused, unavailable = _wire()
    writer = (
        ScopedWriter(http_client(base_url=args.base_url, api_key=token))
        if token
        else None
    )
    if mode in {"apply", "verify"} and writer is None:  # guarded above, typed here
        print(f"preload: --{mode} requires --token-file", file=sys.stderr)
        return EXIT_TOKEN
    actions: list[dict] = []
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    status = "ok"
    exit_code = EXIT_OK
    record_checks: list[dict] = []
    recall_checks: list[dict] = []

    if findings:
        status = "denylist_failed"
        exit_code = EXIT_DENYLIST
    elif mode == "dry-run" and writer is not None:
        measure_duplicates(projects, writer)
    elif mode == "apply":
        if writer is None:  # unreachable: guarded above; narrows for the caller
            print("preload: --apply requires --token-file", file=sys.stderr)
            return EXIT_TOKEN
        try:
            apply_plans(projects, writer, actions)
        except (refused, unavailable) as exc:
            status = "wire_failed"
            exit_code = EXIT_ERROR
            actions.append(
                {
                    "action": "failed",
                    "error": str(exc),
                    "code": getattr(exc, "code", ""),
                }
            )
    elif mode == "verify":
        if writer is None:  # unreachable: guarded above; narrows for the caller
            print("preload: --verify requires --token-file", file=sys.stderr)
            return EXIT_TOKEN
        try:
            record_checks, recall_checks = verify_plans(
                projects,
                writer,
                base_url=args.base_url,
                token=token,
            )
        except (refused, unavailable) as exc:
            status = "wire_failed"
            exit_code = EXIT_ERROR
            recall_checks.append({"error": str(exc)})
        else:
            missing_records = [c for c in record_checks if not c["source_hash_matches"]]
            missing_recall = [c for c in recall_checks if not c["found"]]
            if missing_records or missing_recall:
                status = "verify_failed"
                exit_code = EXIT_VERIFY

    manifest = build_manifest(
        projects,
        excluded,
        mode=mode,
        registry=str(args.registry),
        base_url=args.base_url,
        records_per_project=args.records_per_project,
        with_docs=not args.no_docs,
        token_supplied=bool(token),
        actions=actions,
        denylist=findings,
    )
    if args.manifest:
        write_json(args.manifest, manifest)
    else:
        print(json.dumps(manifest, indent=2, sort_keys=True))

    log = {
        "status": status,
        "mode": mode,
        "started_at": started,
        "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "registry": str(args.registry),
        "base_url": args.base_url,
        "actions": actions,
        "denylist_findings": findings,
        "record_checks": record_checks,
        "recall_checks": recall_checks,
        "totals": manifest["totals"],
    }
    if args.run_log:
        write_json(args.run_log, log)
    if args.recall_out:
        write_json(
            args.recall_out,
            {
                "generated_at": log["finished_at"],
                "base_url": args.base_url,
                "recall": recall_checks,
                "records": record_checks,
            },
        )

    print(
        json.dumps(
            {
                "status": status,
                "mode": mode,
                "projects": manifest["totals"]["projects"],
                "planned_writes": manifest["totals"]["planned_writes"],
                "duplicates": manifest["totals"]["duplicates"],
                "refusals": manifest["totals"]["refusals"],
                "excluded": manifest["totals"]["excluded"],
                "denylist_findings": len(findings),
                "created": manifest["totals"]["created"],
                "revised": manifest["totals"]["revised"],
                "recall_found": sum(1 for c in recall_checks if c.get("found")),
            },
            sort_keys=True,
        )
    )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
