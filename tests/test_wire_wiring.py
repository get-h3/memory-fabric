"""MFP-014: controller wiring — the provider builds the LIVE wire client.

With NO injected client, ``initialize()`` resolves
``engines.duckbrain_wire`` from the loaded profile: credential env present
-> the real ``/api/fabric/v1`` client serves every verb (asserted by
WIRING — recorded calls on the patched client class — never by network);
credential unset/empty/invalid -> the fail-closed stub is kept and a
deterministic degrade reason naming the ENV VAR NAME is surfaced; a
malformed block follows the existing fail-closed unscoped config path; an
explicitly injected client is never replaced; unscoped sessions still
perform ZERO provider I/O.
"""

from __future__ import annotations

import json

import pytest

from tests.conftest import (
    DEFAULT_CODING_YAML,
    SCOPED_TAGS,
    RecordingWireClient,
    write_profile,
)
from memory_fabric import FabricHttpClient, FabricWireClient, MemoryFabricProvider
from memory_fabric.client import DuckBrainReadClient, DuckBrainReadError

CREDENTIAL_ENV = "DUCKBRAIN_FABRIC_API_KEY"  # the shipped template's var
TEST_KEY = "mfp-wiring-test-key"


@pytest.fixture
def recorded_wire(monkeypatch):
    """Record every verb the REAL client class would issue — wiring proof,
    not network (the suite's audit hook forbids any socket)."""

    calls = []

    def _record(verb, returns):
        def _impl(self, *args, **kwargs):
            calls.append((verb, kwargs))
            if verb == "get_binding":
                return None  # 404 = unbound (the normal state)
            return returns

        return _impl

    monkeypatch.setattr(FabricHttpClient, "get_binding", _record("get_binding", None))
    monkeypatch.setattr(
        FabricHttpClient,
        "apply_mounts",
        _record("apply_mounts", {"ok": True, "verb": "apply_mounts"}),
    )
    monkeypatch.setattr(
        FabricHttpClient,
        "append_receipt",
        _record("append_receipt", {"ok": True, "verb": "append_receipt"}),
    )
    monkeypatch.setattr(
        FabricHttpClient,
        "validate_record",
        _record("validate_record", {"ok": True, "verb": "validate_record"}),
    )
    return calls


@pytest.fixture(autouse=True)
def _stub_read_seam(monkeypatch):
    """The read seam shares the credential env var, so a scoped T0 on the
    shipped template would fetch GET /api/memories. Stub it at the client
    boundary so the wiring tests stay focused and socket-free."""

    def _raise(self, uri, take):
        raise DuckBrainReadError("hermetic wiring test: read seam stubbed")

    monkeypatch.setattr(DuckBrainReadClient, "fetch_slice", _raise)


def _provider(tmp_path, yaml_text=None, **kwargs):
    root = write_profile(tmp_path, yaml_text or DEFAULT_CODING_YAML)
    return MemoryFabricProvider(config_root=root, **kwargs)


# ---------------------------------------------------------------------------
# env present -> the real client serves every verb
# ---------------------------------------------------------------------------


def test_env_present_builds_the_real_client_and_serves_the_t0_verbs(
    tmp_path, monkeypatch, recorded_wire, no_network
):
    monkeypatch.setenv(CREDENTIAL_ENV, TEST_KEY)
    provider = _provider(tmp_path)
    provider.initialize("sess-wire", session_tags=dict(SCOPED_TAGS))

    # the real client was built from the shipped template's defaults
    assert isinstance(provider._client, FabricHttpClient)
    assert provider._client._base_url == "http://127.0.0.1:3000"
    assert provider.wire_client_reason == ""

    verbs = [verb for verb, _kwargs in recorded_wire]
    assert verbs == ["get_binding", "apply_mounts", "append_receipt"]
    mounts_calls = [kw for v, kw in recorded_wire if v == "apply_mounts"]
    assert mounts_calls[0]["turn"] == 0
    assert mounts_calls[0]["trigger"] == "T0"
    assert no_network.hits == []

    # built ONCE per session — never rebuilt per verb
    client_obj = provider._client
    provider.prefetch("q")
    provider.sync_turn()
    provider.handle_tool_call(name="fabric_status")
    assert provider._client is client_obj


