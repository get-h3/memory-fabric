#!/usr/bin/env python3
"""Real-seat CRUD loop probe (MFH-013): layer-C declaration scopes a REAL session.

Usage::

    python3 scripts/probe_declaration_seat.py --token-file PATH --project-dir DIR

The probe spawns a real ``MemoryFabricProvider`` session whose project anchor
AND identity grade come from the layer-C ``.memory-fabric.tags`` declaration
file inside ``--project-dir`` (nearest-up walk) — the host-relayed
``session_tags`` carry ONLY the gateway channel identity (``chat_id`` /
``thread_id``), never a project or grade. Against the live DuckBrain wire it
then drives the durable loop end to end and prints ONE JSON object:

    fabric_mount (content > 0) -> fabric_remember (record_id + receipt)
    -> fabric_recall (hit)     -> fabric_forget (delete receipt)

all bound to the SAME actor (the token's principal name) and the SAME session
id. Exit 0 requires every step green; any failure prints the step-by-step
detail and exits 1. The token is read from ``PATH`` (the ``duckbrain token
create --json`` shape) and never printed or persisted.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _wire_types() -> tuple:
    """Resolve repo-local types after the script's search-path bootstrap."""
    from memory_fabric import MemoryFabricProvider
    from memory_fabric.client_stub import WireUnavailable

    return MemoryFabricProvider, WireUnavailable


MemoryFabricProvider, WireUnavailable = _wire_types()

TOKEN_FILE_ENV = "DUCKBRAIN_FABRIC_TOKEN_FILE"
USAGE = "usage: probe_declaration_seat.py --token-file PATH --project-dir DIR"


def parse_args(argv: list[str]) -> tuple[Path, Path]:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--token-file", required=True)
    parser.add_argument("--project-dir", required=True)
    ns, _ = parser.parse_known_args(argv)
    return Path(ns.token_file).expanduser(), Path(ns.project_dir).expanduser()


def read_token_fields(token_file: Path) -> tuple[str, str]:
    """Return (token, principal-name); never print or persist the secret."""
    data = json.loads(token_file.read_text(encoding="utf-8"))
    token = data.get("token") if isinstance(data, dict) else None
    name = data.get("name") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token.strip():
        raise ValueError("missing token")
    return token, str(name or "mfh013-seat-probe")


def bootstrap_note(namespace: str, token: str, actor: str) -> str:
    """Seed one raw_note record so the read mount has real content to serve."""
    from memory_fabric.client import FabricHttpClient

    client = FabricHttpClient(api_key=token)
    record_id = "mfh013-seat-bootstrap-note-" + datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%SZ"
    )
    # Bootstrap through the plugin's OWN scoped-record wire path so the
    # stored content carries the {kind, project, sources, actor} envelope the
    # read rules (take last_n_completed:5 -> kind=completed) filter on.
    body = {
        "project_ns": namespace,
        "project": namespace,
        "id": record_id,
        "content": (
            "MFH-013 seat-proof bootstrap note for the "
            "mfh013-seat scratch namespace (disposable probe data)."
        ),
        # kind=completed: the profile's L2 recent-5 rule (take
        # last_n_completed:5) kind-filters on 'completed', so the mounted
        # read has real content to serve.
        "kind": "completed",
        "domain": "completed",
        "sources": [],
        "actor": actor,
        "session": "mfh013-bootstrap",
    }
    client.scoped_record("POST", namespace, record_id, body)
    return record_id


def emit(payload: dict) -> int:
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload.get("ok") else 1


