"""MFP-014: the wire-client factory resolves ``engines.duckbrain_wire``.

Closed set: unknown keys or malformed values (bool-as-int, wrong type,
non-positive integer) are typed :class:`WireFactoryError` failures — never
guessed, never partially defaulted. A missing block resolves to the
documented defaults. ``build_wire_client`` returns the REAL
``FabricHttpClient`` when the credential env var is present and printable
ASCII, and ``None`` — the deterministic stub-degrade signal — when it is
unset/empty/invalid. The secret VALUE never appears in any raised error
text, and construction performs no I/O (asserted against the audit hook).
"""

from __future__ import annotations

import pytest

from memory_fabric import FabricHttpClient
from memory_fabric.wire_factory import (
    DEFAULT_WIRE_API_KEY_ENV,
    DEFAULT_WIRE_BASE_URL,
    DEFAULT_WIRE_MAX_ATTEMPTS,
    DEFAULT_WIRE_TIMEOUT_MS,
    WireFactoryError,
    build_wire_client,
    resolve_wire_settings,
)

SECRET = "mfp-test-fabric-key-1"


# ---------------------------------------------------------------------------
# closed-set enforcement
# ---------------------------------------------------------------------------


def test_unknown_key_is_a_typed_failure():
    with pytest.raises(WireFactoryError) as excinfo:
        resolve_wire_settings(
            {"duckbrain_wire": {"base_url": "http://h:1", "bogus_timeout": 9}}
        )
    assert "bogus_timeout" in str(excinfo.value)
    assert "closed set" in str(excinfo.value)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("timeout_ms", True),  # bool-as-int is NEVER an int here
        ("timeout_ms", False),
        ("timeout_ms", "4000"),
        ("timeout_ms", 0),
        ("timeout_ms", -1),
        ("timeout_ms", 4.0),
        ("max_attempts", True),
        ("max_attempts", "3"),
        ("max_attempts", 0),
        ("max_attempts", -3),
    ],
)
def test_malformed_integer_settings_are_typed_failures(key, value):
    with pytest.raises(WireFactoryError) as excinfo:
        resolve_wire_settings({"duckbrain_wire": {key: value}})
    assert f"engines.duckbrain_wire.{key}" in str(excinfo.value)


@pytest.mark.parametrize(
    ("key", "value"),
    [("base_url", 1234), ("base_url", ["http://h"]), ("api_key_env", ["VAR"])],
)
def test_wrong_typed_string_settings_are_typed_failures(key, value):
    with pytest.raises(WireFactoryError) as excinfo:
        resolve_wire_settings({"duckbrain_wire": {key: value}})
    assert f"engines.duckbrain_wire.{key}" in str(excinfo.value)


@pytest.mark.parametrize(
    "base_url",
    [
        "",
        "   ",  # strips to empty
        "duckbrain.local:3000",  # no scheme: never guessed
        "ftp://duckbrain.local",  # not http(s)
        "/api/fabric/v1",  # relative
        "http://h:3000#frag",  # fragment
        "http://du ck:3000",  # whitespace
        "http://h:3000/kéy",  # non-ascii
        "http://[::1",  # unparseable URL (urlsplit ValueError)
    ],
)
def test_invalid_base_urls_are_typed_failures(base_url):
    with pytest.raises(WireFactoryError) as excinfo:
        resolve_wire_settings({"duckbrain_wire": {"base_url": base_url}})
    assert "engines.duckbrain_wire.base_url" in str(excinfo.value)


def test_non_mapping_block_is_a_typed_failure():
    with pytest.raises(WireFactoryError) as excinfo:
        resolve_wire_settings({"duckbrain_wire": "http://127.0.0.1:3000"})
    assert "must be a mapping" in str(excinfo.value)


def test_raised_errors_never_carry_the_secret_value(monkeypatch):
    monkeypatch.setenv(DEFAULT_WIRE_API_KEY_ENV, SECRET)
    with pytest.raises(WireFactoryError) as excinfo:
        build_wire_client({"duckbrain_wire": {"bogus": 1}}, {})
    assert SECRET not in str(excinfo.value)
    assert SECRET not in repr(excinfo.value)


