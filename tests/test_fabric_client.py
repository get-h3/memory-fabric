"""Hermetic tests for the MFP-003 ``/api/fabric/v1`` wire client.

No network to :3000 and no real DuckBrain: every test talks to a scripted
``http.server`` bound to ``127.0.0.1:0`` in a daemon thread (the conftest
``no_network`` audit hook stays disarmed here — these tests DO open
loopback sockets, deliberately and only locally).

The suite proves the wire contract the protocol doc pins: version + auth
headers on every verb, idempotency keys on mutating verbs, the flat error
envelope (deterministic refusals vs. retryable failures), and the
retry-then-degrade contract the controller relies on.
"""

from __future__ import annotations

import inspect
import json
import socket
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

import pytest

from memory_fabric import (
    FabricHttpClient,
    FabricRefused,
    FabricWireClient,
    WireUnavailable,
)
from memory_fabric.client import DuckBrainReadClient, DuckBrainReadSettings


# ---------------------------------------------------------------------
# scripted loopback server: records requests, replays scripted responses
# ---------------------------------------------------------------------


class _BindHostServer(ThreadingHTTPServer):
    """ThreadingHTTPServer over a chosen socket family (MFP-026).

    ``address_family`` must be an INSTANCE attribute set before
    ``TCPServer.__init__`` binds: ``socket.bind`` resolves the host through
    ``getaddrinfo`` filtered by the class-default AF_INET, which would refuse
    an ``::1`` bind. IPv6 literal hosts (``:`` present) select AF_INET6.
    """

    def __init__(self, address, handler):
        self.address_family = socket.AF_INET6 if ":" in address[0] else socket.AF_INET
        super().__init__(address, handler)


