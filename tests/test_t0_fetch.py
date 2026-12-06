"""MFP-004: T0 fetch of configured ``source: duckbrain`` slices.

The fetch seam is a read-only ``GET /api/memories`` call executed at
initialize (NOT prefetch), driven by the profile's ``engines.duckbrain_read``
mapping. Every failure mode — unreachable API, missing credential, auth
rejection, embedding 503 on a configured ``q``, unsupported URI/take shape,
empty result — is the SAME normal deterministic no-content state: the mount
row stays applied with an explicit detail, nothing raises, nothing retries,
prefetch stays wire-free and delivers only the ceiling-clipped tail, and the
system base is byte-stable (protocol doc sec 3 item 3 + acceptance a/e).

Hermeticity: the DuckBrain API is a local stdlib ``http.server`` stub that
records every request; the stub also answers POST/PUT/DELETE so any
accidental mutating verb would show up in the record (the tests assert the
method set is GET-only).
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, cast
from urllib.parse import parse_qs, urlsplit

import pytest

from memory_fabric import MemoryFabricProvider

from tests.conftest import (
    DEFAULT_CODING_YAML,
    SCOPED_TAGS,
    RecordingWireClient,
    write_profile,
)

# ---------------------------------------------------------------------------
# hermetic DuckBrain stand-in (stdlib only; records every request)
# ---------------------------------------------------------------------------


class _StubHTTPServer(ThreadingHTTPServer):
    """Same stdlib server, with the handler's ``stub`` target made explicit."""

    stub: "_StubDuckBrain"


class _StubHandler(BaseHTTPRequestHandler):
    def _record(self) -> None:  # noqa: ANN202 - http.server protocol method
        server = cast(_StubHTTPServer, self.server)
        stub = server.stub
        parsed = urlsplit(self.path)
        record = {
            "method": self.command,
            "path": parsed.path,
            "query": {k: v[0] for k, v in parse_qs(parsed.query).items()},
            "api_key": self.headers.get("x-api-key"),
        }
        stub.requests.append(record)
        handler = stub.responder
        status, payload = (
            handler(record) if handler else (200, {"items": [], "total": 0})
        )
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = _record
    do_POST = _record  # recorded + refused: the fetch seam must never mutate
    do_PUT = _record
    do_DELETE = _record

    def log_message(self, format: str, *args) -> None:
        pass


class _StubDuckBrain:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.responder: Callable[[dict], tuple[int, dict]] | None = None
        self._server = _StubHTTPServer(("127.0.0.1", 0), _StubHandler)
        self._server.daemon_threads = True
        self._server.stub = self
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        host_text = host.decode("utf-8", "strict") if isinstance(host, bytes) else host
        return f"http://{host_text}:{port}"

    def start(self) -> None:
        self._thread = threading.Thread(target=self._server.serve_forever)
        self._thread.daemon = True
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def items_payload(self, items: list[dict]) -> None:
        self.responder = lambda record: (200, {"items": items, "total": len(items)})


@pytest.fixture
def duck_server():
    stub = _StubDuckBrain()
    stub.start()
    try:
        yield stub
    finally:
        stub.stop()


@pytest.fixture(autouse=True)
def _clean_default_credential_env(monkeypatch):
    """Profile-controlled credential only: never let an ambient
    DUCKBRAIN_FABRIC_API_KEY leak a real backend into these tests."""
    monkeypatch.delenv("DUCKBRAIN_FABRIC_API_KEY", raising=False)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

# The shipped template already carries the duckbrain_read block (that IS the
# configured shape) — tests mutate ITS values, they never append a second
# block (PyYAML duplicate keys are last-wins and would silently shadow).
_READ_BLOCK_RE = re.compile(r"(  duckbrain_read:\n)((?:    .*\n)+)")


def _yaml_scalar(value) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise TypeError(f"unsupported test setting {value!r}")
    return str(value) if isinstance(value, int) else json.dumps(value)


