"""Wire-client factory: build the LIVE ``/api/fabric/v1`` client (MFP-014).

Before this module the controller hardwired ``client_stub.FabricWireClient``
as the production wire client, so every live session degraded to
deterministic-only even with a valid credential. This factory closes that
gap: it resolves ``engines.duckbrain_wire`` from the LOADED profile config
(the closed-set, fail-closed way ``resolve_duckbrain_read_settings`` treats
``engines.duckbrain_read``) and builds ``client.FabricHttpClient`` from it.

Resolution rules (fail-closed, one effective value per key):

- ``engines.duckbrain_wire`` missing entirely = the documented defaults (a
  profile need not repeat them);
- an UNKNOWN key or a malformed value (bool-as-int, wrong type, non-positive
  integer) is a typed :class:`WireFactoryError` — never guessed, never
  partially defaulted;
- ``base_url`` must be an absolute plain-ASCII http(s) URL without
  whitespace or a fragment (mirrors the read-settings checks);
- the credential is read from the ENV VAR NAMED by ``api_key_env`` (default
  ``DUCKBRAIN_FABRIC_API_KEY``). Present and printable ASCII -> the real
  client; unset / empty / invalid -> ``build_wire_client`` returns ``None``,
  which is the deterministic stub-degrade signal for the controller. The
  secret VALUE is never logged, never stringified into an error, and is
  stored only inside the client (fail-closed law).

Construction performs NO I/O: ``FabricHttpClient`` opens nothing until a
verb is called, and this module only reads the passed mapping/environ.
"""

from __future__ import annotations

import os
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .client import FabricHttpClient

DEFAULT_WIRE_BASE_URL = "http://127.0.0.1:3000"
DEFAULT_WIRE_API_KEY_ENV = "DUCKBRAIN_FABRIC_API_KEY"
DEFAULT_WIRE_TIMEOUT_MS = 4000
DEFAULT_WIRE_MAX_ATTEMPTS = 3

# Closed set of profile settings this factory understands
# (``engines.duckbrain_wire`` mapping). An unknown key is a typed failure —
# a silently dropped typo'd credential/timeout key would look exactly like a
# working live client.
_WIRE_SETTING_KEYS = frozenset(
    {"base_url", "api_key_env", "timeout_ms", "max_attempts"}
)


class WireFactoryError(Exception):
    """The profile's ``engines.duckbrain_wire`` mapping is unusable.

    Raised for an unknown setting key, a malformed value (a bool where an
    integer is required, a non-integer, a value below 1, a non-mapping
    block) or a ``base_url`` that is not a plain absolute http(s) URL. The
    controller turns this into the SAME fail-closed unscoped path as a
    broken profile file — never a crash, never a guessed default. Error
    text names config keys and the credential ENV VAR NAME, never a secret
    value.
    """


@dataclass(frozen=True)
class WireSettings:
    """Resolved ``engines.duckbrain_wire`` profile settings for one session.

    Deliberately carries NO credential: the api key is resolved from the
    environment at build time and lives only inside the client, so a
    settings object can never leak the secret into logs, receipts or error
    strings (fail-closed law).
    """

    base_url: str
    api_key_env: str
    timeout_ms: int
    max_attempts: int


def _wire_str_setting(raw: Mapping[str, Any], key: str, default: str) -> str:
    value = raw.get(key)
    if value is None:
        return default
    if not isinstance(value, str):
        raise WireFactoryError(
            f"engines.duckbrain_wire.{key} must be a string, got {type(value).__name__}"
        )
    return value


def _wire_int_setting(raw: Mapping[str, Any], key: str, default: int) -> int:
    value = raw.get(key)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise WireFactoryError(
            f"engines.duckbrain_wire.{key} must be an integer, "
            f"got {type(value).__name__}"
        )
    if value < 1:
        raise WireFactoryError(f"engines.duckbrain_wire.{key} must be >= 1")
    return value