# ---------------------------------------------------------------------------
# default resolution (a profile need not repeat the defaults)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "engines",
    [None, {}, {"other_engine": "x"}, {"duckbrain_wire": None}, {"duckbrain_wire": {}}],
)
def test_missing_block_resolves_to_the_documented_defaults(engines):
    settings = resolve_wire_settings(engines)
    assert settings.base_url == DEFAULT_WIRE_BASE_URL
    assert settings.api_key_env == DEFAULT_WIRE_API_KEY_ENV
    assert settings.timeout_ms == DEFAULT_WIRE_TIMEOUT_MS
    assert settings.max_attempts == DEFAULT_WIRE_MAX_ATTEMPTS


def test_partial_block_overrides_only_what_it_names():
    settings = resolve_wire_settings({"duckbrain_wire": {"timeout_ms": 8000}})
    assert settings.timeout_ms == 8000
    assert settings.base_url == DEFAULT_WIRE_BASE_URL
    assert settings.api_key_env == DEFAULT_WIRE_API_KEY_ENV
    assert settings.max_attempts == DEFAULT_WIRE_MAX_ATTEMPTS


# ---------------------------------------------------------------------------
# credential resolution -> real client or the deterministic None degrade
# ---------------------------------------------------------------------------


def test_env_present_builds_the_real_client(monkeypatch):
    monkeypatch.setenv(DEFAULT_WIRE_API_KEY_ENV, SECRET)
    client = build_wire_client({})
    assert isinstance(client, FabricHttpClient)
    # wiring, not network: the resolved settings landed on the client
    assert client._base_url == DEFAULT_WIRE_BASE_URL
    assert client._timeout == pytest.approx(DEFAULT_WIRE_TIMEOUT_MS / 1000.0)
    assert client._max_attempts == DEFAULT_WIRE_MAX_ATTEMPTS
    assert client._api_key == SECRET


def test_block_values_are_wired_onto_the_client():
    block = {
        "base_url": "http://127.0.0.1:9999/",
        "timeout_ms": 8000,
        "max_attempts": 5,
    }
    client = build_wire_client(
        {"duckbrain_wire": block}, {DEFAULT_WIRE_API_KEY_ENV: SECRET}
    )
    assert isinstance(client, FabricHttpClient)
    assert client._base_url == "http://127.0.0.1:9999"  # trailing slash stripped
    assert client._timeout == pytest.approx(8.0)
    assert client._max_attempts == 5


@pytest.mark.parametrize(
    "credential",
    [None, "", "   ", "bad\x01key", "bad\x7fkey", "clé-non-ascii"],
)
def test_unset_empty_or_invalid_credential_returns_none(credential, monkeypatch):
    if credential is not None:
        monkeypatch.setenv(DEFAULT_WIRE_API_KEY_ENV, credential)
    assert build_wire_client({}, {}) is None


def test_custom_api_key_env_is_honored_and_default_var_is_not_consulted():
    block = {"api_key_env": "MFP_TEST_WIRE_KEY"}
    client = build_wire_client({"duckbrain_wire": block}, {"MFP_TEST_WIRE_KEY": SECRET})
    assert isinstance(client, FabricHttpClient)
    # the profile names the env var; the default one is never probed instead
    assert (
        build_wire_client({"duckbrain_wire": block}, {DEFAULT_WIRE_API_KEY_ENV: SECRET})
        is None
    )


# ---------------------------------------------------------------------------
# construction performs NO I/O
# ---------------------------------------------------------------------------


def test_construction_is_network_free(no_network, monkeypatch):
    monkeypatch.setenv(DEFAULT_WIRE_API_KEY_ENV, SECRET)
    settings = resolve_wire_settings({})
    assert settings.api_key_env == DEFAULT_WIRE_API_KEY_ENV
    for _ in range(2):
        client = build_wire_client({})
        assert isinstance(client, FabricHttpClient)
    assert no_network.hits == []