def _profile_yaml(read_settings=None, *, mutate=None) -> str:
    """Shipped template with ``engines.duckbrain_read`` values overridden.

    The fetch-seam tests exercise ONE T0 rule (recent-5) so each expectation
    counts exactly one read; multi-rule coexistence is covered separately in
    tests/test_t0_initialize.py::test_every_t0_firing_rule_mounts_as_coexisting_slices.
    """
    text = DEFAULT_CODING_YAML.replace(
        "rules: [recent-5, prd-on-load]", "rules: [recent-5]"
    )
    if read_settings:
        replacement = "".join(
            f"    {key}: {_yaml_scalar(value)}\n"
            for key, value in read_settings.items()
        )
        text, count = _READ_BLOCK_RE.subn(
            lambda m: m.group(1) + replacement, text, count=1
        )
        assert count == 1, "template duckbrain_read block not found"
    if mutate is not None:
        text = mutate(text)
    assert text.count("duckbrain_read:") == 1
    return text


def _make_provider(tmp_path, yaml_text, *, session="sess-fetch", wire=None):
    root = write_profile(tmp_path, yaml_text)
    provider = MemoryFabricProvider(
        config_root=root, client=wire if wire is not None else RecordingWireClient()
    )
    provider.initialize(session, session_tags=dict(SCOPED_TAGS))
    return provider


def _record(
    key="proj-acme/task-9",
    domain="task",
    content="RECORD-BODY",
):
    return {
        "id": f"row-{key}",
        "key": key,
        "domain": domain,
        "content": content,
        "attributes": {},
        "timestamp": "2026-11-29T00:00:00Z",
    }


def _l2(provider):
    return next(
        m
        for m in provider.mount_entries
        if m.layer_id == "L2-project" and m.status == "applied"
    )


def _prefetch_body(pack: str) -> str:
    return pack.split(" :: ", 1)[1].splitlines()[0]


# ---------------------------------------------------------------------------
# happy path: reachable API populates the mount; prefetch stays wire-free
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ("coding", "review", "ops", "research"))
def test_every_shipped_profile_fetches_recent_content(
    tmp_path, monkeypatch, duck_server, name
):
    from memory_fabric.config import shipped_template_path

    duck_server.items_payload(
        [_record(content=json.dumps({"kind": "completed", "text": "PILOT-CONTENT"}))]
    )
    text = Path(shipped_template_path(name)).read_text(encoding="utf-8")
    text, count = _READ_BLOCK_RE.subn(
        lambda m: (
            m.group(1)
            + f"    base_url: {duck_server.url}\n"
            + "    api_key_env: MFP_TEST_READ_KEY\n"
        ),
        text,
        count=1,
    )
    assert count == 1
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    root = tmp_path / "profiles"
    root.mkdir()
    (root / f"{name}.yaml").write_text(text, encoding="utf-8")
    provider = MemoryFabricProvider(
        config_root=str(root), profile=name, client=RecordingWireClient()
    )
    provider.initialize(
        "pilot-test", session_tags=dict(SCOPED_TAGS, project="fabric-pilot")
    )
    recent = [
        m
        for m in provider.mount_entries
        if m.source_rule in {"recent-5", "recent-ops"} and m.status == "applied"
    ]
    assert recent and any(m.served_chars > 0 for m in recent)
    assert any(
        request["query"].get("namespace") == "fabric-pilot"
        and "domain" not in request["query"]
        for request in duck_server.requests
    )


def test_reachable_api_populates_t0_mount_and_prefetch_delivers_tail_only(
    tmp_path, monkeypatch, duck_server
):
    content = json.dumps({"kind": "completed", "text": "HEAD-MARKER " + "Y" * 5000})
    duck_server.items_payload([_record(content=content)])
    yaml_text = _profile_yaml(
        {
            "base_url": duck_server.url,
            "api_key_env": "MFP_TEST_READ_KEY",
            "timeout_ms": 2000,
            "max_records": 50,
        }
    )
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    wire = RecordingWireClient()
    provider = _make_provider(tmp_path, yaml_text, wire=wire)

    # exactly one GET /api/memories read, no mutating verb, right params
    read_requests = [r for r in duck_server.requests if r["path"] == "/api/memories"]
    assert len(read_requests) == 1
    request = read_requests[0]
    assert request["method"] == "GET"
    assert request["query"]["namespace"] == "proj-acme"
    assert request["query"]["limit"] == "50"  # capped widened window
    assert request["api_key"] == "mfp-test-key"
    assert {r["method"] for r in duck_server.requests} == {"GET"}

    entry = _l2(provider)
    assert entry.content == "[proj-acme/task-9] " + content
    assert entry.source_rule == "recent-5"
    assert "duckbrain read ok" in entry.detail
    assert provider.degraded_reason == ""  # not a degraded turn

    # system base is byte-stable across the content fetch
    base_before = provider.system_base
    pack = provider.prefetch("q")
    base_after = provider.system_prompt_block()
    assert base_before and base_after == base_before

    # L2 ceiling 1200 -> only the TAIL of the fetched content is delivered
    assert pack.startswith("<memory-fabric")
    body = _prefetch_body(pack)
    assert body == entry.content[-1200:]
    assert "HEAD-MARKER" not in pack

    # prefetch is wire-free: zero further HTTP requests, zero wire verbs
    requests_before = len(duck_server.requests)
    wire_before = list(wire.calls)
    assert provider.prefetch("q-2") == pack
    assert provider.prefetch("q-3", session_id="sess-fetch") == pack
    assert len(duck_server.requests) == requests_before
    assert wire.calls == wire_before


