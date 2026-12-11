#!/usr/bin/env python3
"""Mount and prefetch real DuckBrain content for one project namespace.

The probe uses a scoped writer token minted for the exact namespace, builds the
real provider against a throwaway config root with lane aliases disabled, and
reports what the live daemon returned. It never prints or persists the token.
The optional bootstrap writes a diagnostic ``raw_note`` record. The shipped
coding profile selects completed and prd records, not that diagnostic, so this
write does not supply mount content for a fresh namespace.

Usage:
    python3 scripts/probe_live_wire.py [--token-file PATH] <namespace>
    python3 scripts/probe_live_wire.py --bootstrap [--token-file PATH] <namespace>

``PATH`` defaults to ``$DUCKBRAIN_FABRIC_TOKEN_FILE`` or
``~/.config/duckbrain/mf-probe-rw-token.json``. It is the one-line JSON output
of ``duckbrain token create --json``. Exit 0 requires a scoped session, at
least one applied mount, and nonempty prefetched content.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _wire_types() -> tuple[Any, Any, Any]:
    """Resolve repo-local types after the script's search-path bootstrap."""
    from memory_fabric.client import FabricHttpClient
    from memory_fabric.client_stub import WireUnavailable
    from memory_fabric.controller import MemoryFabricProvider

    return FabricHttpClient, WireUnavailable, MemoryFabricProvider


FabricHttpClient, WireUnavailable, MemoryFabricProvider = _wire_types()

DEFAULT_TOKEN_FILE = "~/.config/duckbrain/mf-probe-rw-token.json"
TOKEN_FILE_ENV = "DUCKBRAIN_FABRIC_TOKEN_FILE"
USAGE = "usage: probe_live_wire.py [--bootstrap] [--token-file PATH] <namespace>"

BOOTSTRAP_CONTENT = (
    "MFH-009: Mint a fabric-writer token for the exact project namespace, "
    "store its JSON securely outside the repository, then run the live wire "
    "probe and verify both mounted and prefetch_chars are positive."
)


def parse_args(args: list[str], environ: dict[str, str]) -> tuple[str, Path, bool]:
    """Parse the small CLI without argparse's non-JSON usage diagnostics."""
    namespace_args: list[str] = []
    token_file_arg: str | None = None
    do_bootstrap = False
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--bootstrap" and not do_bootstrap:
            do_bootstrap = True
        elif arg == "--token-file" and token_file_arg is None:
            index += 1
            if index >= len(args) or not args[index].strip():
                raise ValueError(USAGE)
            token_file_arg = args[index]
        elif arg.startswith("--token-file=") and token_file_arg is None:
            token_file_arg = arg.split("=", 1)[1]
            if not token_file_arg.strip():
                raise ValueError(USAGE)
        elif arg.startswith("--"):
            raise ValueError(USAGE)
        else:
            namespace_args.append(arg)
        index += 1

    if len(namespace_args) != 1 or not namespace_args[0].strip():
        raise ValueError(USAGE)
    token_file = Path(
        token_file_arg or environ.get(TOKEN_FILE_ENV, DEFAULT_TOKEN_FILE)
    ).expanduser()
    return namespace_args[0].strip(), token_file, do_bootstrap


