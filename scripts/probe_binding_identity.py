#!/usr/bin/env python3
"""Run the live binding admission battery using a scoped token JSON file.

This writes two fresh binding rows in the specified namespace. It never mints
credentials. Example: python scripts/probe_binding_identity.py NS --token-file PATH
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


def request(
    base: str,
    method: str,
    path: str,
    token: str,
    body: dict | None,
    *,
    fabric: bool = False,
) -> dict:
    headers = {"Content-Type": "application/json", "x-api-key": token}
    if fabric:
        headers["X-Fabric-Version"] = "1"
    req = Request(
        base + path,
        data=None if body is None else json.dumps(body).encode(),
        headers=headers,
        method=method,
    )
    try:
        response = urlopen(req, timeout=15)
    except HTTPError as exc:
        response = exc
    with response:
        text = response.read().decode("utf-8")
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        return {"status": response.status, "body": parsed, "raw_body": text}


def accepted(result: dict, *, refusal: str | None = None) -> bool:
    status = result["status"]
    if refusal is None:
        return 200 <= status < 300
    body = result["body"]
    code = body.get("code") if isinstance(body, dict) else None
    return (
        400 <= status < 500
        and isinstance(code, str)
        and bool(code.strip())
        and (refusal == "any" or code == refusal)
    )


def run(namespace: str, token: str, base: str) -> tuple[dict, bool]:
    ns = quote(namespace, safe="")
    run_id = "mfh006-" + uuid.uuid4().hex
    prep_id, negative_id, positive_id = (
        run_id + suffix for suffix in ("-prep", "-negative", "-positive")
    )
    fabric_path = f"/api/fabric/v1/binding?project_ns={ns}"
    table_path = f"/api/ns/{ns}/tables/fabric_binding/"
    prep = {
        "session_id": prep_id,
        "project": namespace,
        "grade": "unknown",
        "mode": "live",
    }
    negative_fabric = {"session_id": negative_id, "mode": "live"}
    negative_table = {"chat_id": "mfh006-lane", "session_id": "mfh006-untagged"}
    positive = {
        "chat_id": "mfh006-lane",
        "session_id": positive_id,
        "project": namespace,
        "grade": "unknown",
    }
    specs = [
        ("prepare", "POST", fabric_path, prep, True),
        ("fabric_refusal", "POST", fabric_path, negative_fabric, True),
        (
            "table_refusal",
            "PUT",
            table_path + quote(negative_id, safe=""),
            negative_table,
            False,
        ),
        (
            "table_positive",
            "PUT",
            table_path + quote(positive_id, safe=""),
            positive,
            False,
        ),
    ]
    output: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "namespace": namespace,
        "base_url": base,
        "arms": {},
    }
    for name, method, path, body, fabric in specs:
        result = request(base, method, path, token, body, fabric=fabric)
        output["arms"][name] = {
            "method": method,
            "path": path,
            "request_body": body,
            **result,
        }
    arms = output["arms"]
    readback_path = fabric_path + "&session_id=" + quote(positive_id, safe="")
    output["readback"] = request(base, "GET", readback_path, token, None, fabric=True)
    output["readback"]["path"] = readback_path
    ok = (
        accepted(arms["prepare"])
        and accepted(arms["fabric_refusal"], refusal="BINDING_IDENTITY_REQUIRED")
        and accepted(arms["table_refusal"], refusal="any")
        and accepted(arms["table_positive"])
    )
    output["passed"] = ok
    return output, ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("namespace")
    parser.add_argument("--token-file", required=True, type=Path)
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    args = parser.parse_args()
    try:
        if not args.namespace.strip():
            raise ValueError("empty namespace")
        data = json.loads(args.token_file.read_text(encoding="utf-8"))
        token = data.get("token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token.strip():
            raise ValueError("missing token")
    except (OSError, ValueError):
        print(json.dumps({"error": "invalid namespace or token file"}))
        return 2
    try:
        output, ok = run(args.namespace, token, args.base_url.rstrip("/"))
    except (OSError, URLError, UnicodeError):
        print(json.dumps({"error": "request failed"}))
        return 1
    print(json.dumps(output, ensure_ascii=True))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