class ScriptedFabricServer:
    """Records every request and answers from a responder callable.

    ``responder(record, request_index) -> (status, payload)`` where payload is
    a JSON-serializable object or raw bytes (for malformed-body tests).
    """

    def __init__(self, responder, bind_host="127.0.0.1"):
        self.requests = []
        self._responder = responder
        self._lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # keep pytest output clean
                pass

            def _handle(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                record = {
                    "method": self.command,
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": body,
                }
                with outer._lock:
                    outer.requests.append(record)
                    index = len(outer.requests)
                status, payload = outer._responder(record, index)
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

            do_GET = _handle
            do_POST = _handle
            do_CONNECT = _handle  # MFP-026: record CONNECT tunnel requests

        self._server = _BindHostServer((bind_host, 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    @property
    def port(self) -> int:
        """Bound port (MFP-026: lets tests aim exact URL host forms at it)."""
        return self._server.server_address[1]

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)


@pytest.fixture
def fabric_server():
    made = []

    def _make(responder, bind_host="127.0.0.1"):
        server = ScriptedFabricServer(responder, bind_host=bind_host)
        made.append(server)
        return server

    yield _make
    for server in made:
        server.close()


def make_client(server, **overrides):
    kwargs = {"base_url": server.url, "api_key": "test-key"}
    kwargs.update(overrides)
    client = FabricHttpClient(**kwargs)
    client._sleep = lambda _seconds: None  # keep retry tests fast
    return client


def ok_response(record, index):
    return 200, {"ok": True}


# ---------------------------------------------------------------------
# drop-in contract
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "verb",
    ["apply_mounts", "get_binding", "validate_record", "append_receipt"],
)
def test_verb_signatures_match_the_stub_drop_in(verb):
    """Same four verbs, same keyword call shapes as FabricWireClient.

    Compared as (name, kind, default) triples — the drop-in contract is the
    CALL SHAPE; annotation text is deliberately out of contract (the stub
    spells ``Optional[...]``, this client ``X | None``).
    """

    def shape(func):
        return [
            (param.name, param.kind, param.default)
            for param in inspect.signature(func).parameters.values()
        ]

    assert shape(getattr(FabricHttpClient, verb)) == shape(
        getattr(FabricWireClient, verb)
    )


# ---------------------------------------------------------------------
# headers on every verb
# ---------------------------------------------------------------------


def test_version_and_auth_headers_on_every_verb(fabric_server):
    server = fabric_server(ok_response)
    client = make_client(server)
    client.apply_mounts("s-1", 14, idempotency_key="t14-mounts")
    client.get_binding("s-1")
    client.validate_record({"content": "x"}, kind="concept", project="proj-acme")
    client.append_receipt({"session_id": "s-1", "turn": 14})

    assert len(server.requests) == 4
    for record in server.requests:
        assert record["headers"]["x-fabric-version"] == "1"
        assert record["headers"]["x-api-key"] == "test-key"
        assert record["headers"]["content-type"] == "application/json"


def test_idempotency_key_on_mutating_verbs_only(fabric_server):
    server = fabric_server(ok_response)
    client = make_client(server)
    client.apply_mounts("s-1", 14, idempotency_key="t14-mounts")
    client.get_binding("s-1")
    client.validate_record({"content": "x"}, kind="concept", project="p")
    client.append_receipt({"session_id": "s-1", "turn": 14})

    keys = {
        record["path"].split("?")[0]: record["headers"].get("idempotency-key")
        for record in server.requests
    }
    assert keys["/api/fabric/v1/mounts"] == "t14-mounts"
    assert keys["/api/fabric/v1/binding"] is None
    assert keys["/api/fabric/v1/receipts"]  # deterministic default present
    # validate_record is the PRE-FLIGHT verb: no write, no key.
    assert keys["/api/fabric/v1/records:validate"] is None


def test_receipt_idempotency_key_is_deterministic_per_session_turn(
    fabric_server,
):
    server = fabric_server(ok_response)
    client = make_client(server)
    client.append_receipt({"session_id": "s-1", "turn": 14})
    client.append_receipt({"session_id": "s-1", "turn": 14})
    client.append_receipt({"session_id": "s-1", "turn": 15})
    client.append_receipt({"session_id": "s-2", "turn": 14})

    receipts = [r for r in server.requests if r["path"] == "/api/fabric/v1/receipts"]
    keys = [r["headers"]["idempotency-key"] for r in receipts]
    assert keys[0] == keys[1]  # identical replay → identical key
    assert len(set(keys)) == 3  # different (session, turn) → different keys
    client2 = make_client(server)
    client2.append_receipt(
        {"session_id": "s-9", "turn": 1}, idempotency_key="explicit-key"
    )
    assert server.requests[-1]["headers"]["idempotency-key"] == "explicit-key"


# ---------------------------------------------------------------------
# request bodies follow the protocol doc
# ---------------------------------------------------------------------


def test_apply_mounts_body_carries_protocol_fields(fabric_server):
    server = fabric_server(ok_response)
    client = make_client(server)
    client.apply_mounts(
        "s-123",
        14,
        mounts=[{"uri": "duckbrain://ns/proj-acme/kinds/prd", "slice": "head"}],
        unmounts=["duckbrain://ns/proj-old/kinds/brief"],
        reslices=[{"mount_key": "h", "slice": "task-packet"}],
        idempotency_key="t14-mounts",
        project_ns="proj-acme",
        trigger="manual",
    )

    record = server.requests[0]
    assert record["method"] == "POST"
    assert record["path"] == "/api/fabric/v1/mounts"
    body = json.loads(record["body"])
    assert body["session_id"] == "s-123"
    assert body["turn"] == 14
    assert body["project_ns"] == "proj-acme"  # provided via **extra
    assert body["mounts"] == [
        {"uri": "duckbrain://ns/proj-acme/kinds/prd", "slice": "head"}
    ]
    assert body["unmounts"] == ["duckbrain://ns/proj-old/kinds/brief"]
    assert body["reslices"] == [{"mount_key": "h", "slice": "task-packet"}]
    assert body["idempotency_key"] == "t14-mounts"
    assert body["trigger"] == "manual"  # additive extra rides along


def test_validate_record_body_merges_record_with_envelope_fields(fabric_server):
    server = fabric_server(ok_response)
    client = make_client(server)
    client.validate_record(
        {"content": "x"},
        kind="concept",
        project="proj-acme",
        sources=[{"uri": "duckbrain://ns/p/kinds/note", "snapshot_hash": "h1"}],
    )

    record = server.requests[0]
    assert record["method"] == "POST"
    assert record["path"] == "/api/fabric/v1/records:validate"
    body = json.loads(record["body"])
    assert body["content"] == "x"
    assert body["kind"] == "concept"
    assert body["project"] == "proj-acme"
    assert body["sources"] == [
        {"uri": "duckbrain://ns/p/kinds/note", "snapshot_hash": "h1"}
    ]
    assert body["actor"] == "plugin"


def test_append_receipt_body_merges_extra(fabric_server):
    server = fabric_server(ok_response)
    client = make_client(server)
    client.append_receipt({"session_id": "s-1", "turn": 14, "trigger": "T0"}, hold_ms=3)

    body = json.loads(server.requests[0]["body"])
    assert body == {
        "session_id": "s-1",
        "turn": 14,
        "trigger": "T0",
        "hold_ms": 3,
    }


# ---------------------------------------------------------------------
# retry-then-degrade (the controller's WireUnavailable contract)
# ---------------------------------------------------------------------


@pytest.mark.parametrize("max_attempts", [2, 3])
def test_always_503_retries_exactly_max_attempts_then_degrades(
    fabric_server, max_attempts
):
    server = fabric_server(
        lambda record, index: (503, {"error": "busy", "code": "SERIALIZER_LOCKED"})
    )
    client = make_client(server, max_attempts=max_attempts)

    with pytest.raises(WireUnavailable) as excinfo:
        client.apply_mounts("s-1", 1, idempotency_key="k")
    assert excinfo.value.verb == "apply_mounts"
    assert "503" in excinfo.value.reason
    assert len(server.requests) == max_attempts  # exactly, no retry storm
    assert not isinstance(excinfo.value, FabricRefused)


def test_retryable_envelope_codes_retry_even_outside_plain_503(fabric_server):
    for retryable in ("SERIALIZER_LOCKED", "SUBSCRIBER_LIMIT"):
        server = fabric_server(
            lambda record, index, code=retryable: (503, {"error": "busy", "code": code})
        )
        client = make_client(server)
        with pytest.raises(WireUnavailable):
            client.append_receipt({"session_id": "s-1", "turn": 1})
        assert len(server.requests) == 3  # default max_attempts
        server.close()


def test_network_error_retries_then_degrades(fabric_server):
    server = fabric_server(ok_response)
    # Point the client at a port with no listener: every attempt fails with a
    # network error; count attempts by wrapping the urlopen seam.
    dead_client = FabricHttpClient(
        base_url="http://127.0.0.1:1", api_key="k", max_attempts=3
    )
    attempts = []
    real_urlopen = dead_client._urlopen

    def counting_urlopen(request, timeout=None):
        attempts.append(request)
        return real_urlopen(request, timeout=timeout)

    dead_client._urlopen = cast(Any, counting_urlopen)
    dead_client._sleep = lambda _seconds: None

    with pytest.raises(WireUnavailable) as excinfo:
        dead_client.get_binding("s-1")
    assert excinfo.value.verb == "get_binding"
    assert "network error" in excinfo.value.reason
    assert len(attempts) == 3
    server.close()  # (unused scripted server torn down)


def test_malformed_2xx_body_retries_then_degrades(fabric_server):
    server = fabric_server(lambda record, index: (200, b"this is not json"))
    client = make_client(server)
    with pytest.raises(WireUnavailable) as excinfo:
        client.get_binding("s-1")
    assert excinfo.value.verb == "get_binding"
    assert len(server.requests) == 3


def test_unlisted_4xx_degrades_immediately_without_retry(fabric_server):
    server = fabric_server(
        lambda record, index: (401, {"error": "nope", "code": "AUTH"})
    )
    client = make_client(server)
    with pytest.raises(WireUnavailable) as excinfo:
        client.get_binding("s-1")
    assert "401" in excinfo.value.reason
    assert len(server.requests) == 1  # no retry storm on a definitive answer


# ---------------------------------------------------------------------
# deterministic protocol refusals (fail-closed, no retry)
# ---------------------------------------------------------------------


def test_conflict_refusal_raises_fabric_refused_with_code_preserved(
    fabric_server,
):
    server = fabric_server(
        lambda record, index: (
            409,
            {
                "error": "session identity unresolved",
                "code": "SESSION_IDENTITY_UNRESOLVED",
            },
        )
    )
    client = make_client(server)
    with pytest.raises(FabricRefused) as excinfo:
        client.apply_mounts("s-1", 1, idempotency_key="k")

    exc = excinfo.value
    assert exc.code == "SESSION_IDENTITY_UNRESOLVED"
    assert exc.status == 409
    assert exc.verb == "apply_mounts"
    assert "SESSION_IDENTITY_UNRESOLVED" in str(exc)
    assert isinstance(exc, WireUnavailable)  # controller degrade path intact
    assert len(server.requests) == 1  # deterministic refusals are NEVER retried


def test_version_refusal_is_fail_closed(fabric_server):
    server = fabric_server(
        lambda record, index: (
            400,
            {
                "error": "unsupported fabric version",
                "code": "FABRIC_VERSION_UNSUPPORTED",
            },
        )
    )
    client = make_client(server)
    with pytest.raises(FabricRefused) as excinfo:
        client.append_receipt({"session_id": "s-1", "turn": 0})

    assert excinfo.value.code == "FABRIC_VERSION_UNSUPPORTED"
    assert excinfo.value.status == 400
    assert "FABRIC_VERSION_UNSUPPORTED" in str(excinfo.value)
    assert len(server.requests) == 1


@pytest.mark.parametrize("status", [400, 403, 409, 422])
def test_every_deterministic_status_refuses(fabric_server, status):
    server = fabric_server(
        lambda record, index: (status, {"error": "no", "code": "WHATEVER"})
    )
    client = make_client(server)
    with pytest.raises(FabricRefused) as excinfo:
        client.validate_record({"content": "x"}, kind="concept", project="p")
    assert excinfo.value.status == status
    assert excinfo.value.code == "WHATEVER"
    server.close()


# ---------------------------------------------------------------------
# binding semantics
# ---------------------------------------------------------------------


def test_binding_404_returns_none_unbound_is_normal(fabric_server):
    server = fabric_server(
        lambda record, index: (404, {"error": "not found", "code": "NOT_FOUND"})
    )
    client = make_client(server)
    assert client.get_binding("s-unbound") is None

    record = server.requests[0]
    assert record["method"] == "GET"
    assert record["path"] == "/api/fabric/v1/binding?session_id=s-unbound"


def test_binding_200_body_is_parsed_and_returned(fabric_server):
    binding = {
        "profile": "coding",
        "platform": "telegram",
        "chat_id": "chat-1",
        "thread_id": "thread-1",
        "project": "proj-acme",
        "grade": "verified",
        "last_receipt_turn": 14,
    }
    server = fabric_server(lambda record, index: (200, binding))
    client = make_client(server)
    assert client.get_binding("s-1") == binding


# ---------------------------------------------------------------------
# proxy environment (MFP-024): loopback targets bypass proxy env
# ---------------------------------------------------------------------

DEAD_PROXY = "http://127.0.0.1:9"  # discard port: nothing listens, instant refusal

# TEST-NET-1 host: never routable, so a DIRECT connection is impossible —
# only a proxy can answer a request aimed at it (the control-leg target).
UNROUTABLE_TARGET = "http://192.0.2.1:3000"


def force_dead_proxy_env(monkeypatch):
    """Aim every proxy variable at a dead proxy; clear the NO_PROXY escapes.

    urllib caches its module-global default opener on first use, so the
    cached opener is reset too: the proxy env is re-read at open time exactly
    like a fresh production process (the bunker battery leg).
    """
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    for name in (
        "HTTP_PROXY",
        "http_proxy",
        "HTTPS_PROXY",
        "https_proxy",
        "ALL_PROXY",
        "all_proxy",
    ):
        monkeypatch.setenv(name, DEAD_PROXY)
    monkeypatch.setattr(urllib.request, "_opener", None)


def test_loopback_wire_bypasses_dead_proxy_env(fabric_server, monkeypatch):
    """MFP-024: with HTTP_PROXY/HTTPS_PROXY/ALL_PROXY pointing at a dead
    proxy, verbs against the loopback DuckBrain (127.0.0.1) must STILL reach
    the local stub — the battery's tagged-spawn self-mount leg. The stub's
    recorded requests are the proof: a proxied route can only fail to
    connect, never answer.
    """
    force_dead_proxy_env(monkeypatch)
    server = fabric_server(ok_response)
    client = make_client(server)

    assert client.get_binding("s-1") == {"ok": True}
    assert client.apply_mounts("s-1", 1, idempotency_key="k") == {"ok": True}
    assert len(server.requests) == 2  # both verbs landed on the loopback stub


def test_read_seam_loopback_bypasses_dead_proxy_env(fabric_server, monkeypatch):
    """MFP-024: the DuckBrainReadClient loopback fetch ignores proxy env too
    (same self-hosted :3000 target, same defect shape)."""
    force_dead_proxy_env(monkeypatch)
    server = fabric_server(
        lambda record, index: (
            200,
            {
                "items": [
                    {"key": "k-1", "content": '{"kind":"completed","text":"fabric"}'}
                ]
            },
        )
    )
    settings = DuckBrainReadSettings(
        base_url=server.url,
        api_key_env="DUCKBRAIN_FABRIC_API_KEY",
        api_key="test-key",
        timeout=5.0,
        max_records=5,
    )
    fetched = DuckBrainReadClient(settings).fetch_slice(
        "duckbrain://ns/proj/kinds/*", "last_n_completed:5"
    )
    assert "fabric" in fetched.content
    assert len(server.requests) == 1  # landed on the loopback stub, not the proxy


def test_nonloopback_target_still_honors_http_proxy(fabric_server, monkeypatch):
    """Control (MFP-024 AC2): the bypass is loopback-ONLY. An external target
    still goes through the configured proxy — the request must land on the
    proxy LISTENER as an absolute-URI request naming the target host (proof
    the proxy path is exercised), and the proxied answer is returned.
    """
    force_dead_proxy_env(monkeypatch)
    proxy = fabric_server(lambda record, index: (200, {"ok": True, "via": "proxy"}))
    # A LIVE proxy listener for the http scheme. Both env-name cases must be
    # overridden: getproxies_environment() is last-write-wins across the env
    # iteration order, so a stale lowercase http_proxy would shadow ours.
    for name in ("HTTP_PROXY", "http_proxy"):
        monkeypatch.setenv(name, proxy.url)

    client = FabricHttpClient(base_url=UNROUTABLE_TARGET, api_key="test-key")
    assert client.get_binding("s-1") == {"ok": True, "via": "proxy"}
    # Absolute-URI request line on the proxy listener = the proxy path ran.
    assert proxy.requests[0]["path"].startswith(
        f"{UNROUTABLE_TARGET}/api/fabric/v1/binding"
    )


# ---------------------------------------------------------------------
# MFP-026: ::1 / localhost loopback URLs + HTTPS CONNECT tunnel control
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url_host", "bind_host"),
    [
        ("[::1]", "::1"),  # bracketed-IPv6 literal URL over a real ::1 socket
        ("localhost", "localhost"),  # loopback NAME, not a literal IP
    ],
    ids=["bracketed-ipv6", "localhost-name"],
)
def test_loopback_url_forms_bypass_dead_proxy_env(
    fabric_server, monkeypatch, url_host, bind_host
):
    """MFP-026 AC1: the loopback bypass covers the whole loopback HOST set,
    not just the 127.0.0.1 URL literal. A socket-level stub is bound on
    ``::1`` (real IPv6 loopback listener) and on ``localhost``; with
    HTTP_PROXY/HTTPS_PROXY/ALL_PROXY aimed at a dead proxy, the wire client
    against ``http://<url_host>:<port>/...`` must STILL reach the stub (its
    recorded request is the proof — a proxied route can only be refused by
    the dead proxy, never answered). A regression that drops ``::1`` (e.g.
    bracketed-IPv6 URL splitting) or ``localhost`` from the loopback set is
    exactly the defect this fails on.
    """
    force_dead_proxy_env(monkeypatch)
    server = fabric_server(ok_response, bind_host=bind_host)
    base_url = f"http://{url_host}:{server.port}"
    client = FabricHttpClient(base_url=base_url, api_key="test-key")
    client._sleep = lambda _seconds: None  # keep retry tests fast

    assert client.get_binding("s-1") == {"ok": True}
    assert client.apply_mounts("s-1", 1, idempotency_key="k") == {"ok": True}
    assert len(server.requests) == 2  # both verbs landed on the loopback stub