def _validated_base_url(base_url: str) -> str:
    """Absolute plain-ASCII http(s) URL, no whitespace/fragment (read-seam rules)."""
    if not base_url:
        raise WireFactoryError("engines.duckbrain_wire.base_url must be non-empty")
    try:
        parsed = urllib.parse.urlsplit(base_url)
    except ValueError as exc:
        raise WireFactoryError(
            f"engines.duckbrain_wire.base_url is not a valid URL: {exc}"
        ) from exc
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise WireFactoryError(
            "engines.duckbrain_wire.base_url must be an absolute http(s) URL "
            "(fail-closed: no scheme or host is guessed)"
        )
    if (
        parsed.fragment
        or any(ch.isspace() for ch in base_url)
        or not base_url.isascii()
    ):
        raise WireFactoryError(
            "engines.duckbrain_wire.base_url must be a plain ASCII http(s) URL "
            "without whitespace or a fragment (fail-closed)"
        )
    return base_url


def resolve_wire_settings(engines: Mapping[str, Any] | None) -> WireSettings:
    """Resolve ``engines.duckbrain_wire`` with defaults, fail-closed.

    Every key has a documented default (base_url http://127.0.0.1:3000,
    api_key_env DUCKBRAIN_FABRIC_API_KEY, timeout_ms 4000, max_attempts 3);
    an unknown key or malformed value is a typed :class:`WireFactoryError`,
    never guessed. The credential itself is NOT resolved here — see
    :func:`build_wire_client` — so the returned settings can be logged or
    surfaced safely.
    """
    raw: dict[str, Any] = {}
    if engines is not None:
        candidate = engines.get("duckbrain_wire")
        if candidate is not None:
            if not isinstance(candidate, Mapping):
                raise WireFactoryError(
                    "engines.duckbrain_wire must be a mapping, "
                    f"got {type(candidate).__name__}"
                )
            raw = dict(candidate)

    unknown = sorted(str(k) for k in raw if k not in _WIRE_SETTING_KEYS)
    if unknown:
        raise WireFactoryError(
            f"unknown engines.duckbrain_wire key(s) {', '.join(unknown)} "
            f"(closed set: {sorted(_WIRE_SETTING_KEYS)}; fail-closed)"
        )

    base_url = _validated_base_url(
        _wire_str_setting(raw, "base_url", DEFAULT_WIRE_BASE_URL).strip()
    )
    api_key_env = _wire_str_setting(
        raw, "api_key_env", DEFAULT_WIRE_API_KEY_ENV
    ).strip()
    if not api_key_env:
        raise WireFactoryError("engines.duckbrain_wire.api_key_env must be non-empty")
    timeout_ms = _wire_int_setting(raw, "timeout_ms", DEFAULT_WIRE_TIMEOUT_MS)
    max_attempts = _wire_int_setting(raw, "max_attempts", DEFAULT_WIRE_MAX_ATTEMPTS)
    return WireSettings(
        base_url=base_url.rstrip("/"),
        api_key_env=api_key_env,
        timeout_ms=timeout_ms,
        max_attempts=max_attempts,
    )


def _credential_from_environ(
    api_key_env: str, environ: Mapping[str, str]
) -> str | None:
    """The env credential when USABLE, else ``None`` (never the reason text).

    ``None`` covers unset, empty/whitespace-only, and non-printable-ASCII
    values — the same validation standard as
    ``resolve_duckbrain_read_settings``, expressed as the deterministic
    stub-degrade signal instead of a raise. The value is never logged and
    never appears in any string this module produces.
    """
    value = environ.get(api_key_env)
    if value is None or not value.strip():
        return None
    if not value.isascii() or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value):
        return None
    return value


def build_wire_client(
    engines: Mapping[str, Any] | None,
    environ: Mapping[str, str] | None = None,
) -> FabricHttpClient | None:
    """Build the live wire client, or ``None`` = deterministic stub degrade.

    ``None`` is returned ONLY when the credential env var named by the
    resolved ``api_key_env`` is unset, empty, or not printable ASCII — the
    controller keeps ``client_stub.FabricWireClient`` and records a degrade
    reason naming the VAR NAME. A malformed ``engines.duckbrain_wire``
    raises :class:`WireFactoryError` instead (config errors are the
    controller's fail-closed unscoped path, not a silent degrade).
    Construction performs no I/O; the client opens nothing until a verb is
    called.
    """
    environ = os.environ if environ is None else environ
    settings = resolve_wire_settings(engines)
    api_key = _credential_from_environ(settings.api_key_env, environ)
    if api_key is None:
        return None
    return FabricHttpClient(
        base_url=settings.base_url,
        api_key=api_key,
        timeout=settings.timeout_ms / 1000.0,
        max_attempts=settings.max_attempts,
    )
