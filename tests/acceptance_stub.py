"""Shared hermetic fabric + DuckBrain stand-in for the MFP-007 battery.

Shape proven by ``tests/test_t0_fetch.py`` (``_StubHandler`` / ``_StubDuckBrain``):
bind ``127.0.0.1:0`` in a daemon thread, record EVERY request, and answer from
a ``responder(record) -> (status, payload)`` callable. Nothing here talks to a
live DuckBrain: loopback only, no real credential, no external network.

The stand-in serves both surfaces the plugin uses:

* ``/api/fabric/v1/*`` — the four protocol verbs (mounts, binding,
  records:validate, receipts), behind the ``X-Fabric-Version`` gate the
  protocol doc sec 1 pins (missing header = 400 fail-closed; unknown major =
  400 ``FABRIC_VERSION_UNSUPPORTED``).
* ``GET /api/memories`` — the read-only record list the T0 duckbrain fetch
  seam consumes (``memory_fabric.client.DuckBrainReadClient``).

Every request record carries ``method``, ``path``, ``query``, ``headers``
(lower-cased) and the decoded JSON ``body`` (``None`` when there is none), so
assertions can live on the wire instead of on provider internals — the battery
must fail for the right reason if a behavior is removed.

Two-system law: this module is a TEST DOUBLE. It stores nothing durably, mints
no ledger and exists only inside a single test's lifetime.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Iterable, List, Mapping, Optional, cast
from urllib.parse import parse_qs, urlsplit

FABRIC_PREFIX = "/api/fabric/v1"
VERSION_HEADER = "x-fabric-version"
SUPPORTED_MAJOR = "1"

MOUNTS_PATH = f"{FABRIC_PREFIX}/mounts"
BINDING_PATH = f"{FABRIC_PREFIX}/binding"
VALIDATE_PATH = f"{FABRIC_PREFIX}/records:validate"
RECEIPTS_PATH = f"{FABRIC_PREFIX}/receipts"
MEMORIES_PATH = "/api/memories"

Responder = Callable[[Mapping[str, Any]], "tuple[int, Any]"]


class _StubHTTPServer(ThreadingHTTPServer):
    """Same stdlib server, with the handler's ``stub`` target made explicit."""

    stub: "AcceptanceFabric"