def test_https_base_url_nonloopback_honors_proxy_connect(fabric_server, monkeypatch):
    """MFP-026 AC2: an HTTPS base_url to a NON-loopback host must ride
    HTTPS_PROXY via CONNECT tunneling — never silently direct.

    Mechanism asserted: urllib's HTTPS proxy handling opens a socket to the
    LISTENER and issues a ``CONNECT <authority>`` line (verified against the
    live urllib proxy path); the plain-HTTP proxy stub records that CONNECT,
    so its absence proves a silent direct attempt. The tunnel then cannot
    complete TLS against the plain-HTTP stub, so the client also fails
    AGAINST the proxy (WireUnavailable) — never a silent direct delivery.
    The target is a name the client treats as non-loopback (``invalid`` TLD,
    never resolvable, so a direct attempt is impossible-by-design noise: if
    the bypass over-triggered, the direct connect fails on DNS and the
    proxy listener stays empty — which this test fails on).
    """
    force_dead_proxy_env(monkeypatch)
    proxy = fabric_server(lambda record, index: (200, {"ok": True, "via": "proxy"}))
    base_url = "https://nonexistent.invalid:443"
    for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(name, proxy.url)

    client = FabricHttpClient(base_url=base_url, api_key="test-key")
    client._sleep = lambda _seconds: None

    with pytest.raises(WireUnavailable):
        client.get_binding("s-1")  # the call fails against the proxy
    connects = [r for r in proxy.requests if r["method"] == "CONNECT"]
    assert connects, (
        "HTTPS_PROXY never received a CONNECT — the https base_url went "
        "silently DIRECT (bypass over-trigger?)"
    )
    # Authority-form request line naming the tunneled target on the listener.
    assert connects[0]["path"] == "nonexistent.invalid:443"
