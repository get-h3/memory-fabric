#!/usr/bin/env python3
"""MFP-047 — five-lane live pilot battery (raw wire, exact status codes).

Each lane is a real fleet project family, seeded by `preload_projects.py`, then
proven through the REAL fabric surfaces:

  AC2 tag      — a session tagged `project=<lane-ns>` resolves scoped to that
                 namespace (mount URIs + a scoped write that lands there)
  AC3 recall   — a seeded board row is recalled by keyword prefetch
  AC4 mount    — >=1 mount applies and SERVES BYTES (content_chars > 0)
  AC5 CRUD     — create 201 -> read 200 -> update rev2 -> forget tombstone ->
                 read-after-forget 410 RECORD_DELETED
  AC5b refusal — a write into another lane's namespace is 403 namespace_scope
                 and leaves ZERO residue (that lane's own token reads 404)
  AC6 budget   — the reported cap, an ATTEMPTED over-cap write refused at a
                 named layer (status + code + record id), and the usage_source
                 the plugin can honestly name (never "enforced" from tool success)
  AC7 hygiene  — recalled/written text carries no secret shape, no scratch path
  AC5c cleanup — every control record this run created is deleted by the ROWS
                 it wrote and proven absent, then the lane is re-scanned for
                 pilot-prefixed residue (the audit's grep must find nothing)

Two least-privilege tokens per lane, because the `--fabric-writer` preset carries
an explicit tableGrants map that deliberately excludes `memories` (SERVER-GAP S4):
  * read token  — role writer, no table map: mounts + prefetch
  * write token — --fabric-writer: scoped-records writes
Wire calls use urllib so a 410/404 can never be mistaken for a 200.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from memory_fabric import record_contract
from memory_fabric.client import WireUnavailable
from memory_fabric.controller import MemoryFabricProvider

REPO_ROOT = Path(__file__).resolve().parents[1]

WEB_ROOT = "http://127.0.0.1:3000"
BASE = f"{WEB_ROOT}/api/fabric/v1"
LANES = [
    ("memory-fabric", "memory-fabric-foreman", "/home/kara/memory-fabric-plugin"),
    ("code-factory", "code-factory-pm", "/home/kara/code-factory"),
    ("chd", "chd-foreman", "/home/kara/chd-service"),
    ("eduos", "eduos-dexdat-com-co-foreman", "/home/kara/eduos.dexdat.com.co"),
    ("auger", "auger-foreman", "/home/kara/auger"),
]

SECRET_PATTERNS = [
    (re.compile(r"\bsk-[A-Za-z0-9_-]{12,}"), "openai-style key"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}"), "github token"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"), "slack token"),
    (re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY"), "private key"),
    (re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}"), "bearer token"),
]
SCRATCH_PATTERNS = [
    re.compile(r"/home/kara/\.hermes/cache/scratch"),
    re.compile(r"/tmp/[A-Za-z0-9_-]{4,}"),
]


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def read_token(path: Path) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    token = data.get("token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token.strip():
        raise ValueError(f"no token in {path.name}")
    return token


def wire(
    method: str, path: str, token: str, body: dict | None = None
) -> tuple[int, dict]:
    req = urllib.request.Request(BASE + path, method=method)
    req.add_header("x-api-key", token)
    req.add_header("X-Fabric-Version", "1")
    req.add_header("Content-Type", "application/json")
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(req, data=data, timeout=20) as resp:
            raw = resp.read().decode()
            return resp.status, (
                json.loads(raw) if raw.strip().startswith("{") else {"raw": raw[:200]}
            )
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, {"raw": raw[:200]}


def hygiene(text: str) -> list[str]:
    hits = [
        f"secret-shape: {label}"
        for pattern, label in SECRET_PATTERNS
        if pattern.search(text)
    ]
    hits += ["scratch-path" for pattern in SCRATCH_PATTERNS if pattern.search(text)]
    return hits


# The fabric store writes a scoped record as append-only MEMORY rows, one per
# revision, all under one deterministic key. The record id is what the fabric
# route addresses; the memory ROW id is what the cleanup has to tombstone.
SCOPED_KEY_PREFIX = "/fabric/scoped/"
PILOT_RECORD_PREFIXES = ("mfp047-", "mfp055-")


def scoped_record_id(key: str) -> str:
    """``/fabric/scoped/<record id>`` -> ``<record id>``; '' for other rows."""
    if not key.startswith(SCOPED_KEY_PREFIX):
        return ""
    return key[len(SCOPED_KEY_PREFIX) :]


class MemoryRowClient:
    """Row-level surface of the fabric store (``/api/memories``).

    Why a separate client: `DELETE /api/fabric/v1/scoped-records/<id>` only
    appends the NEXT revision as a tombstone. After the AC5 leg has forgotten
    its record, that route answers 410 forever, while the rows the leg wrote
    still match the pilot label — which is exactly the residue MFP-048 found.
    Removing it is a row-level operation, addressed by the ROW id (a uuid),
    which duckbrain's forget tombstones in place (newest row per id wins and
    tombstoned ids are dropped from listings, while the JSONL stays append-only).

    The token is the lane's READ token on purpose: the `--fabric-writer`
    preset's tableGrants map excludes `memories` (SERVER-GAP S4), so it is the
    no-table-map principal that the memories surface admits.
    """

    def __init__(self, token: str, base: str = WEB_ROOT):
        self._token = token
        self._base = base

    def _call(
        self, method: str, path: str, params: dict | None = None
    ) -> tuple[int, dict]:
        query = f"?{urllib.parse.urlencode(params)}" if params else ""
        req = urllib.request.Request(self._base + path + query, method=method)
        req.add_header("x-api-key", self._token)
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                raw = resp.read().decode()
                return resp.status, (
                    json.loads(raw) if raw.strip().startswith("{") else {}
                )
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode()
            try:
                return exc.code, json.loads(raw)
            except ValueError:
                return exc.code, {"raw": raw[:200]}

    def list_rows(self, namespace: str, prefix: str, limit: int = 1000) -> list[dict]:
        """Every memory row whose key starts with ``prefix`` (paged)."""
        rows: list[dict] = []
        cursor: str | None = None
        while True:
            params = {"namespace": namespace, "prefix": prefix, "limit": limit}
            if cursor:
                params["cursor"] = cursor
            status, body = self._call("GET", "/api/memories", params)
            if status != 200:
                raise WireUnavailable(
                    "memories.list", f"HTTP {status} {str(body)[:120]}"
                )
            rows.extend(body.get("items") or [])
            cursor = body.get("next_cursor")
            if not cursor:
                return [r for r in rows if str(r.get("key") or "").startswith(prefix)]

    def delete_row(self, namespace: str, row_id: str) -> int:
        """Tombstone one memory row by its row id; returns the HTTP status."""
        status, _body = self._call(
            "DELETE",
            f"/api/memories/{urllib.parse.quote(row_id, safe='')}",
            {"namespace": namespace},
        )
        return status

    def read_row(self, namespace: str, row_id: str) -> int:
        """Read one memory row by its row id; 404 once it is tombstoned."""
        status, _body = self._call(
            "GET",
            f"/api/memories/{urllib.parse.quote(row_id, safe='')}",
            {"namespace": namespace},
        )
        return status


def cleanup_target_ids(record_id: str, budget: dict | None) -> list[str]:
    """The ids a lane's legs are KNOWN to have persisted (deduped, ordered).

    The CRUD record is always written by the AC5 leg. The budget leg's two arms
    are REFUSED by construction — and a refused write leaves no row — so an arm
    id is cleaned only when that arm reports ``persisted: True``. Anything not
    provably written is not targeted: a delete for a row that never existed
    proves nothing and hides real residue behind a green count.
    """
    ids = [record_id]
    refusal = (budget or {}).get("refusal") or {}
    for arm in ("server", "plugin"):
        arm_block = refusal.get(arm) or {}
        if arm_block.get("persisted") is True and arm_block.get("record_id"):
            ids.append(str(arm_block["record_id"]))
    return list(dict.fromkeys(i for i in ids if i))


def cleanup_created_rows(client, namespace: str, record_ids) -> dict:
    """Delete the rows of ``record_ids`` and report exactly what remains.

    ``attempted`` / ``deleted`` count ROWS, not records: each revision the leg
    wrote leaves one row under ``/fabric/scoped/<record_id>``. Only the record
    ids handed in are listed for deletion, so nothing else can be touched.

    ``residual_ids`` is namespace-wide ON PURPOSE. It is the set of
    pilot-prefixed records still readable after the cleanup — exactly what the
    audit's grep would match, whether this leg wrote them or an earlier run
    did. A run that leaves any of them reports ``ok: False`` and fails the
    lane, which is the difference between "my own ids are gone" and "the
    namespace is clean".
    """
    block: dict = {
        "namespace": namespace,
        "records": list(record_ids),
        "rows_seen": 0,
        "attempted": 0,
        "deleted": 0,
        "absent_after": 0,
        "failed": [],
        "residual_ids": [],
    }
    for record_id in record_ids:
        try:
            rows = client.list_rows(namespace, SCOPED_KEY_PREFIX + record_id)
        except WireUnavailable as exc:
            block["failed"].append(
                {"record_id": record_id, "kind": "list", "error": str(exc)[:160]}
            )
            continue
        for row in rows:
            row_id = str(row.get("id") or "")
            if not row_id:
                block["failed"].append(
                    {"record_id": record_id, "kind": "list", "error": "row without id"}
                )
                continue
            block["rows_seen"] += 1
            block["attempted"] += 1
            status = client.delete_row(namespace, row_id)
            if status == 204:
                block["deleted"] += 1
            else:
                block["failed"].append(
                    {
                        "record_id": record_id,
                        "row_id": row_id,
                        "kind": "delete",
                        "status": status,
                    }
                )
            read_status = client.read_row(namespace, row_id)
            if read_status == 404:
                block["absent_after"] += 1
            else:
                block["failed"].append(
                    {
                        "record_id": record_id,
                        "row_id": row_id,
                        "kind": "read-after",
                        "status": read_status,
                    }
                )

    # Namespace-wide residue scan: what a repeat of the audit's grep would find.
    try:
        listed = client.list_rows(namespace, SCOPED_KEY_PREFIX)
    except WireUnavailable as exc:
        block["failed"].append({"kind": "residue-scan", "error": str(exc)[:160]})
        listed = []
    block["residual_ids"] = sorted(
        {
            record_id
            for record_id in (scoped_record_id(str(r.get("key") or "")) for r in listed)
            if record_id.startswith(PILOT_RECORD_PREFIXES)
        }
    )
    block["ok"] = (
        not block["failed"]
        and block["deleted"] == block["attempted"]
        and not block["residual_ids"]
    )
    return block


def _project_board_ids(workdir: str) -> set[str]:
    board = Path(workdir) / ".coding-hermes" / "board" / "tasks.jsonl"
    ids: set[str] = set()
    if not board.is_file():
        return ids
    try:
        for line in board.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row.get("id"), str):
                ids.add(row["id"])
    except OSError:
        return set()
    return ids


def recalled_kind_rows(
    ns: str, workdir: str, read_token: str, limit: int = 200
) -> dict:
    """AC3 recall leg: kind completed|prd rows whose content traces to THIS project.

    Reads the lane's own memories through the same surface the mount read uses,
    keeps only ``kind: completed`` / ``kind: prd`` rows, and accepts a row only
    when the board id it carries is present in the project's own board file (or a
    document path it carries exists in the project's tree). Nothing is inferred
    from the namespace name.
    """
    board_ids = _project_board_ids(workdir)
    query = urllib.parse.urlencode({"namespace": ns, "limit": limit})
    req = urllib.request.Request(f"http://127.0.0.1:3000/api/memories?{query}")
    req.add_header("x-api-key", read_token)
    try:
        payload = json.load(urllib.request.urlopen(req, timeout=90))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return {
            "ok": False,
            "error": str(exc)[:160],
            "traceable": False,
            "board_rows_seen": len(board_ids),
        }

    kinds: dict[str, int] = {}
    traceable: list[dict] = []
    for item in payload.get("items", []) or []:
        body = item.get("content") or ""
        try:
            envelope = json.loads(body)
        except ValueError:
            envelope = {}
        if not isinstance(envelope, dict):
            envelope = {}
        # Scoped records carry an envelope: {kind, id, record_id, content: "<json>"}.
        # The project payload (board_id / documents) is the inner JSON string.
        payload_row = envelope
        inner = envelope.get("content")
        if isinstance(inner, str) and inner.lstrip().startswith("{"):
            try:
                decoded = json.loads(inner)
            except ValueError:
                decoded = None
            if isinstance(decoded, dict):
                payload_row = decoded
        kind = envelope.get("kind") or item.get("kind") or payload_row.get("kind")
        kinds[str(kind)] = kinds.get(str(kind), 0) + 1
        if kind not in ("completed", "prd"):
            continue
        board_id = payload_row.get("board_id")
        matched = [board_id] if board_id in board_ids else []
        for doc in payload_row.get("documents") or []:
            if not isinstance(doc, dict):
                continue
            rel = doc.get("path")
            if rel and (Path(workdir) / str(rel)).is_file():
                matched.append(str(rel))
        if matched:
            traceable.append(
                {
                    "kind": kind,
                    "board_id": board_id or None,
                    "matched": matched[:3],
                    "record": envelope.get("id") or envelope.get("record_id"),
                }
            )
    return {
        "ok": True,
        "kinds": kinds,
        "traceable": bool(traceable),
        "traceable_rows": traceable[:3],
        "board_rows_seen": len(board_ids),
        "records_seen": len(payload.get("items", []) or []),
    }


@contextlib.contextmanager
def counting_client_calls(client: object) -> Iterator[dict[str, int]]:
    """Count every public client call made inside the block.

    Wraps every non-underscore callable on the live wire client and restores
    the originals on exit, so a caller can prove "this refusal made no wire
    I/O" instead of asserting it.
    """
    counts: dict[str, int] = {}
    originals: dict[str, object] = {}
    if client is not None:
        for name in dir(client):
            if name.startswith("_"):
                continue
            attr = getattr(client, name, None)
            if not callable(attr):
                continue
            originals[name] = attr

            def wrapper(*a, __name=name, __fn=attr, **kw):
                counts[__name] = counts.get(__name, 0) + 1
                return __fn(*a, **kw)

            setattr(client, name, wrapper)
    try:
        yield counts
    finally:
        for name, fn in originals.items():
            setattr(client, name, fn)


def zero_wire_refusal(provider, other_ns: str) -> dict:
    """AC5 zero-wire leg: a write naming an UNDECLARED project is refused LOCALLY.

    Counters every public client call while the tool call runs; the refusal must
    come back with ``UNDECLARED_NAMESPACE`` and the counter must stay at zero —
    that is what "zero wire I/O" means, and it is a different claim from the
    server-side 403 leg.
    """
    client = getattr(provider, "_client", None)
    with counting_client_calls(client) as counts:
        raw = provider.handle_tool_call(
            "fabric_write",
            {
                "project": other_ns,
                "id": "mfp047-zero-wire-control",
                "kind": "lesson",
                "source": "MFP-047",
                "content": "must never reach the wire",
            },
        )
    body = json.loads(raw) if isinstance(raw, str) else raw
    reason = str((body or {}).get("reason") or "")
    return {
        "status": (body or {}).get("status"),
        "reason": reason[:160],
        "undeclared_namespace": "UNDECLARED_NAMESPACE" in reason,
        "wire_calls": sum(counts.values()),
        "ok": (body or {}).get("status") == "refused"
        and "UNDECLARED_NAMESPACE" in reason
        and sum(counts.values()) == 0,
    }


def prove_cap_refusal(provider, ns: str, write_tok: str, cap_bytes) -> dict:
    """Attempt an over-cap record write at BOTH layers and record what refused.

    Layer 1 — the plugin's shipped write path: ``fabric_remember`` with a body
    larger than the per-record cap must come back refused with
    ``SIZE_OVER_CAP`` and ZERO client calls, because the cap is checked before
    any wire I/O.
    Layer 2 — the server, which is the authority: the same oversized body is
    POSTed straight to ``/scoped-records`` (bypassing the plugin) and the HTTP
    status and envelope code are recorded verbatim.

    Neither arm can persist: the plugin arm refuses before the wire, and the
    raw arm's body is over the server's cap by construction. A run where the
    server accepts is reported as such — never inferred from the plugin arm.
    """
    cap = int(cap_bytes or record_contract.RECORD_MAX_CANONICAL_BYTES)
    content = "x" * (cap + 4096)
    stamp = utc_stamp().lower()
    server_id = f"mfp055-overcap-wire-{stamp}-{uuid.uuid4().hex[:8]}"
    # A create derives its id from (namespace, key, content); naming it here is
    # the id the refused write WOULD have targeted, not an invented one.
    key = "mfp-055-overcap-proof"
    plugin_id = record_contract.derive_record_id(ns, key, content)

    client = getattr(provider, "_client", None)
    with counting_client_calls(client) as counts:
        raw = provider.handle_tool_call(
            "fabric_remember",
            {
                "project": ns,
                "key": key,
                "kind": "lesson",
                "content": content,
            },
        )
    tool_body = json.loads(raw) if isinstance(raw, str) else (raw or {})
    plugin_arm = {
        "record_id": plugin_id,
        "content_chars": len(content),
        "status": tool_body.get("status"),
        "code": tool_body.get("code"),
        "persisted": tool_body.get("persisted"),
        "wire_calls": sum(counts.values()),
    }
    plugin_arm["refused"] = (
        plugin_arm["status"] == "refused"
        and plugin_arm["code"] == "SIZE_OVER_CAP"
        and plugin_arm["persisted"] is False
        and plugin_arm["wire_calls"] == 0
    )

    payload = {
        "id": server_id,
        "project_ns": ns,
        "project": ns,
        "kind": "lesson",
        "source": "MFP-055",
        "content": content,
    }
    status, body = wire("POST", "/scoped-records", write_tok, payload)
    server_arm = {
        "record_id": server_id,
        "content_chars": len(content),
        "request_body_bytes": len(json.dumps(payload).encode()),
        "http_status": status,
        "code": body.get("code"),
        "error": str(body.get("error") or "")[:200],
        "persisted": body.get("persisted"),
    }
    server_arm["refused"] = status == 400 and server_arm["code"] == "SIZE_OVER_CAP"

    # The layer named here is the outermost one that actually stopped the
    # write: the server when it refuses the raw body, otherwise the plugin's
    # pre-wire check, otherwise nothing.
    if server_arm["refused"]:
        layer = "server"
    elif plugin_arm["refused"]:
        layer = "plugin-pre-wire"
    else:
        layer = "none"
    primary = server_arm if layer == "server" else plugin_arm
    return {
        "attempted": True,
        "layer": layer,
        "status": (primary.get("http_status") or primary.get("status"))
        if layer != "none"
        else None,
        "code": primary.get("code") if layer != "none" else None,
        "record_id": primary.get("record_id") if layer != "none" else server_id,
        "cap_bytes": cap,
        "oversized_chars": len(content),
        "plugin": plugin_arm,
        "server": server_arm,
    }


def budget_evidence(provider, ns: str, write_tok: str) -> dict:
    """``fabric_budget``'s observed facts, plus a real over-cap refusal attempt.

    The old block called the tool, saw a dict, and reported ``enforced`` (later
    ``visible``) — a claim about enforcement that no refusal had ever tested.
    This records what was OBSERVED: the reported cap, the usage source the
    plugin can honestly name, and a refusal proven at both layers.
    """
    budget = json.loads(provider.handle_tool_call("fabric_budget", {}))
    raw_report = budget.get("budget")
    report: dict = raw_report if isinstance(raw_report, dict) else {}
    raw_kind = report.get("per_kind")
    per_kind: dict = raw_kind if isinstance(raw_kind, dict) else {}
    raw_classes = report.get("classes")
    classes: dict = raw_classes if isinstance(raw_classes, dict) else {}
    raw_record = report.get("per_record")
    per_record: dict = raw_record if isinstance(raw_record, dict) else {}
    cap_bytes = per_record.get("cap_bytes")

    refusal = prove_cap_refusal(provider, ns, write_tok, cap_bytes)
    proof = (
        f"over-cap write ({refusal['oversized_chars']} chars > cap {refusal['cap_bytes']}) "
        f"refused at layer={refusal['layer']}"
    )
    if refusal["server"]["refused"]:
        proof += (
            f": server HTTP {refusal['server']['http_status']} "
            f"{refusal['server']['code']} (record {refusal['server']['record_id']})"
        )
    else:
        proof += (
            f": server answered HTTP {refusal['server']['http_status']} "
            f"code={refusal['server']['code'] or 'none'} — NOT enforced server-side"
        )
    if refusal["plugin"]["refused"]:
        proof += (
            f"; plugin pre-wire refused {refusal['plugin']['code']} with "
            f"{refusal['plugin']['wire_calls']} client call(s)"
        )
    else:
        proof += (
            f"; plugin path did NOT refuse pre-wire ({refusal['plugin']['status']}/"
            f"{refusal['plugin']['code'] or 'none'}, "
            f"{refusal['plugin']['wire_calls']} client call(s))"
        )

    return {
        "status": budget.get("status"),
        "project": report.get("project") or budget.get("project"),
        "kinds": sorted(per_kind.keys()),
        "kinds_with_cap": sorted(
            k for k, v in per_kind.items() if isinstance(v, dict) and v.get("cap_bytes")
        ),
        "ttl_classes": {k: (v or {}).get("ttl_days") for k, v in classes.items()},
        "max_revisions_per_key": report.get("max_revisions_per_key"),
        "cap_bytes": cap_bytes,
        "usage_source": report.get("usage_source"),
        "usage_source_detail": report.get("usage_source_detail"),
        "usage_measured": report.get("measured"),
        "refusal": refusal,
        "proof": proof,
        "report": report,
    }


def keyword_search(ns: str, term: str, token: str) -> tuple[int, int, str]:
    query = urllib.parse.urlencode({"namespace": ns, "q": term, "limit": 5})
    req = urllib.request.Request(f"http://127.0.0.1:3000/api/search?{query}")
    req.add_header("x-api-key", token)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, 0, ""
    items = data.get("items") or []
    hits = [i for i in items if term.lower() in str(i.get("content", "")).lower()]
    sample = str(hits[0].get("key")) if hits else ""
    return 200, len(hits), sample


def cleanup_residue(lane_record: dict) -> list[str]:
    """The pilot-prefixed ids a lane's run left behind ([] means clean)."""
    block = lane_record.get("cleanup")
    if not isinstance(block, dict):
        return []
    residual = block.get("residual_ids")
    return [str(i) for i in residual] if isinstance(residual, list) else []