# ---------------------------------------------------------------------------
# credential unset/invalid -> stub kept + env-name-only degrade reason
# ---------------------------------------------------------------------------


def test_env_missing_keeps_the_stub_and_names_the_env_var(tmp_path, no_network):
    provider = _provider(tmp_path)
    provider.initialize("sess-stub", session_tags=dict(SCOPED_TAGS))

    grade = provider.session_grade
    assert grade is not None and grade.scoped is True
    assert type(provider._client) is FabricWireClient
    reason = provider.wire_client_reason
    assert CREDENTIAL_ENV in reason
    assert "fail-closed" in reason
    # the degrade is NOT an identity failure: the session is still scoped,
    # the turn just stays deterministic (stub raises -> degraded reason)
    assert grade.scoped is True
    assert "wire client stub" in provider.degraded_reason
    assert provider.stats()["wire_client_reason"] == reason
    status = json.loads(provider.handle_tool_call(name="fabric_status"))
    assert status["wire_client_reason"] == reason
    assert no_network.hits == []


def test_invalid_credential_degrades_with_the_env_name_only(
    tmp_path, monkeypatch, no_network
):
    monkeypatch.setenv(CREDENTIAL_ENV, "bad\x01key")
    provider = _provider(tmp_path)
    provider.initialize("sess-badkey", session_tags=dict(SCOPED_TAGS))

    assert type(provider._client) is FabricWireClient
    reason = provider.wire_client_reason
    assert CREDENTIAL_ENV in reason
    assert "\x01" not in reason  # the value never leaks into the reason
    assert no_network.hits == []


# ---------------------------------------------------------------------------
# injected client is never replaced
# ---------------------------------------------------------------------------


def test_injected_client_is_never_replaced(tmp_path, monkeypatch):
    monkeypatch.setenv(CREDENTIAL_ENV, TEST_KEY)
    client = RecordingWireClient()
    provider = _provider(tmp_path, client=client)
    provider.initialize("sess-injected", session_tags=dict(SCOPED_TAGS))

    assert provider._client is client
    assert provider.wire_client_reason == ""
    assert "get_binding" in client.verbs()
    assert "apply_mounts" in client.verbs()


# ---------------------------------------------------------------------------
# malformed wire config -> the existing fail-closed unscoped path
# ---------------------------------------------------------------------------


def test_malformed_wire_block_follows_the_fail_closed_unscoped_path(
    tmp_path, recorded_wire, no_network
):
    yaml_text = DEFAULT_CODING_YAML.replace(
        "    max_attempts: 3", "    max_attempts: 3\n    bogus_key: 1"
    )
    assert "bogus_key" in yaml_text  # premise: the mutation landed
    provider = _provider(tmp_path, yaml_text)
    provider.initialize("sess-badwire", session_tags=dict(SCOPED_TAGS))

    assert provider.session_grade is not None
    assert provider.session_grade.scoped is False
    assert "no usable profile config" in provider.session_grade.reason
    assert "bogus_key" in provider.config_error
    assert provider.mount_entries == ()
    assert type(provider._client) is FabricWireClient  # stub untouched
    assert recorded_wire == []  # zero provider I/O on the config-error path
    assert no_network.hits == []


# ---------------------------------------------------------------------------
# unscoped sessions: real client built, ZERO provider I/O
# ---------------------------------------------------------------------------


def test_unscoped_session_with_env_set_performs_zero_provider_io(
    tmp_path, monkeypatch, recorded_wire, no_network
):
    monkeypatch.setenv(CREDENTIAL_ENV, TEST_KEY)
    provider = _provider(tmp_path)
    provider.initialize("sess-unscoped")  # no tags: fail-closed

    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert isinstance(provider._client, FabricHttpClient)  # built, then unused
    assert recorded_wire == []

    result = json.loads(provider.handle_tool_call(name="fabric_write", content="x"))
    assert result["status"] == "quarantined"
    assert recorded_wire == []  # quarantined writes never reach the wire
    assert no_network.hits == []