def test_receipt_pack_hash_reproduces_the_prefetch_pack(
    tmp_path, monkeypatch, duck_server
):
    duck_server.items_payload(
        [
            _record(
                content=json.dumps(
                    {"kind": "completed", "text": "PACK-PROOF " + "Z" * 300}
                )
            )
        ]
    )
    yaml_text = _profile_yaml(
        {"base_url": duck_server.url, "api_key_env": "MFP_TEST_READ_KEY"}
    )
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    wire = RecordingWireClient()
    provider = _make_provider(tmp_path, yaml_text, wire=wire)

    receipts = wire.calls_of("append_receipt")
    assert len(receipts) == 1
    receipt = receipts[0]["receipt"]
    assert receipt["trigger"] == "T0"
    pack = provider.prefetch("q")
    assert pack  # content-backed pack
    assert receipt["pack_hash"] == hashlib.sha256(pack.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# settings live on the profile (config change is effective next session)
# ---------------------------------------------------------------------------


def test_read_settings_come_from_the_profile_per_session(
    tmp_path, monkeypatch, duck_server
):
    monkeypatch.setenv("KEY_A", "key-a")
    monkeypatch.setenv("KEY_B", "key-b")
    root = write_profile(
        tmp_path,
        _profile_yaml(
            {
                "base_url": duck_server.url,
                "api_key_env": "KEY_A",
                "max_records": 2,  # take last_n_completed:5 clamps to 2
            }
        ),
    )

    provider_a = MemoryFabricProvider(config_root=root, client=RecordingWireClient())
    provider_a.initialize("sess-a", session_tags=dict(SCOPED_TAGS))
    assert len(duck_server.requests) == 1
    assert duck_server.requests[0]["query"]["limit"] == "2"
    assert duck_server.requests[0]["api_key"] == "key-a"

    # edit the SAME profile file on disk: the NEXT provider instance picks it
    # up with no code change (protocol doc sec 3 acceptance item e).
    (Path(root) / "coding.yaml").write_text(
        _profile_yaml(
            {
                "base_url": duck_server.url,
                "api_key_env": "KEY_B",
                "max_records": 4,
            }
        ),
        encoding="utf-8",
    )
    provider_b = MemoryFabricProvider(config_root=root, client=RecordingWireClient())
    provider_b.initialize("sess-b", session_tags=dict(SCOPED_TAGS))
    assert len(duck_server.requests) == 2
    assert duck_server.requests[1]["query"]["limit"] == "4"
    assert duck_server.requests[1]["api_key"] == "key-b"

    # instance A keeps ITS session's settings (multiplexing contract)
    assert duck_server.requests[0]["api_key"] == "key-a"


def test_take_n_bounds_the_read_when_smaller_than_max_records(
    tmp_path, monkeypatch, duck_server
):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    yaml_text = _profile_yaml(
        {
            "base_url": duck_server.url,
            "api_key_env": "MFP_TEST_READ_KEY",
            "max_records": 50,
        }
    )
    _make_provider(tmp_path, yaml_text, session="sess-clamp")
    assert duck_server.requests[0]["query"]["limit"] == "50"  # capped window


def test_kind_take_translates_to_the_domain_enum(tmp_path, monkeypatch, duck_server):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    duck_server.items_payload([_record(key="proj-acme/prd", domain="prd")])
    yaml_text = _profile_yaml(
        {"base_url": duck_server.url, "api_key_env": "MFP_TEST_READ_KEY"},
        mutate=lambda text: text.replace("rules: [recent-5]", "rules: [prd-on-load]"),
    )
    provider = _make_provider(tmp_path, yaml_text, session="sess-kind")
    request = duck_server.requests[0]
    assert request["query"]["domain"] == "prd"
    assert request["query"]["limit"] == "50"  # kind take: bounded by max_records
    entry = _l2(provider)
    assert entry.slice_name == "kind:prd"
    assert entry.content == "[proj-acme/prd] RECORD-BODY"


# ---------------------------------------------------------------------------
# failure contract: every degrade is deterministic, applied-with-detail
# ---------------------------------------------------------------------------


def test_unreachable_api_leaves_applied_row_with_detail(tmp_path, monkeypatch):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    yaml_text = _profile_yaml(
        {
            "base_url": "http://127.0.0.1:1",  # nothing listens here
            "api_key_env": "MFP_TEST_READ_KEY",
            "timeout_ms": 250,
        }
    )
    provider = _make_provider(tmp_path, yaml_text, session="sess-dead")

    entry = _l2(provider)
    assert entry.status == "applied"
    assert entry.content == ""
    assert "duckbrain read unavailable" in entry.detail
    assert provider.prefetch("q") == ""


@pytest.mark.parametrize(
    "bad_base_url",
    [
        "duckbrain.internal",
        "${DUCKBRAIN_URL}",
        "http://[::1",
        "http://127.0.0.1:3000/日本",
        "http://127.0.0.1:3000 x",
        "http://127.0.0.1:3000#frag",
    ],
)
def test_malformed_base_url_degrades_without_escaping_initialize(
    tmp_path, monkeypatch, bad_base_url
):
    """A malformed read URL is a normal no-content degrade, not a ValueError.

    The mount transaction already landed, so an escaping exception would leave
    a half-applied session with no T0 receipt and no surfaced reason.
    """
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    yaml_text = _profile_yaml(
        {"base_url": bad_base_url, "api_key_env": "MFP_TEST_READ_KEY"}
    )
    wire = RecordingWireClient()
    provider = _make_provider(tmp_path, yaml_text, session="sess-bad-url", wire=wire)

    entry = _l2(provider)
    assert entry.status == "applied"
    assert entry.content == ""
    assert "base_url" in entry.detail
    assert "MFP_TEST_READ_KEY" not in entry.detail
    assert len(wire.calls_of("append_receipt")) == 1  # T0 receipt still lands
    assert provider.system_prompt_block()  # initialize completed
    assert provider.prefetch("q") == ""


@pytest.mark.parametrize("bad_key", ["abc\r", "abc🔑", "abc\n"])
def test_invalid_credential_degrades_without_escaping_initialize(
    tmp_path, monkeypatch, duck_server, bad_key
):
    """A non-printable-ASCII key is a no-content degrade, never a raise."""
    monkeypatch.setenv("MFP_TEST_READ_KEY", bad_key)
    yaml_text = _profile_yaml(
        {"base_url": duck_server.url, "api_key_env": "MFP_TEST_READ_KEY"}
    )
    wire = RecordingWireClient()
    provider = _make_provider(tmp_path, yaml_text, session="sess-bad-key", wire=wire)

    entry = _l2(provider)
    assert entry.status == "applied"
    assert entry.content == ""
    assert "credential invalid" in entry.detail
    assert bad_key not in entry.detail  # the VALUE is never surfaced
    assert len(wire.calls_of("append_receipt")) == 1
    assert provider.system_prompt_block()
    assert duck_server.requests == []


def test_fetched_lone_surrogate_is_sanitized_and_receipt_still_lands(
    tmp_path, monkeypatch, duck_server
):
    """JSON can carry a lone surrogate; it must not crash the receipt hash."""
    surrogate = chr(0xD83D)  # truncated emoji half, not encodable as UTF-8
    duck_server.items_payload(
        [
            _record(
                content=json.dumps(
                    {"kind": "completed", "text": f"note {surrogate} end"},
                    ensure_ascii=False,
                )
            )
        ]
    )
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    yaml_text = _profile_yaml(
        {"base_url": duck_server.url, "api_key_env": "MFP_TEST_READ_KEY"}
    )
    wire = RecordingWireClient()
    provider = _make_provider(tmp_path, yaml_text, session="sess-surrogate", wire=wire)

    entry = _l2(provider)
    assert entry.status == "applied"
    assert surrogate not in entry.content  # deterministically replaced at the boundary
    assert "?" in entry.content
    assert len(wire.calls_of("append_receipt")) == 1
    assert provider.system_prompt_block()
    pack = provider.prefetch("q")
    assert pack  # valid UTF-8 text now


def test_profile_q_with_lone_surrogate_degrades_without_raising(
    tmp_path, monkeypatch, duck_server
):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    yaml_text = _profile_yaml(
        {
            "base_url": duck_server.url,
            "api_key_env": "MFP_TEST_READ_KEY",
            "q": chr(0xD800),
        }
    )
    wire = RecordingWireClient()
    provider = _make_provider(tmp_path, yaml_text, session="sess-bad-q", wire=wire)

    entry = _l2(provider)
    assert entry.status == "applied"
    assert entry.content == ""
    assert "URL is invalid" in entry.detail
    assert len(wire.calls_of("append_receipt")) == 1
    assert provider.system_prompt_block()
    assert duck_server.requests == []


def test_non_utf8_profile_degrades_to_unscoped_without_raising(tmp_path):
    root = tmp_path / "memory-fabric"
    root.mkdir()
    (root / "coding.yaml").write_bytes(b"profile: coding\n\xff\n")
    provider = MemoryFabricProvider(config_root=str(root), client=RecordingWireClient())

    provider.initialize("sess-bad-config", session_tags=dict(SCOPED_TAGS))

    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert "UTF-8" in provider.config_error
    assert provider.system_prompt_block() == ""
    assert provider.prefetch("q") == ""


def test_missing_credential_is_a_no_content_state_without_any_io(
    tmp_path, monkeypatch, no_network
):
    yaml_text = _profile_yaml({"api_key_env": "MFP_TEST_UNSET_KEY"})
    monkeypatch.delenv("MFP_TEST_UNSET_KEY", raising=False)
    provider = _make_provider(tmp_path, yaml_text, session="sess-nokey")

    entry = _l2(provider)
    assert entry.status == "applied"
    assert entry.content == ""
    assert "MFP_TEST_UNSET_KEY" in entry.detail  # the VAR is named, never a value
    assert provider.prefetch("q") == ""
    assert provider.system_prompt_block()  # scoped session stays intact


def test_auth_rejection_degrades_with_row_detail(tmp_path, monkeypatch, duck_server):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "s3cr3t-duck-value")
    duck_server.responder = lambda record: (
        401,
        {"error": "bad key", "code": "UNAUTHORIZED"},
    )
    yaml_text = _profile_yaml(
        {"base_url": duck_server.url, "api_key_env": "MFP_TEST_READ_KEY"}
    )
    provider = _make_provider(tmp_path, yaml_text, session="sess-401")

    entry = _l2(provider)
    assert entry.status == "applied"
    assert entry.content == ""
    assert "http 401" in entry.detail
    # the secret value never appears on any surfaced surface
    status = json.loads(provider.handle_tool_call(name="fabric_status"))
    assert "s3cr3t-duck-value" not in json.dumps(status)
    assert provider.prefetch("q") == ""
    assert len(duck_server.requests) == 1  # ONE attempt — no retry storm