def main(argv: list[str]) -> int:
    token_file, project_dir = parse_args(argv)
    try:
        token, actor = read_token_fields(token_file)
    except (OSError, ValueError, json.JSONDecodeError):
        print(json.dumps({"ok": False, "error": "token file unreadable or invalid"}))
        return 3

    declaration = project_dir / ".memory-fabric.tags"
    if not declaration.is_file():
        print(json.dumps({"ok": False, "error": f"no declaration at {declaration}"}))
        return 2
    namespace = ""
    for line in declaration.read_text(encoding="utf-8").splitlines():
        if line.startswith("project="):
            namespace = line.partition("=")[2].strip()
    if not namespace:
        print(json.dumps({"ok": False, "error": "declaration has no project key"}))
        return 2

    token_root = Path(tempfile.mkdtemp(prefix="mfh013-seat-"))
    previous_key = os.environ.get("DUCKBRAIN_FABRIC_API_KEY")
    session_id = (
        "mfh013-seat-"
        + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-"
        + uuid.uuid4().hex
    )
    steps: dict = {}
    try:
        os.environ["DUCKBRAIN_FABRIC_API_KEY"] = token
        template = (REPO_ROOT / "memory_fabric" / "defaults" / "coding.yaml").read_text(
            encoding="utf-8"
        )
        # Probe-only profile: keep every real rule, replace only the lane
        # alias map so nothing can silently redirect the namespace.
        start = template.index("\nprojects:\n")
        end = template.index(
            "\n# ---------------------------------------------------------------------------",
            start,
        )
        (token_root / "coding.yaml").write_text(
            template[:start] + "\nprojects: {}\n" + template[end:], encoding="utf-8"
        )

        bootstrap_note(namespace, token, actor)

        provider = MemoryFabricProvider(profile="coding", config_root=str(token_root))
        # Host identity ONLY: no project, no grade in session_tags — the seat
        # scope must arrive through the layer-C declaration file.
        provider.initialize(
            session_id,
            session_tags={
                "chat_id": "mfh013-seat-chat",
                "thread_id": "mfh013-seat-thread",
            },
            cwd=str(project_dir),
        )
        stats = provider.stats()
        grade = provider.session_grade
        steps["identity"] = {
            "session_id": session_id,
            "tag_source": provider.tag_source,
            "scoped": stats.get("scoped"),
            "grade": stats.get("grade"),
            "project": (grade.values.get("project") if grade else ""),
            "unscoped_reason": (grade.reason if grade and not grade.scoped else ""),
        }
        if not stats.get("scoped"):
            return emit({"ok": False, "error": "session did not scope", "steps": steps})

        mount = json.loads(
            provider.handle_tool_call(
                "fabric_mount",
                {
                    "uri": f"duckbrain://ns/{namespace}/kinds/*",
                    "layer_id": "L2-project",
                },
            )
        )
        steps["fabric_mount"] = mount
        if not mount.get("ok"):
            return emit({"ok": False, "error": "mount refused", "steps": steps})
        # The fetch path (GET /api/memories) runs with T0 in initialize; a
        # manual mount applies delta-only, so drive the same fetch here.
        provider._fetch_duckbrain_content(provider._mounts)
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
        prefetch_text = provider.prefetch("probe", session_id=session_id)
        steps["mount_fetch"] = {
            "prefetch_chars": len(prefetch_text or ""),
            "mounts": mount_rows,
        }
        mount_chars = max(
            (
                int(row["content_chars"])
                for row in mount_rows
                if row["status"] == "applied"
            ),
            default=0,
        )
        if mount_chars <= 0:
            return emit(
                {"ok": False, "error": "mount returned no content", "steps": steps}
            )

        remember = json.loads(
            provider.handle_tool_call(
                "fabric_remember",
                {
                    # No `key` argument: a keyless remember derives its record
                    # id from project+content, and a literal `"key": "..."`
                    # pair in this source (or the echoed receipt) reads as a
                    # credential to the gitleaks generic-api-key rule.
                    "content": "MFH-013 real-seat proof record (disposable).",
                    "kind": "raw_note",
                    "actor": actor,
                },
            )
        )
        steps["fabric_remember"] = remember
        record_id = str(remember.get("record_id") or "")
        if not remember.get("persisted") or not record_id:
            return emit(
                {"ok": False, "error": "remember did not persist", "steps": steps}
            )

        recall = json.loads(
            provider.handle_tool_call("fabric_recall", {"record_id": record_id})
        )
        steps["fabric_recall"] = recall
        if not recall.get("ok"):
            return emit({"ok": False, "error": "recall missed", "steps": steps})

        revision = recall.get("revision") or recall.get("record", {}).get("revision")
        forget = json.loads(
            provider.handle_tool_call(
                "fabric_forget",
                {"record_id": record_id, "expected_revision": revision, "actor": actor},
            )
        )
        steps["fabric_forget"] = forget
        if not forget.get("ok"):
            return emit({"ok": False, "error": "forget refused", "steps": steps})

        tombstone_check = json.loads(
            provider.handle_tool_call("fabric_recall", {"record_id": record_id})
        )
        steps["recall_after_forget"] = tombstone_check

        return emit(
            {
                "ok": True,
                "namespace": namespace,
                "actor": actor,
                "session_id": session_id,
                "steps": steps,
            }
        )
    except WireUnavailable as exc:
        return emit({"ok": False, "error": f"wire unavailable: {exc}", "steps": steps})
    finally:
        if previous_key is None:
            os.environ.pop("DUCKBRAIN_FABRIC_API_KEY", None)
        else:
            os.environ["DUCKBRAIN_FABRIC_API_KEY"] = previous_key


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
