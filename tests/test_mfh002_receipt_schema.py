"""MFH-002 falsifier battery: the plugin's receipt/mount schema vs the LIVE server.

Every rule encoded here was measured live on DuckBrain :3000 on 2026-11-30
(``docs/evidence/MFH-002/schema-drift-live.md``): the mirror server below
replays the daemon's REAL refusal envelopes — a missing ``evicted``/``
engine_calls`` array is a named 400 ``VALIDATION_ERROR``; a ``mounts[]`` entry
carrying the server-owned ``token_cost_chars`` is a named 422 ``SCHEMA`` — and
the plugin's REAL ``FabricHttpClient``/``MemoryFabricProvider`` are driven over
loopback HTTP against it (no stubs, no echoed strings).

RED legs prove the mirror refuses the drift shapes (the payloads a drifted
client would emit); GREEN legs prove the plugin's real wire paths never emit
them.
"""

from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from memory_fabric import FabricHttpClient, MemoryFabricProvider
from memory_fabric.client import FabricRefused
from memory_fabric.config import shipped_template_path

from tests.conftest import SCOPED_TAGS, write_profile

# ---------------------------------------------------------------------------
# live-contract mirror server (measured 2026-11-30; see the evidence doc)
# ---------------------------------------------------------------------------

RECEIPT_TRIGGERS = frozenset({"T0", "T1", "T2", "T3", "T5", "T7"})
RECEIPT_ENGINES = frozenset({"jev", "llm"})
RECEIPT_RECORDED_AT = "2026-11-30T19:39:22.431Z"

VALIDATION_ERROR = "VALIDATION_ERROR"
SCHEMA_ERROR = "SCHEMA"