def test_configured_q_with_embedding_503_is_the_same_normal_degrade(
    tmp_path, monkeypatch, duck_server
):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    duck_server.responder = lambda record: (
        503,
        {"error": "embeddings down", "code": "EMBEDDINGS_UNAVAILABLE"},
    )
    yaml_text = _profile_yaml(
        {
            "base_url": duck_server.url,
            "api_key_env": "MFP_TEST_READ_KEY",
            "q": "semantic needle",
        }
    )
    provider = _make_provider(tmp_path, yaml_text, session="sess-503")

    request = duck_server.requests[0]
    assert request["query"]["q"] == "semantic needle"
    entry = _l2(provider)
    assert entry.status == "applied"
    assert entry.content == ""
    assert "http 503" in entry.detail and "EMBEDDINGS_UNAVAILABLE" in entry.detail
    assert provider.prefetch("q") == ""
    assert len(duck_server.requests) == 1  # one attempt, no storm


def test_contains_setting_rides_the_deterministic_filter(
    tmp_path, monkeypatch, duck_server
):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    yaml_text = _profile_yaml(
        {
            "base_url": duck_server.url,
            "api_key_env": "MFP_TEST_READ_KEY",
            "contains": "checkpoint",
        }
    )
    _make_provider(tmp_path, yaml_text, session="sess-contains")
    assert duck_server.requests[0]["query"]["contains"] == "checkpoint"


