#!/usr/bin/env python3
"""Replay the live record-kind enum proof (MFH-012) against a DuckBrain daemon.

POSTs ``/api/fabric/v1/scoped-records`` with the lifecycle kinds (lesson,
completed, prd), reads each record back, and proves the gate still refuses a
non-member kind (``completion`` -> 400 KIND_NOT_IN_ENUM). Both gate arms are
exercised so a widened OR narrowed server enum fails loudly.

Usage:
    DUCKBRAIN_FABRIC_API_KEY=*** python3 scripts/probe_record_kind_enum.py \
        --namespace <ns-with-records-grant> [--base-url http://127.0.0.1:3000]

The token is read from the environment and never printed. Loopback calls
bypass proxy env (MFP-024 class). Exit codes: 0 = GREEN (every arm as
expected), 1 = RED (an arm deviated), 2 = setup refusal (missing token or
namespace).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

LIFECYCLE_KINDS = ("lesson", "completed", "prd")
NEGATIVE_KIND = "completion"


def _build_opener():
    # Loopback daemons must never ride HTTP(S)_PROXY (MFP-024 class).
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _call(opener, base_url, token, method, path, body=None):
    req = urllib.request.Request(base_url.rstrip("/") + path, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("x-api-key", token)
    req.add_header("X-Fabric-Version", "1")
    data = None
    if body is not None:
        data = json.dumps(body, sort_keys=True).encode("utf-8")
        digest = hashlib.sha256(data).hexdigest()
        req.add_header("Idempotency-Key", f"probe:record-kind-enum:{method}:{digest}")
    try:
        with opener.open(req, data=data, timeout=12) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as err:
        try:
            payload = json.load(err)
        except Exception:
            payload = {}
        return err.code, payload


def _body_for(namespace: str, kind: str) -> dict:
    rid = f"mfh012-kind-{kind}"
    return {
        "project_ns": namespace,
        "project": namespace,
        "id": rid,
        "content": (
            f"Record-kind enum probe (MFH-012 replay): kind={kind} accepted live "
            "(DF-2026-42 resolution proof)."
        ),
        "kind": kind,
        "domain": kind,
        "sources": [
            {
                "uri": f"chat://record-kind-enum-probe/{kind}",
                "snapshot_hash": hashlib.sha256(b"record-kind-enum-probe").hexdigest(),
            }
        ],
        "actor": "foreman-probe",
        "session": "record-kind-enum-probe",
        "key": f"mfh012-{kind}",
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            __doc__ or "Record-kind enum probe (MFH-012 replay)."
        ).splitlines()[0]
    )
    parser.add_argument(
        "--namespace", required=True, help="namespace with a fabric_records write grant"
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument(
        "--token-file",
        help="alternative to DUCKBRAIN_FABRIC_API_KEY: file whose first line is the raw token (0600)",
    )
    args = parser.parse_args()

    # Precedence: an explicit --token-file wins over the ambient env var, so a
    # stale DUCKBRAIN_FABRIC_API_KEY in the caller's environment can never
    # silently redirect the probe at another namespace's grants.
    token = ""
    if args.token_file:
        with open(args.token_file) as fh:
            text = fh.read()
        try:
            # `duckbrain token create --json` writes a JSON object (often
            # pretty-printed) with the secret under "token".
            token = str(json.loads(text).get("token", "")).strip()
        except ValueError:
            token = ""
        if not token:
            # Fallback: a raw token-line file (first non-blank line).
            for line in text.splitlines():
                if line.strip() and "=" not in line:
                    token = line.strip()
                    break
    if not token:
        token = os.environ.get("DUCKBRAIN_FABRIC_API_KEY", "").strip()
    if not token:
        print(
            "SETUP REFUSAL: set DUCKBRAIN_FABRIC_API_KEY or pass --token-file (token stays unread)"
        )
        return 2
    if not args.namespace.strip():
        print("SETUP REFUSAL: --namespace is required")
        return 2

    opener = _build_opener()
    ok = True
    for kind in LIFECYCLE_KINDS + (NEGATIVE_KIND,):
        rid = f"mfh012-kind-{kind}"
        code, payload = _call(
            opener,
            args.base_url,
            token,
            "POST",
            "/api/fabric/v1/scoped-records",
            _body_for(args.namespace, kind),
        )
        got_code = payload.get("code") if isinstance(payload, dict) else None
        print(
            f"POST {kind:>10}: http={code} code={got_code} keys={sorted(payload.keys())[:6]}"
        )
        if kind == NEGATIVE_KIND:
            if not (400 <= code < 500) or got_code != "KIND_NOT_IN_ENUM":
                ok = False
                print(
                    "  NEGATIVE-CONTROL FAIL: completion should be refused 4xx KIND_NOT_IN_ENUM"
                )
            else:
                print("  negative control OK (gate still refuses non-members)")
            continue
        # 201 = fresh create; 409 RECORD_EXISTS = this probe's earlier run
        # already created the record (idempotency keys are scoped per token,
        # so a re-run with a fresh token cannot replay the first 201). Both
        # prove the enum accepted the kind; the readback below proves the
        # stored record still carries it.
        if not (200 <= code < 300) and not (
            code == 409 and got_code == "RECORD_EXISTS"
        ):
            ok = False
            print("  FAIL: lifecycle kind not accepted")
            continue
        path = "/api/fabric/v1/scoped-records/{}?namespace={}".format(
            urllib.parse.quote(rid, safe=""),
            urllib.parse.quote(args.namespace, safe=""),
        )
        gcode, gpayload = _call(opener, args.base_url, token, "GET", path)
        print(
            f"GET  {kind:>10}: http={gcode} kind={gpayload.get('kind')} id={gpayload.get('id')}"
        )
        if gcode != 200 or gpayload.get("kind") != kind:
            ok = False
            print("  FAIL: readback mismatch")

    print("VERDICT:", "GREEN" if ok else "RED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