class _StubHandler(BaseHTTPRequestHandler):
    """Route one request into the other ``AcceptanceFabric`` instance."""

    def _record(self) -> None:  # noqa: ANN202 - http.server protocol method
        server = cast(_StubHTTPServer, self.server)
        stub = server.stub
        parsed = urlsplit(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        body: Any = None
        if raw:
            try:
                body = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                body = raw.decode("utf-8", "replace")
        record = {
            "method": self.command,
            "path": parsed.path,
            "query": {k: v[0] for k, v in parse_qs(parsed.query).items()},
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": body,
        }
        stub.requests.append(record)
        status, payload = stub.respond(record)
        data = (
            payload
            if isinstance(payload, bytes)
            else json.dumps(payload).encode("utf-8")
        )
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # every verb is recorded: an accidental mutating write shows up in the log
    do_GET = _record
    do_POST = _record
    do_PUT = _record
    do_DELETE = _record

    def log_message(self, format: str, *args) -> None:  # keep pytest output clean
        pass


class AcceptanceFabric:
    """Recording loopback stand-in for DuckBrain's fabric + record surfaces.

    Knobs (all optional, all plain attributes):

    ``records``
        Items returned by ``GET /api/memories`` (dicts with ``key``/``content``).
    ``required_version``
        Major the version gate demands. ``"1"`` (default) accepts the plugin's
        header; anything else turns every fabric request into the doc's 400
        ``FABRIC_VERSION_UNSUPPORTED`` refusal.
    ``mounts_response`` / ``receipts_response`` / ``binding_response`` /
    ``validate_response`` / ``memories_response``
        ``callable(record) -> (status, payload)`` overrides per route. Returning
        ``None`` from a hook falls back to the default success answer.
    ``responder``
        Whole-server override: when set, it answers everything and the routes
        above are ignored (the ``test_t0_fetch`` shape).

    Use as a context manager or call :meth:`start` / :meth:`stop` explicitly.
    """

    def __init__(
        self,
        records: Optional[Iterable[Mapping[str, Any]]] = None,
        *,
        required_version: str = SUPPORTED_MAJOR,
    ) -> None:
        self.requests: List[dict] = []
        self.records: List[dict] = [dict(item) for item in (records or ())]
        self.required_version = required_version
        self.mounts_response: Optional[Responder] = None
        self.receipts_response: Optional[Responder] = None
        self.binding_response: Optional[Responder] = None
        self.validate_response: Optional[Responder] = None
        self.memories_response: Optional[Responder] = None
        self.responder: Optional[Responder] = None
        self._server = _StubHTTPServer(("127.0.0.1", 0), _StubHandler)
        self._server.daemon_threads = True
        self._server.stub = self
        self._thread: Optional[threading.Thread] = None

    # -- lifecycle ------------------------------------------------------
    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        host_text = (
            host.decode("utf-8", "strict") if isinstance(host, bytes) else str(host)
        )
        return f"http://{host_text}:{port}"

    def start(self) -> "AcceptanceFabric":
        self._thread = threading.Thread(target=self._server.serve_forever)
        self._thread.daemon = True
        self._thread.start()
        return self

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def __enter__(self) -> "AcceptanceFabric":
        return self.start()

    def __exit__(self, *_exc: Any) -> None:
        self.stop()

    # -- answering ------------------------------------------------------
    def respond(self, record: Mapping[str, Any]) -> "tuple[int, Any]":
        """Answer one recorded request (``responder`` wins when installed)."""
        if self.responder is not None:
            return self.responder(record)

        path = record["path"]
        if path.startswith(FABRIC_PREFIX):
            gate = self._version_gate(record)
            if gate is not None:
                return gate

        hook, default = self._route(record)
        if hook is not None:
            answer = hook(record)
            if answer is not None:
                return answer
        return default

    def _route(self, record: Mapping[str, Any]):
        path = record["path"]
        if path == MOUNTS_PATH:
            body = record.get("body") or {}
            mounts = body.get("mounts") if isinstance(body, Mapping) else None
            applied = len(mounts) if isinstance(mounts, list) else 0
            return (
                self.mounts_response,
                (200, {"applied": applied, "rejected": [], "table_version": 1}),
            )
        if path == RECEIPTS_PATH:
            body = record.get("body") or {}
            turn = body.get("turn") if isinstance(body, Mapping) else None
            session_id = body.get("session_id") if isinstance(body, Mapping) else None
            return (
                self.receipts_response,
                (200, {"ok": True, "session_id": session_id, "turn": turn}),
            )
        if path == BINDING_PATH:
            return (
                self.binding_response,
                (404, {"error": "not found", "code": "NOT_FOUND"}),
            )
        if path == VALIDATE_PATH:
            return (
                self.validate_response,
                (200, {"valid": True, "record_id": "rec-1", "content_hash": "h-1"}),
            )
        if path == MEMORIES_PATH:
            return (
                self.memories_response,
                (200, {"items": list(self.records), "total": len(self.records)}),
            )
        return (None, (404, {"error": f"no route {path}", "code": "NOT_FOUND"}))

    def _version_gate(self, record: Mapping[str, Any]):
        """The doc's fail-closed version header: 400 on missing/unknown major."""
        header = record["headers"].get(VERSION_HEADER)
        if header is None or not str(header).strip():
            return (
                400,
                {
                    "error": "X-Fabric-Version header missing (fail-closed)",
                    "code": "FABRIC_VERSION_MISSING",
                },
            )
        major = str(header).strip().split(".", 1)[0]
        if major != self.required_version:
            return (
                400,
                {
                    "error": f"unsupported fabric version {header!r}",
                    "code": "FABRIC_VERSION_UNSUPPORTED",
                },
            )
        return None

    # -- recorded-request accessors -------------------------------------
    def requests_to(self, path: str) -> List[dict]:
        return [r for r in self.requests if r["path"] == path]

    def bodies(self, path: str) -> List[Any]:
        return [r["body"] for r in self.requests_to(path)]

    def count(self, path: str) -> int:
        return len(self.requests_to(path))

    def clear(self) -> None:
        self.requests.clear()