def read_token(token_file: Path) -> str:
    """Read only the mint result's token; malformed input gets a generic error."""
    data = json.loads(token_file.read_text(encoding="utf-8"))
    token = data.get("token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token.strip():
        raise ValueError("missing token")
    return token


def bootstrap(namespace: str, token: str) -> dict[str, str]:
    """Write the explicitly requested lane lesson through the real wire client."""
    client = FabricHttpClient(api_key=token)
    replayed = False
    open_wire = client._urlopen

    def capture(request: Any, timeout: float) -> Any:
        nonlocal replayed
        response = open_wire(request, timeout=timeout)
        replayed = response.headers.get("Idempotent-Replayed", "").lower() == "true"
        return response

    client._urlopen = capture
    record_id = "mfh009-mint-probe-lesson"
    body = {
        "id": record_id,
        "project_ns": namespace,
        "project": namespace,
        "kind": "raw_note",
        "source": "MFH-009",
        "content": BOOTSTRAP_CONTENT,
    }
    result = client._call(
        "bootstrap",
        "POST",
        "http://127.0.0.1:3000/api/fabric/v1/records",
        body,
        record_id,
    )
    receipt = result.get("receipt")
    if (
        result.get("record_id") != record_id
        or not isinstance(receipt, dict)
        or receipt.get("status") not in ("recorded", "duplicate")
    ):
        raise ValueError("bootstrap response lacks a valid record id or receipt status")
    if receipt["status"] == "duplicate" and not replayed:
        raise ValueError(
            "bootstrap duplicate receipt without replay: write action unknown"
        )
    action = "unchanged" if replayed else "created"
    return {"record_id": record_id, "action": action}


def emit(payload: dict[str, object]) -> None:
    """The entire stdout contract: exactly one JSON object, never a credential."""
    print(json.dumps(payload, sort_keys=True))


def main(argv: list[str]) -> int:
    try:
        namespace, token_file, do_bootstrap = parse_args(argv[1:], dict(os.environ))
    except ValueError:
        emit({"status": "usage", "error": USAGE})
        return 2

    try:
        token = read_token(token_file)
    except (OSError, ValueError, json.JSONDecodeError):
        emit(
            {
                "status": "unavailable",
                "error": "token file unreadable or invalid",
                "namespace": namespace,
            }
        )
        return 3

    bootstrap_result: dict[str, str] | None = None
    if do_bootstrap:
        try:
            bootstrap_result = bootstrap(namespace, token)
        except (WireUnavailable, ValueError) as exc:
            emit(
                {
                    "status": "bootstrap_failed",
                    "namespace": namespace,
                    "error": str(exc),
                }
            )
            return 1

    token_root = Path(tempfile.mkdtemp(prefix="mf-probe-"))
    previous_key = os.environ.get("DUCKBRAIN_FABRIC_API_KEY")
    try:
        os.environ["DUCKBRAIN_FABRIC_API_KEY"] = token
        template = (REPO_ROOT / "memory_fabric" / "defaults" / "coding.yaml").read_text(
            encoding="utf-8"
        )
        # A lane alias could silently test a different namespace. Keep every
        # real rule but replace only the alias map in this probe-only profile.
        start = template.index("\nprojects:\n")
        end = template.index(
            "\n# ---------------------------------------------------------------------------",
            start,
        )
        (token_root / "coding.yaml").write_text(
            template[:start] + "\nprojects: {}\n" + template[end:], encoding="utf-8"
        )
        provider = MemoryFabricProvider(profile="coding", config_root=str(token_root))
        session_id = (
            "mfh009-probe-"
            + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            + "-"
            + uuid.uuid4().hex
        )
        provider.initialize(
            session_id,
            session_tags={
                "project": namespace,
                "grade": "declared",
                "chat_id": "mfh009-probe-chat",
                "thread_id": "mfh009-probe-thread",
                "task_id": "MFH-009",
                "mode": "verification",
                "workspace": str(REPO_ROOT),
            },
        )
        text = provider.prefetch("probe", session_id=session_id)
        stats = provider.stats()
        mount_rows = [
            {
                "uri": getattr(entry, "uri", ""),
                "status": getattr(entry, "status", ""),
                "served_chars": getattr(entry, "served_chars", 0),
                "content_chars": len(getattr(entry, "content", "") or ""),
                "detail": getattr(entry, "detail", ""),
            }
            for entry in getattr(provider, "_mounts", [])
        ]
        prefetch_chars = len(text or "")
        payload: dict[str, object] = {
            "status": "ok",
            "namespace": namespace,
            "session_id": session_id,
            "scoped": stats.get("scoped"),
            "grade": stats.get("grade"),
            "mounted": stats.get("mounted", 0),
            "mounts": stats.get("mounts", 0),
            "prefetch_chars": prefetch_chars,
            "degraded_reason": stats.get("degraded_reason", ""),
            "wire_client_reason": stats.get("wire_client_reason", ""),
            "detail": mount_rows,
        }
        if bootstrap_result is not None:
            payload["bootstrap"] = bootstrap_result
        ok = (
            payload["scoped"] is True
            and isinstance(payload["mounted"], int)
            and payload["mounted"] >= 1
            and prefetch_chars > 0
        )
        payload["status"] = "ok" if ok else "not_mounted"
        emit(payload)
        return 0 if ok else 1
    finally:
        if previous_key is None:
            os.environ.pop("DUCKBRAIN_FABRIC_API_KEY", None)
        else:
            os.environ["DUCKBRAIN_FABRIC_API_KEY"] = previous_key
        shutil.rmtree(token_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