def test_slow_api_hits_the_profile_timeout_and_degrades(
    tmp_path, monkeypatch, duck_server
):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")

    def slow_responder(record):
        time.sleep(0.8)
        return 200, {"items": [_record()], "total": 1}

    duck_server.responder = slow_responder
    yaml_text = _profile_yaml(
        {
            "base_url": duck_server.url,
            "api_key_env": "MFP_TEST_READ_KEY",
            "timeout_ms": 150,
        }
    )
    provider = _make_provider(tmp_path, yaml_text, session="sess-slow")

    entry = _l2(provider)
    assert entry.status == "applied"
    assert entry.content == ""
    assert "duckbrain read unavailable" in entry.detail
    assert provider.prefetch("q") == ""


def test_empty_result_is_an_explicit_no_content_state(
    tmp_path, monkeypatch, duck_server
):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    duck_server.items_payload([])
    yaml_text = _profile_yaml(
        {"base_url": duck_server.url, "api_key_env": "MFP_TEST_READ_KEY"}
    )
    provider = _make_provider(tmp_path, yaml_text, session="sess-empty")

    entry = _l2(provider)
    assert entry.status == "applied"
    assert entry.content == ""
    assert "kind-filtered empty" in entry.detail
    assert "window=0" in entry.detail
    assert provider.prefetch("q") == ""