def probe_lane(
    alias: str,
    ns: str,
    workdir: str,
    read_tok: str,
    write_tok: str,
    other_ns: str,
    other_write_tok: str,
    keyword: str,
) -> dict:
    stamp = utc_stamp()
    session_id = f"mfp047-pilot-{alias}-{stamp}-{uuid.uuid4().hex[:8]}"
    record_id = f"mfp047-crud-{alias}-{stamp.lower()}"
    out: dict = {
        "alias": alias,
        "namespace": ns,
        "workdir": workdir,
        "keyword": keyword,
        "session_id": session_id,
    }

    token_root = Path(tempfile.mkdtemp(prefix=f"mfp047-{alias}-"))
    previous_key = os.environ.get("DUCKBRAIN_FABRIC_API_KEY")
    text = ""
    stats: dict = {}
    mounts: list = []
    try:
        os.environ["DUCKBRAIN_FABRIC_API_KEY"] = read_tok
        template = (REPO_ROOT / "memory_fabric" / "defaults" / "coding.yaml").read_text(
            encoding="utf-8"
        )
        start = template.index("\nprojects:\n")
        end = template.index(
            "\n# ---------------------------------------------------------------------------",
            start,
        )
        (token_root / "coding.yaml").write_text(
            template[:start] + "\nprojects: {}\n" + template[end:], encoding="utf-8"
        )
        provider = MemoryFabricProvider(profile="coding", config_root=str(token_root))
        provider.initialize(
            session_id,
            session_tags={
                "project": ns,
                "grade": "declared",
                "chat_id": f"mfp047-pilot-{alias}",
                "thread_id": f"mfp047-pilot-{alias}-thread",
                "task_id": "MFP-047",
                "mode": "verification",
                "workspace": workdir,
            },
        )
        if keyword:
            text = provider.prefetch(keyword, session_id=session_id) or ""
        stats = provider.stats() or {}
        mounts = [
            {
                "uri": getattr(e, "uri", ""),
                "status": getattr(e, "status", ""),
                "served_chars": getattr(e, "served_chars", 0),
                "content_chars": len(getattr(e, "content", "") or ""),
                "detail": getattr(e, "detail", "")[:160],
            }
            for e in getattr(provider, "_mounts", [])
        ]
    finally:
        if previous_key is None:
            os.environ.pop("DUCKBRAIN_FABRIC_API_KEY", None)
        else:
            os.environ["DUCKBRAIN_FABRIC_API_KEY"] = previous_key
        shutil.rmtree(token_root, ignore_errors=True)

    out["stats"] = {
        k: stats.get(k)
        for k in ("scoped", "grade", "mounted", "mounts", "degraded_reason")
    }
    out["mounts"] = mounts
    out["prefetch_chars"] = len(text)
    search_status, search_hits, search_key = (
        keyword_search(ns, keyword, read_tok) if keyword else (0, 0, "")
    )
    out["recall"] = {
        "keyword": keyword,
        "search_status": search_status,
        "search_hits": search_hits,
        "search_hit_key": search_key,
        "prefetch_contained_keyword": bool(keyword) and keyword in text,
        "recalled": search_status == 200 and search_hits >= 1,
        "namespaced_mount_uri": any(f"/{ns}/" in m["uri"] for m in mounts),
    }
    out["budget_keys"] = sorted(
        k for k in stats if any(w in k.lower() for w in ("budget", "pin", "spend"))
    )

    # AC6 — budget + pin policy visible, plus a REAL over-cap refusal. The old
    # block reported `enforced` (later `visible`) merely because the tool
    # answered with a dict: a claim about enforcement nothing had tested. This
    # records what was observed — the cap, an attempted over-cap write refused
    # at a named layer, and the usage_source the plugin can honestly name.
    try:
        out["budget"] = budget_evidence(provider, ns, write_tok)
    except (ValueError, TypeError, KeyError, RuntimeError, WireUnavailable) as exc:
        out["budget"] = {
            "status": "error",
            "error": str(exc)[:200],
            "refusal": {"attempted": False, "layer": None, "code": None},
            "proof": f"budget evidence unavailable: {str(exc)[:160]}",
        }

    legs = []
    s, b = wire(
        "POST",
        "/scoped-records",
        write_tok,
        {
            "id": record_id,
            "project_ns": ns,
            "project": ns,
            "kind": "lesson",
            "source": "MFP-047",
            "content": f"{alias} pilot round-trip control record.",
        },
    )
    legs.append(
        {
            "verb": "create",
            "status": s,
            "revision": b.get("revision"),
            "receipt": b.get("receipt_id"),
        }
    )
    s, b = wire("GET", f"/scoped-records/{record_id}?namespace={ns}", write_tok)
    legs.append({"verb": "read", "status": s, "revision": b.get("revision")})
    s, b = wire(
        "PATCH",
        f"/scoped-records/{record_id}?namespace={ns}",
        write_tok,
        {
            "expected_revision": 1,
            "content": f"{alias} pilot round-trip control record (revised).",
        },
    )
    legs.append(
        {
            "verb": "update",
            "status": s,
            "revision": b.get("revision"),
            "receipt": b.get("receipt_id"),
        }
    )
    s, b = wire(
        "DELETE",
        f"/scoped-records/{record_id}?namespace={ns}",
        write_tok,
        {"expected_revision": 2},
    )
    legs.append(
        {
            "verb": "forget",
            "status": s,
            "revision": b.get("revision"),
            "tombstone": b.get("tombstone"),
            "receipt": b.get("receipt_id"),
        }
    )
    s, b = wire("GET", f"/scoped-records/{record_id}?namespace={ns}", write_tok)
    legs.append(
        {
            "verb": "read-after-forget",
            "status": s,
            "code": b.get("code"),
            "tombstone": b.get("tombstone"),
        }
    )
    crud_ok = (
        [leg["status"] for leg in legs] == [201, 200, 200, 200, 410]
        and legs[1].get("revision") == 1
        and legs[2].get("revision") == 2
        and legs[3].get("tombstone") is True
        and legs[4].get("code") == "RECORD_DELETED"
    )
    out["crud"] = {"record_id": record_id, "legs": legs, "ok": crud_ok}
    written_text = f"{alias} pilot round-trip control record."

    cross_id = record_id + "-x"
    s, b = wire(
        "POST",
        "/scoped-records",
        write_tok,
        {
            "id": cross_id,
            "project_ns": other_ns,
            "project": other_ns,
            "kind": "lesson",
            "source": "MFP-047",
            "content": "cross-project control",
        },
    )
    cross = {
        "target_ns": other_ns,
        "record_id": cross_id,
        "status": s,
        "code": b.get("code"),
        "reason": b.get("reason"),
        "refused": s == 403,
    }
    s2, _b2 = wire(
        "GET", f"/scoped-records/{cross_id}?namespace={other_ns}", other_write_tok
    )
    cross["residue_read_status"] = s2
    cross["residue"] = s2 != 404
    out["cross_project"] = cross

    # AC5 second leg — the LOCAL fail-closed path, counted: a write naming an
    # undeclared project must be refused before any client call is made.
    zero = zero_wire_refusal(provider, other_ns)
    out["zero_wire_refusal"] = zero

    out["hygiene_findings"] = hygiene(text + "\n" + written_text)
    foreign_marks = [other_ns] + [n for _a, n, _w in LANES if n != ns and n != other_ns]
    # AC7 — inspect EVERY byte the session actually sees: the assembled prefetch
    # blob (which is the mount content, concatenated) plus any per-mount content
    # this surface exposes. An empty inspection does not count as isolated.
    mount_text = text + "\n" + "\n".join(str(m.get("content") or "") for m in mounts)
    leaked = [m for m in foreign_marks if m in mount_text]
    out["isolation"] = {
        "foreign_namespace_marks_in_mount": leaked,
        "bytes_inspected": len(mount_text),
    }

    # AC3 — at least one recalled record is kind=completed or kind=prd and traces
    # to THIS project's own work (a board id present in its own board file, or a
    # document path present in its own tree).
    trace = recalled_kind_rows(ns, workdir, read_tok)
    mounted_count = out["stats"].get("mounted")
    trace["mounted"] = mounted_count
    out["recalled_rows"] = trace

    # AC5c — clean up after ourselves. Every control record the legs above
    # wrote is deleted by the ROW ids it left behind and proven absent; the
    # lane is then re-scanned for ANY pilot-prefixed residue, so a run can no
    # longer accumulate the lines the MFP-048 audit grepped (54 in chd alone).
    created_ids = cleanup_target_ids(record_id, out.get("budget"))
    try:
        out["cleanup"] = cleanup_created_rows(
            MemoryRowClient(read_tok), ns, created_ids
        )
    except (OSError, ValueError, RuntimeError, WireUnavailable) as exc:
        out["cleanup"] = {
            "namespace": ns,
            "records": created_ids,
            "rows_seen": 0,
            "attempted": 0,
            "deleted": 0,
            "absent_after": 0,
            "failed": [{"kind": "cleanup", "error": str(exc)[:160]}],
            "residual_ids": [],
            "ok": False,
            "error": str(exc)[:200],
        }

    checks = {
        "ac2_tag": out["stats"].get("scoped") is True
        and out["recall"]["namespaced_mount_uri"],
        "ac3_traceable_row": bool(trace.get("traceable"))
        and isinstance(mounted_count, int)
        and mounted_count > 0,
        "ac4_mount": isinstance(mounted_count, int)
        and mounted_count >= 1
        and any(m["content_chars"] > 0 for m in mounts),
        "ac5_crud": crud_ok,
        "ac5b_refusal": cross["refused"]
        and cross["residue"] is False
        and bool(out["zero_wire_refusal"].get("ok")),
        "ac6_budget": bool(
            isinstance(out["budget"].get("cap_bytes"), int)
            and out["budget"]["refusal"].get("attempted")
            and out["budget"]["refusal"].get("server", {}).get("refused")
            and out["budget"]["refusal"].get("plugin", {}).get("refused")
        ),
        "ac7_isolation": not leaked and len(mount_text) > 0,
        "ac7b_hygiene": not out["hygiene_findings"],
        "ac5c_cleanup": bool(out["cleanup"].get("ok")),
    }
    out["checks"] = checks
    out["pass"] = all(checks.values())
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--token-dir", type=Path, default=Path("/home/kara/.hermes/cache/scratch")
    )
    parser.add_argument(
        "--manifest-dir", type=Path, default=Path("/home/kara/.hermes/cache/scratch")
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "docs/evidence/MFP-047/pilot-report.json",
    )
    args = parser.parse_args(argv[1:])

    results = []
    for idx, (alias, ns, workdir) in enumerate(LANES):
        _oa, other_ns, _ow = LANES[(idx + 1) % len(LANES)]
        keyword = ""
        try:
            manifest = json.loads(
                (args.manifest_dir / f"mfp047-man-{ns}.json").read_text(
                    encoding="utf-8"
                )
            )
            planned = (manifest.get("projects") or [{}])[0].get("planned_writes") or []
            if planned:
                keyword = str(
                    planned[0].get("board_id") or planned[0].get("key", "")
                ).split(":")[-1]
        except (OSError, ValueError, IndexError):
            keyword = ""
        try:
            read_tok = read_token(args.token_dir / f"mfp047-read-tok-{ns}.json")
            write_tok = read_token(args.token_dir / f"mfp047-tok-{ns}.json")
            other_write = read_token(args.token_dir / f"mfp047-tok-{other_ns}.json")
        except (OSError, ValueError) as exc:
            results.append(
                {"alias": alias, "namespace": ns, "pass": False, "error": str(exc)}
            )
            continue
        record = probe_lane(
            alias, ns, workdir, read_tok, write_tok, other_ns, other_write, keyword
        )
        results.append(record)
        print(
            json.dumps(
                {"alias": alias, "pass": record["pass"], "checks": record["checks"]}
            ),
            flush=True,
        )

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "lanes": results,
        "pass": bool(results) and all(r.get("pass") for r in results),
        "ac6_budget_observed": {
            r["alias"]: (r.get("budget") or {}) for r in results if "budget" in r
        },
        # What a repeat of the audit's grep would find per lane after this run:
        # empty for every lane means the battery left no control rows behind.
        "cleanup_residue": {r["alias"]: cleanup_residue(r) for r in results},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"WROTE {args.out}")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
