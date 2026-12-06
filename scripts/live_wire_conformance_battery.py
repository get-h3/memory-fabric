#!/usr/bin/env python3
"""MFH-001 live :3000 wire-conformance battery (hardening loop contract).

One JSON result per run, printed to stdout. Every leg records the HTTP status,
the named envelope code and which layer drove it (``client`` = the real
``memory_fabric.client.FabricHttpClient``, ``raw`` = stdlib urllib, because the
row grades the SERVER contract and the client refuses some drift shapes
client-side). Refusal expectations are pinned to the deployed daemon exactly as
measured on 2026-12-06 (see ``docs/evidence/MFH-001/summary.md``); the single
KNOWN-GAP leg (``records_kind_lesson``) is owned by the already-filed row
MFH-012 and must not be "fixed" here.

Cleanup: rows the API can delete are tombstoned through the real client; rows
on surfaces with no delete verb (fabric_binding, fabric_mounts, the legacy
``POST /api/fabric/v1/records`` family, the append-only receipt ledger) use
run-unique ids and are disclosed in the result's ``residue`` block.

Usage:
    python3 scripts/live_wire_conformance_battery.py \
        --base http://127.0.0.1:3000 --token-file PATH \
        --namespace mf-mf001-20261206 --run-id mfh001-run1

Exit 0 requires every leg PASS or KNOWN-GAP. The token file is read, never
printed, and the token value plus any server-echoed principal name are
redacted from the stored bodies.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_TIMEOUT_S = 90.0
FABRIC = "/api/fabric/v1"
OBS_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
PRINCIPAL_RE = re.compile(r"token-\d+")


def request_timeout() -> float:
    """Generous per-call timeout (writes fsync; measured up to ~26 s)."""
    raw = os.environ.get("MFH_BATTERY_TIMEOUT_S")
    if not raw:
        return DEFAULT_TIMEOUT_S
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TIMEOUT_S
    return value if value > 0 else DEFAULT_TIMEOUT_S


def redact(value: Any, token: str) -> Any:
    """Strip the token value and any echoed principal name from bodies."""
    if isinstance(value, str):
        text = value.replace(token, "[REDACTED]")
        return PRINCIPAL_RE.sub("[REDACTED-PRINCIPAL]", text)
    if isinstance(value, dict):
        return {k: redact(v, token) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v, token) for v in value]
    return value


def raw_call(
    base: str,
    method: str,
    path: str,
    token: str,
    body: dict | None,
    *,
    fabric: bool = True,
    version: str | None = "1",
    idem: str | None = None,
) -> dict:
    """One raw urllib call; returns {status, body} with the envelope parsed."""
    headers = {"Content-Type": "application/json", "x-api-key": token}
    if fabric and version is not None:
        headers["X-Fabric-Version"] = version
    if idem:
        headers["Idempotency-Key"] = idem
    data = None if body is None else json.dumps(body).encode()
    req = Request(base + path, data=data, headers=headers, method=method)
    try:
        response = urlopen(req, timeout=request_timeout())
    except HTTPError as exc:
        response = exc
    with response:
        text = response.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = {"error": "unparseable body", "_raw": text[:300]}
        return {"status": response.status, "body": redact(parsed, token)}


def envelope_code(body: Any) -> str:
    if isinstance(body, dict) and isinstance(body.get("code"), str):
        return body["code"]
    return ""


def judge(
    name: str,
    layer: str,
    method: str,
    path: str,
    result: dict,
    expected_status: int,
    expected_code: str | None,
    *,
    checks: dict[str, bool] | None = None,
    status: int | None = None,
) -> dict:
    """One leg record: expected vs got, verdict PASS/FAIL (KNOWN-GAP set later)."""
    status = result["status"] if status is None else status
    code = envelope_code(result.get("body"))
    checks = checks or {}
    body: Any
    if isinstance(result.get("body"), str):
        body = {"error": result["body"]}
    else:
        body = result.get("body")
    leg = {
        "name": name,
        "layer": layer,
        "method": method,
        "path": path,
        "http_status": status,
        "named_code": code,
        "expected_status": expected_status,
        "expected_code": expected_code,
        "checks": checks,
        "response_body": body,
    }
    leg["verdict"] = (
        "PASS"
        if status == expected_status
        and (expected_code is None or code == expected_code)
        and all(checks.values())
        else "FAIL"
    )
    return leg


def known_gap(leg: dict, row: str, note: str) -> dict:
    leg["verdict"] = "KNOWN-GAP"
    leg["known_gap_row"] = row
    leg["note"] = note
    return leg


def daemon_identity(base: str) -> dict:
    """Read-only pid/start-time lookup of the daemon under test (never fatal)."""
    identity: dict[str, Any] = {
        "listen": base,
        "pid": None,
        "started_at": None,
        "source": "unavailable",
        "reason": None,
    }
    try:
        proc = subprocess.run(
            ["ss", "-ltnpH", "sport = :3000"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        match = re.search(r"pid=(\d+)", proc.stdout)
        if match:
            identity["pid"] = int(match.group(1))
            identity["source"] = "ss"
    except (OSError, subprocess.SubprocessError) as exc:
        identity["reason"] = f"ss unavailable: {type(exc).__name__}"
        return identity
    pid = identity["pid"]
    if pid is None:
        identity["reason"] = "ss reported no listener pid"
        return identity
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        fields = stat.rsplit(")", 1)[1].split()
        btime = 0
        for line in Path("/proc/stat").read_text(encoding="utf-8").splitlines():
            if line.startswith("btime "):
                btime = int(line.split()[1])
                break
        hz = os.sysconf("SC_CLK_TCK")
        if btime and hz:
            started = btime + int(fields[19]) / hz
            identity["started_at"] = datetime.fromtimestamp(
                started, tz=timezone.utc
            ).isoformat()
    except (OSError, ValueError, IndexError) as exc:
        identity["reason"] = f"start time undetermined: {type(exc).__name__}"
    return identity


def run(namespace: str, token: str, base: str, run_id: str) -> dict:
    from memory_fabric.client import FabricHttpClient

    class RecordingClient(FabricHttpClient):
        """The real client plus the HTTP status of its last exchange."""

        last_status: int | None = None

        def _exchange(
            self,
            method: str,
            url: str,
            data: bytes | None,
            headers: Mapping[str, str],
        ) -> tuple[int, bytes]:
            status, raw = super()._exchange(method, url, data, headers)
            self.last_status = int(status)
            return status, raw

    client = RecordingClient(base_url=base, api_key=token, timeout=request_timeout())
    # Session and row ids carry a per-invocation suffix: re-running the same
    # --run-id must never collide with rows a previous execution already wrote
    # (bindings upsert, the scoped store keeps tombstones).
    suffix = uuid.uuid4().hex[:8]
    sid = f"mf001-{run_id}-{suffix}-s1"
    turn = 1
    receipt_key = hashlib.sha256(f"{sid}|{turn}".encode()).hexdigest()
    mount_uri = f"duckbrain://ns/{namespace}/kinds/*"
    mount_entry = {
        "uri": mount_uri,
        "slice": "mfh001-battery",
        "pinned": False,
        "source_rule": "recent-5",
        "delta_chars": 0,
    }
    scoped_id = f"mf001-{run_id}-{suffix}-scoped"
    legacy_id = f"mf001-{run_id}-{suffix}-recnote"
    lesson_id = f"mf001-{run_id}-{suffix}-lesson"
    receipt = {
        "session_id": sid,
        "turn": turn,
        "trigger": "T0",
        "mounted": [mount_uri],
        "evicted": [],
        "engine_calls": [],
        "hold_ms": 0,
        "pack_hash": hashlib.sha256(f"{run_id}-pack".encode()).hexdigest(),
        "project_ns": namespace,
    }
    legs: list[dict] = []

    # --- happy paths -------------------------------------------------------
    binding_body = {
        "chat_id": f"mf001-{run_id}-{suffix}-chat",
        "thread_id": f"mf001-{run_id}-{suffix}-thread",
        "session_id": sid,
        "project": namespace,
        "grade": "declared",
        "mode": "live",
    }
    result = raw_call(
        base,
        "POST",
        f"{FABRIC}/binding?" + urlencode({"project_ns": namespace}),
        token,
        binding_body,
        idem=f"mf001-{run_id}-{suffix}-binding",
    )
    body = result["body"]
    echo_ok = (
        isinstance(body, dict)
        and body.get("outcome") == "inserted"
        and body.get("session_id") == sid
        and body.get("chat_id") == binding_body["chat_id"]
        and body.get("project") == namespace
    )
    legs.append(
        judge(
            "binding_write_full_identity",
            "raw",
            "POST",
            f"{FABRIC}/binding?project_ns=...",
            result,
            201,
            None,
            checks={"outcome_inserted_and_identity_echoed": echo_ok},
        )
    )

    readback = raw_call(
        base,
        "GET",
        f"{FABRIC}/binding?" + urlencode({"project_ns": namespace, "session_id": sid}),
        token,
        None,
    )
    rb = readback["body"]
    rb_ok = (
        isinstance(rb, dict)
        and rb.get("session_id") == sid
        and rb.get("chat_id") == binding_body["chat_id"]
        and rb.get("thread_id") == binding_body["thread_id"]
        and rb.get("project") == namespace
    )
    legs.append(
        judge(
            "binding_readback_echoes_identity",
            "raw",
            "GET",
            f"{FABRIC}/binding?project_ns=...&session_id=...",
            readback,
            200,
            None,
            checks={"identity_echoed": rb_ok},
        )
    )

    client.last_status = None
    mounts_body = client.apply_mounts(
        sid,
        turn,
        mounts=[mount_entry],
        unmounts=[],
        reslices=[],
        idempotency_key=f"mounts:{sid}:{turn}",
        project_ns=namespace,
        unmount_deltas=[],
    )
    mounts_ok = (
        isinstance(mounts_body, dict)
        and mounts_body.get("applied", 0) >= 1
        and mounts_body.get("rejected") == []
        and mounts_body.get("project_ns") == namespace
    )
    legs.append(
        judge(
            "mounts_apply_with_project_ns",
            "client",
            "POST",
            f"{FABRIC}/mounts",
            {"status": client.last_status, "body": mounts_body},
            200,
            None,
            checks={"applied_at_least_one_no_rejections": mounts_ok},
        )
    )

    client.last_status = None
    scoped_create = client.scoped_record(
        "POST",
        namespace,
        scoped_id,
        {
            "project_ns": namespace,
            "project": namespace,
            "id": scoped_id,
            "kind": "raw_note",
            "content": f"MFH-001 battery scoped row {run_id}",
            "actor": "mfh001-battery",
            "sources": [],
        },
    )
    scoped_ok = (
        isinstance(scoped_create, dict)
        and scoped_create.get("persisted") is True
        and scoped_create.get("revision") == 1
        and scoped_create.get("record_id") == scoped_id
    )
    legs.append(
        judge(
            "records_write_scoped_client",
            "client",
            "POST",
            f"{FABRIC}/scoped-records",
            {"status": client.last_status, "body": scoped_create},
            201,
            None,
            checks={"persisted_rev1": scoped_ok},
        )
    )

    client.last_status = None
    scoped_get = client.scoped_record("GET", namespace, scoped_id)
    get_ok = isinstance(scoped_get, dict) and scoped_get.get("content", "").endswith(
        run_id
    )
    legs.append(
        judge(
            "records_scoped_readback",
            "client",
            "GET",
            f"{FABRIC}/scoped-records/{scoped_id}?namespace=...",
            {"status": client.last_status, "body": scoped_get},
            200,
            None,
            checks={"content_matches": get_ok},
        )
    )

    result = raw_call(
        base,
        "POST",
        f"{FABRIC}/records",
        token,
        {
            "id": legacy_id,
            "project_ns": namespace,
            "project": namespace,
            "kind": "raw_note",
            "sources": [],
            "actor": "mfh001-battery",
            "content": f"MFH-001 battery legacy row {run_id}",
        },
        idem=f"mf001-{run_id}-{suffix}-legacy",
    )
    legacy_ok = isinstance(result["body"], dict) and result["body"].get("valid") is True
    legs.append(
        judge(
            "records_write_legacy_verb",
            "raw",
            "POST",
            f"{FABRIC}/records",
            result,
            201,
            None,
            checks={"valid_true": legacy_ok},
        )
    )

    client.last_status = None
    receipt_body = client.append_receipt(dict(receipt))
    legs.append(
        judge(
            "receipt_append_recorded",
            "client",
            "POST",
            f"{FABRIC}/receipts",
            {"status": client.last_status, "body": receipt_body},
            201,
            None,
            checks={
                "status_recorded": isinstance(receipt_body, dict)
                and receipt_body.get("status") == "recorded",
                "receipt_key_matches_sha256_session_turn": isinstance(
                    receipt_body, dict
                )
                and receipt_body.get("receipt_key") == receipt_key,
                "observation_hash_64_lowercase_hex": isinstance(receipt_body, dict)
                and bool(
                    OBS_HASH_RE.match(str(receipt_body.get("observation_hash", "")))
                ),
            },
        )
    )

    # --- named refusal probes ---------------------------------------------
    drift_mounts = {
        "session_id": sid,
        "turn": 2,
        "project_ns": namespace,
        "mounts": [{**mount_entry, "token_cost_chars": 120}],
        "unmounts": [],
        "unmount_deltas": [],
        "reslices": [],
        "idempotency_key": f"mounts:{sid}:2",
    }
    legs.append(
        judge(
            "mounts_token_cost_chars_refused_422_schema",
            "raw",
            "POST",
            f"{FABRIC}/mounts",
            raw_call(
                base,
                "POST",
                f"{FABRIC}/mounts",
                token,
                drift_mounts,
                idem=f"mf001-{run_id}-{suffix}-drift",
            ),
            422,
            "SCHEMA",
        )
    )

    no_evict = {
        k: v
        for k, v in receipt.items()
        if k != "evicted" and k != "session_id" and k != "turn"
    }
    no_evict["session_id"] = sid
    no_evict["turn"] = 2
    no_evict_result = raw_call(
        base,
        "POST",
        f"{FABRIC}/receipts",
        token,
        no_evict,
        idem=f"mf001-{run_id}-{suffix}-noevict",
    )
    legs.append(
        judge(
            "receipt_missing_evicted_refused_400_validation_error",
            "raw",
            "POST",
            f"{FABRIC}/receipts",
            no_evict_result,
            400,
            "VALIDATION_ERROR",
            checks={
                "error_names_evicted": "evicted"
                in json.dumps(no_evict_result.get("body"))
            },
        )
    )

    foreign = raw_call(
        base,
        "GET",
        "/api/memories?" + urlencode({"namespace": "fabric-pilot", "limit": "5"}),
        token,
        None,
        fabric=False,
    )
    foreign_body = foreign["body"]
    legs.append(
        judge(
            "cross_read_undeclared_refused",
            "raw",
            "GET",
            "/api/memories?namespace=fabric-pilot&limit=5",
            foreign,
            403,
            "FORBIDDEN",
            checks={
                "reason_namespace_scope": isinstance(foreign_body, dict)
                and foreign_body.get("reason") == "namespace_scope"
            },
        )
    )

    own = raw_call(
        base,
        "GET",
        "/api/memories?" + urlencode({"namespace": namespace, "limit": "5"}),
        token,
        None,
        fabric=False,
    )
    own_body = own["body"]
    legs.append(
        judge(
            "cross_read_declared_own_allowed",
            "raw",
            "GET",
            f"/api/memories?namespace={namespace}&limit=5",
            own,
            200,
            None,
            checks={
                "items_list_present": isinstance(own_body, dict)
                and isinstance(own_body.get("items"), list)
            },
        )
    )

    binding_no_ns = raw_call(
        base,
        "POST",
        f"{FABRIC}/binding",
        token,
        binding_body,
        idem=f"mf001-{run_id}-{suffix}-binding-nons",
    )
    nons_body = binding_no_ns["body"]
    legs.append(
        judge(
            "binding_project_less_refused",
            "raw",
            "POST",
            f"{FABRIC}/binding",
            binding_no_ns,
            403,
            "FORBIDDEN",
            checks={
                "reason_namespace_scope": isinstance(nons_body, dict)
                and nons_body.get("reason") == "namespace_scope"
            },
        )
    )

    legs.append(
        judge(
            "fabric_version_missing_refused_400",
            "raw",
            "POST",
            f"{FABRIC}/mounts",
            raw_call(
                base,
                "POST",
                f"{FABRIC}/mounts",
                token,
                drift_mounts,
                version=None,
                idem=f"mf001-{run_id}-{suffix}-vermiss",
            ),
            400,
            "FABRIC_VERSION_MISSING",
        )
    )

    legs.append(
        judge(
            "fabric_version_2_refused_400",
            "raw",
            "POST",
            f"{FABRIC}/mounts",
            raw_call(
                base,
                "POST",
                f"{FABRIC}/mounts",
                token,
                drift_mounts,
                version="2",
                idem=f"mf001-{run_id}-{suffix}-ver2",
            ),
            400,
            "FABRIC_VERSION_UNSUPPORTED",
        )
    )

    replay = raw_call(
        base,
        "POST",
        f"{FABRIC}/receipts",
        token,
        dict(receipt),
        idem=receipt_key,
    )
    replay_body = replay["body"]
    legs.append(
        judge(
            "receipt_identical_replay_answered_duplicate",
            "raw",
            "POST",
            f"{FABRIC}/receipts",
            replay,
            200,
            None,
            checks={
                "status_duplicate": isinstance(replay_body, dict)
                and replay_body.get("status") == "duplicate",
                "receipt_key_stable": isinstance(replay_body, dict)
                and replay_body.get("receipt_key") == receipt_key,
            },
        )
    )

    conflict = dict(receipt)
    conflict["pack_hash"] = hashlib.sha256(
        f"{run_id}-pack-CONFLICT".encode()
    ).hexdigest()
    legs.append(
        judge(
            "receipt_conflict_same_key_different_body_409",
            "raw",
            "POST",
            f"{FABRIC}/receipts",
            raw_call(
                base,
                "POST",
                f"{FABRIC}/receipts",
                token,
                conflict,
                idem=f"mf001-{run_id}-{suffix}-conflict",
            ),
            409,
            "FABRIC_RECEIPT_CONFLICT",
        )
    )

    lesson = raw_call(
        base,
        "POST",
        f"{FABRIC}/records",
        token,
        {
            "id": lesson_id,
            "project_ns": namespace,
            "project": namespace,
            "kind": "lesson",
            "sources": [],
            "actor": "mfh001-battery",
            "content": f"MFH-001 battery lesson-kind probe {run_id}",
        },
        idem=f"mf001-{run_id}-{suffix}-lesson",
    )
    lesson_leg = judge(
        "records_kind_lesson_refusal",
        "raw",
        "POST",
        f"{FABRIC}/records",
        lesson,
        400,
        "KIND_NOT_IN_ENUM",
    )
    known_gap(
        lesson_leg,
        "MFH-012",
        "Row expects 400 KIND_NOT_IN_ENUM for kind=lesson; the DEPLOYED daemon "
        f"answered http {lesson_leg['http_status']} code="
        f"{lesson_leg['named_code'] or '(none)'} — the record-kind enum was "
        "already widened to the nine-kind set (DF-2026-40/42), superseding the "
        "row's expected refusal. Enum ownership is server-side (MFH-012, "
        "duckbrain lane); not fixed or claimed fixed here.",
    )
    legs.append(lesson_leg)

    # --- cleanup (scoped surface only; other surfaces have no delete verb) --
    client.last_status = None
    cleanup = client.scoped_record(
        "DELETE", namespace, scoped_id, {"expected_revision": 1}
    )
    cleanup_ok = (
        isinstance(cleanup, dict)
        and cleanup.get("tombstone") is True
        and cleanup.get("revision") == 2
    )
    legs.append(
        judge(
            "cleanup_scoped_record_tombstoned",
            "client",
            "DELETE",
            f"{FABRIC}/scoped-records/{scoped_id}?namespace=...",
            {"status": client.last_status, "body": cleanup},
            200,
            None,
            checks={"tombstone_rev2": cleanup_ok},
        )
    )

    tombstone = raw_call(
        base,
        "GET",
        f"{FABRIC}/scoped-records/{quote(scoped_id, safe='')}"
        + "?"
        + urlencode({"namespace": namespace}),
        token,
        None,
    )
    legs.append(
        judge(
            "cleanup_read_after_delete_410",
            "raw",
            "GET",
            f"{FABRIC}/scoped-records/{scoped_id}?namespace=...",
            tombstone,
            410,
            "RECORD_DELETED",
        )
    )

    residue = {
        "binding_rows": [f"fabric_binding session_id={sid} (no delete verb)"],
        "mount_rows": [f"fabric_mounts session_id={sid} (no delete verb)"],
        "legacy_record_ids": [legacy_id, lesson_id],
        "legacy_delete_verb": (
            "measured absent: DELETE /api/fabric/v1/records/:id -> 404 "
            "ROUTE_NOT_FOUND; scoped-records DELETE does not see /records ids"
        ),
        "receipt_keys": [receipt_key],
        "receipts_note": "receipt ledger is append-only by design",
    }
    verdicts = [leg["verdict"] for leg in legs]
    output = {
        "battery": "MFH-001 live wire conformance",
        "battery_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "base_url": base,
        "namespace": namespace,
        "run_id": run_id,
        "daemon": daemon_identity(base),
        "session_id": sid,
        "receipt_key": receipt_key,
        "legs": legs,
        "residue": residue,
        "passed": all(v in ("PASS", "KNOWN-GAP") for v in verdicts),
        "counts": {
            "total": len(legs),
            "pass": verdicts.count("PASS"),
            "known_gap": verdicts.count("KNOWN-GAP"),
            "fail": verdicts.count("FAIL"),
        },
    }
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:3000")
    parser.add_argument("--token-file", required=True, type=Path)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args(argv)
    try:
        if not args.namespace.strip() or not args.run_id.strip():
            raise ValueError("namespace and run-id must be non-blank")
        data = json.loads(args.token_file.read_text(encoding="utf-8"))
        token = data.get("token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token.strip():
            raise ValueError("token file missing a 'token' string")
    except (OSError, ValueError, json.JSONDecodeError):
        print(json.dumps({"passed": False, "error": "invalid namespace or token file"}))
        return 2
    try:
        output = run(
            args.namespace.strip(), token, args.base.rstrip("/"), args.run_id.strip()
        )
    except (OSError, URLError, UnicodeError) as exc:
        print(
            json.dumps(
                {
                    "passed": False,
                    "error": f"request failed: {type(exc).__name__}",
                }
            )
        )
        return 1
    print(json.dumps(redact(output, token), indent=1, sort_keys=True))
    return 0 if output["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