def test_unsupported_uri_shape_is_typed_never_guessed(
    tmp_path, monkeypatch, duck_server
):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    yaml_text = _profile_yaml(
        {"base_url": duck_server.url, "api_key_env": "MFP_TEST_READ_KEY"},
        mutate=lambda text: text.replace(
            'uri: "duckbrain://ns/{project}/kinds/*"',
            'uri: "duckbrain://ns/{project}/records/*"',
        ),
    )
    provider = _make_provider(tmp_path, yaml_text, session="sess-uri")

    assert duck_server.requests == []  # no fetch attempted
    entry = _l2(provider)
    assert entry.status == "applied"
    assert "unsupported duckbrain uri shape" in entry.detail
    assert provider.prefetch("q") == ""


def test_unsupported_take_form_is_typed_never_guessed(
    tmp_path, monkeypatch, duck_server
):
    monkeypatch.setenv("MFP_TEST_READ_KEY", "mfp-test-key")
    yaml_text = _profile_yaml(
        {"base_url": duck_server.url, "api_key_env": "MFP_TEST_READ_KEY"},
        mutate=lambda text: text.replace('take: "last_n_completed:5"', "take: whole"),
    )
    provider = _make_provider(tmp_path, yaml_text, session="sess-take")

    assert duck_server.requests == []
    entry = _l2(provider)
    assert entry.status == "applied"
    assert "unsupported take" in entry.detail
    assert provider.prefetch("q") == ""


def test_receipt_pack_hash_covers_the_empty_pack_when_degraded(tmp_path, monkeypatch):
    """No credential -> no content -> the T0 receipt honestly hashes the ''
    pack it would deliver (never a fabricated hash)."""
    yaml_text = _profile_yaml(
        {
            "api_key_env": "MFP_TEST_UNSET_KEY",
            "base_url": "http://127.0.0.1:1",
        }
    )
    monkeypatch.delenv("MFP_TEST_UNSET_KEY", raising=False)
    wire = RecordingWireClient()
    provider = _make_provider(tmp_path, yaml_text, session="sess-emptyhash", wire=wire)

    receipt = wire.calls_of("append_receipt")[0]["receipt"]
    assert receipt["pack_hash"] == hashlib.sha256(b"").hexdigest()
    assert provider.prefetch("q") == ""
