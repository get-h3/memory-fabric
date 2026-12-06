#!/usr/bin/env python3
"""Probe the live binding write and table-grant boundary with scoped tokens.

This writes unique binding rows in the requested namespace. Supply a writer
JSON token file via --token-file or DUCKBRAIN_FABRIC_TOKEN_FILE and a separate
read-only table-grant token with --read-token-file. --bypass-token-file adds
an optional diagnostic for the known missing-table-map authorization gap.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NoReturn
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def read_token(path: str) -> str:
    data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    token = data.get("token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token.strip():
        raise ValueError("invalid token file")
    return token


def request(url: str, token: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = Request(
        url,
        data=data,
        headers={
            "x-api-key": token,
            "X-Fabric-Version": "1",
            "Content-Type": "application/json",
        },
        method="POST" if body is not None else "GET",
    )
    try:
        response = urlopen(req, timeout=15)
    except HTTPError as exc:
        response = exc
    except (URLError, OSError):
        return {"status": None, "body": {"error": "transport failure"}}
    with response:
        raw = response.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = {"error": "invalid JSON response"}
        # Never emit a credential even if a server echoes it.
        sanitized = json.dumps(parsed).replace(token, "[REDACTED]")
        return {"status": response.status, "body": json.loads(sanitized)}


def run(
    namespace: str, writer: str, reader: str, bypass: str | None, base_url: str
) -> dict:
    session_id = "mfh005-" + uuid.uuid4().hex
    row = {
        "session_id": session_id,
        "project": namespace,
        "grade": "verified",
        "mode": "live",
        "chat_id": session_id + "-chat",
        "thread_id": session_id + "-thread",
        "source": "scheduler-lane-wake",
    }
    endpoint = base_url.rstrip("/") + "/api/fabric/v1/binding?"
    post_url = endpoint + urlencode({"project_ns": namespace})
    get_url = endpoint + urlencode({"project_ns": namespace, "session_id": session_id})
    positive_post = request(post_url, writer, row)
    positive_get = request(get_url, writer)
    read_body = positive_get["body"]
    positive_ok = (
        isinstance(positive_post["status"], int)
        and 200 <= positive_post["status"] < 300
        and positive_get["status"] == 200
        and isinstance(read_body, dict)
        and all(
            read_body.get(key) == row[key]
            for key in ("session_id", "project", "source")
        )
    )
    negative_post = request(post_url, reader, row)
    negative_body = negative_post["body"]
    negative_ok = (
        negative_post["status"] == 403
        and isinstance(negative_body, dict)
        and negative_body.get("code") == "FORBIDDEN"
        and negative_body.get("reason") == "table_grant"
        and "fabric_binding" in str(negative_body.get("error", ""))
    )
    result: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "namespace": namespace,
        "session_id": session_id,
        "positive": {"pass": positive_ok, "post": positive_post, "get": positive_get},
        "negative": {"pass": negative_ok, "post": negative_post},
    }
    if bypass is not None:
        bypass_row = {
            **row,
            "session_id": session_id + "-no-map",
            "chat_id": session_id + "-no-map-chat",
            "thread_id": session_id + "-no-map-thread",
        }
        bypass_post = request(post_url, bypass, bypass_row)
        observed = (
            isinstance(bypass_post["status"], int)
            and 200 <= bypass_post["status"] < 300
        )
        result["bypass_finding"] = {"observed": observed, "post": bypass_post}
        positive_ok = positive_ok and observed
    result["pass"] = positive_ok and negative_ok
    return result


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise ValueError("invalid arguments")


def main(argv: list[str] | None = None) -> int:
    parser = JsonArgumentParser(description=__doc__)
    parser.add_argument("namespace")
    parser.add_argument(
        "--token-file", default=os.environ.get("DUCKBRAIN_FABRIC_TOKEN_FILE")
    )
    parser.add_argument("--read-token-file", required=True)
    parser.add_argument("--bypass-token-file")
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    try:
        args = parser.parse_args(argv)
        if not args.namespace.strip() or not args.token_file:
            raise ValueError("namespace and writer token file required")
        writer = read_token(args.token_file)
        reader = read_token(args.read_token_file)
        bypass = read_token(args.bypass_token_file) if args.bypass_token_file else None
        result = run(args.namespace, writer, reader, bypass, args.base_url)
    except (OSError, ValueError, json.JSONDecodeError):
        result = {"pass": False, "error": "invalid arguments or token file"}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