def validate_receipt(body):
    """Mirror the daemon's receipt schema (live refusal texts verbatim)."""
    if not isinstance(body, dict):
        return 400, {
            "error": "receipt: Invalid input: expected object",
            "code": VALIDATION_ERROR,
        }
    session_id = body.get("session_id")
    if not isinstance(session_id, str) or len(session_id) < 1:
        return 400, {
            "error": "session_id: Too small: expected string to have >=1 characters",
            "code": VALIDATION_ERROR,
        }
    turn = body.get("turn")
    if not isinstance(turn, int) or isinstance(turn, bool) or turn < 0:
        return 400, {
            "error": "turn: Too small: expected number to be >=0",
            "code": VALIDATION_ERROR,
        }
    if body.get("trigger") not in RECEIPT_TRIGGERS:
        return 400, {
            "error": (
                'trigger: Invalid option: expected one of "T0"|"T1"|"T2"|"T3"|"T5"|"T7"'
            ),
            "code": VALIDATION_ERROR,
        }
    for array_key in ("mounted", "evicted", "engine_calls"):
        if not isinstance(body.get(array_key), list):
            return 400, {
                "error": (
                    f"{array_key}: Invalid input: expected array, received undefined"
                ),
                "code": VALIDATION_ERROR,
            }
    for index, call in enumerate(body["engine_calls"]):
        if isinstance(call, dict) and call.get("engine") not in RECEIPT_ENGINES:
            return 400, {
                "error": (
                    f"engine_calls.{index}.engine: Invalid option: "
                    'expected one of "jev"|"llm"'
                ),
                "code": VALIDATION_ERROR,
            }
    return (
        201,
        {
            "status": "recorded",
            "receipt_key": hashlib.sha256(f"{session_id}|{turn}".encode()).hexdigest(),
            "observation_hash": hashlib.sha256(
                json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            "stored_at": RECEIPT_RECORDED_AT,
        },
    )


def validate_mounts(body):
    """Mirror the daemon's mounts schema (live refusal text verbatim)."""
    if isinstance(body, dict):
        for index, entry in enumerate(body.get("mounts") or []):
            if isinstance(entry, dict) and "token_cost_chars" in entry:
                return 422, {
                    "error": (
                        f"mounts[{index}].token_cost_chars is server-owned: "
                        "send delta_chars (the server applies the arithmetic)"
                    ),
                    "code": SCHEMA_ERROR,
                }
    mounts = len(body.get("mounts") or []) if isinstance(body, dict) else 0
    return (
        200,
        {
            "applied": mounts,
            "rejected": [],
            "table_version": 1,
            "project_ns": body.get("project_ns", "") if isinstance(body, dict) else "",
            "table": "fabric_mounts",
            "unmounted": 0,
            "resliced": 0,
        },
    )


class LiveContractMirror:
    """Loopback HTTP server speaking the schema measured on the live daemon."""

    def __init__(self):
        self._requests = []
        self._lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # keep pytest output clean
                pass

            def _handle(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    body = json.loads(raw.decode("utf-8")) if raw else {}
                except ValueError:
                    body = {}
                with outer._lock:
                    outer._requests.append(
                        {"method": self.command, "path": self.path, "body": body}
                    )
                if self.path.startswith("/api/fabric/v1/receipts"):
                    status, payload = validate_receipt(body)
                elif self.path.startswith("/api/fabric/v1/mounts"):
                    status, payload = validate_mounts(body)
                elif self.path.startswith("/api/fabric/v1/binding"):
                    status, payload = (200, {"project": "proj-acme"})
                else:
                    status, payload = (
                        404,
                        {"error": "no route", "code": "ROUTE_NOT_FOUND"},
                    )
                data = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = _handle
            do_POST = _handle

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    def requests_to(self, suffix: str) -> list[dict]:
        with self._lock:
            return [
                r
                for r in self._requests
                if r["path"].startswith(f"/api/fabric/v1/{suffix}")
            ]

    @property
    def all_bodies(self) -> str:
        with self._lock:
            return "".join(json.dumps(r["body"]) for r in self._requests)

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)


@pytest.fixture
def mirror():
    server = LiveContractMirror()
    yield server
    server.close()


def make_client(server, **overrides):
    kwargs = {"base_url": server.url, "api_key": "test-key"}
    kwargs.update(overrides)
    client = FabricHttpClient(**kwargs)
    client._sleep = lambda _seconds: None  # keep retry tests fast
    return client


def mount_entry(**overrides):
    entry = {
        "uri": "duckbrain://ns/proj-acme/kinds/*",
        "slice": "task-packet",
        "pinned": False,
        "source_rule": "recent-5",
        "delta_chars": 0,
    }
    entry.update(overrides)
    return entry


def receipt_payload(**overrides):
    body = {
        "session_id": "mfh-002-probe-a",
        "turn": 1,
        "trigger": "T0",
        "mounted": [],
        "evicted": [],
        "engine_calls": [],
        "hold_ms": 0,
    }
    body.update(overrides)
    return body


def make_provider_on(mirror, tmp_path):
    """Scoped provider whose real client talks to the loopback mirror."""
    config_root = write_profile(tmp_path)
    return MemoryFabricProvider(
        config_root=config_root,
        client=make_client(mirror),
    )


# ---------------------------------------------------------------------------
# RED arms: the mirror refuses the drift shapes with the named live codes
# (hand-formed DRIFT payloads, sent through the REAL FabricHttpClient)
# ---------------------------------------------------------------------------


def test_mirror_refuses_receipt_missing_evicted_with_the_named_code(mirror):
    client = make_client(mirror)
    with pytest.raises(FabricRefused) as excinfo:
        client.append_receipt(receipt_payload(evicted=None))
    assert excinfo.value.status == 400
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "evicted: Invalid input: expected array" in str(excinfo.value)


def test_mirror_refuses_receipt_missing_engine_calls_with_the_named_code(mirror):
    client = make_client(mirror)
    with pytest.raises(FabricRefused) as excinfo:
        client.append_receipt(receipt_payload(engine_calls=None))
    assert excinfo.value.status == 400
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "engine_calls: Invalid input: expected array" in str(excinfo.value)


def test_mirror_refuses_client_owned_token_cost_chars_with_the_named_code(mirror):
    client = make_client(mirror)
    drift = [mount_entry(token_cost_chars=120)]
    with pytest.raises(FabricRefused) as excinfo:
        client.apply_mounts(
            session_id="mfh-002-probe-a",
            turn=1,
            project_ns="proj-acme",
            mounts=drift,
            unmounts=[],
            reslices=[],
            idempotency_key="mfh002-drift",
        )
    assert excinfo.value.status == 422
    assert excinfo.value.code == "SCHEMA"
    text = str(excinfo.value)
    assert "mounts[0].token_cost_chars is server-owned" in text
    assert "send delta_chars" in text


def test_valid_shapes_pass_the_mirror_and_mint_deterministic_receipt_keys(mirror):
    client = make_client(mirror)
    recorded = client.apply_mounts(
        session_id="mfh-002-probe-a",
        turn=2,
        project_ns="proj-acme",
        mounts=[mount_entry()],
        unmounts=[],
        reslices=[],
        idempotency_key="mfh002-ok",
    )
    assert recorded["applied"] == 1
    assert recorded["table"] == "fabric_mounts"

    receipt = client.append_receipt(receipt_payload(turn=2))
    assert receipt["status"] == "recorded"
    assert receipt["receipt_key"] == hashlib.sha256(b"mfh-002-probe-a|2").hexdigest()
    assert receipt["observation_hash"]


# ---------------------------------------------------------------------------
# GREEN arm: the plugin's REAL wire path never emits the drift shapes
# ---------------------------------------------------------------------------


def test_scoped_t0_mounts_carry_delta_chars_and_receipt_has_required_arrays(
    mirror, tmp_path
):
    """Both falsifiers against the unmodified plugin:

    (a) every ``mounts[]`` entry on the wire carries a signed ``delta_chars``
        and NO ``token_cost_chars`` anywhere in the T0 transaction;
    (b) the T0 receipt body carries ``evicted`` and ``engine_calls`` as
        PRESENT arrays (empty lists here) — the exact shape whose ABSENCE the
        live daemon answers 400 VALIDATION_ERROR.
    """
    assert shipped_template_path("coding"), "import sanity"
    provider = make_provider_on(mirror, tmp_path)
    provider.initialize("mfh-002-live-shape", session_tags=dict(SCOPED_TAGS))

    mount_calls = mirror.requests_to("mounts")
    assert mount_calls, "a scoped session must mount over the real wire"
    for call in mount_calls:
        body = call["body"]
        assert isinstance(body.get("session_id"), str) and body["session_id"]
        assert body.get("project_ns"), "grant gate needs the graded project ns"
        entries = body.get("mounts", [])
        assert entries, "this profile mounts at least one layer"
        for entry in entries:
            assert isinstance(entry["delta_chars"], int), (
                "every mutating touch carries the SIGNED delta (server-owned "
                "arithmetic), never the absolute token_cost_chars"
            )
            assert "token_cost_chars" not in entry
        for unmount_delta in body.get("unmount_deltas", []) or []:
            assert "token_cost_chars" not in unmount_delta

    receipt_bodies = [c["body"] for c in mirror.requests_to("receipts")]
    assert receipt_bodies, "the T0 receipt must land over the real wire"
    t0_receipt = receipt_bodies[0]
    assert t0_receipt["trigger"] == "T0"
    assert isinstance(t0_receipt["evicted"], list)
    assert t0_receipt["evicted"] == []
    assert isinstance(t0_receipt["engine_calls"], list)
    assert t0_receipt["engine_calls"] == []
    assert t0_receipt["mounted"] == [
        entry["uri"] for call in mount_calls for entry in call["body"].get("mounts", [])
    ]
    assert t0_receipt["pack_hash"], "the receipt reproduces the pack"


def test_no_plugin_wire_payload_ever_carries_token_cost_chars(mirror, tmp_path):
    """The absolute budget never rides ANY body the plugin emits — T0, the
    per-turn touch and the receipt envelope included."""
    provider = make_provider_on(mirror, tmp_path)
    provider.initialize("mfh-002-no-abs", session_tags=dict(SCOPED_TAGS))
    if provider.mount_entries:
        provider.prefetch("warm query")
        provider.sync_turn("user", "assistant")
    corpus = mirror.all_bodies
    assert '"token_cost_chars"' not in corpus, (
        "the server-owned absolute budget must never appear on the plugin's wire"
    )
    assert '"delta_chars"' in corpus, "signed deltas are the accepted shape"

    receipts = [
        c["body"]
        for c in mirror.requests_to("receipts")
        if c["body"].get("trigger") != "T0"
    ]
    for receipt in receipts:
        assert isinstance(receipt.get("evicted"), list), (
            "later-trigger receipts keep the required arrays present"
        )
        assert isinstance(receipt.get("engine_calls"), list)
