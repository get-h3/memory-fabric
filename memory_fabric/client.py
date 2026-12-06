"""Real ``/api/fabric/v1`` wire client for the Memory Fabric plugin (MFP-003).

Transport is Python stdlib ``urllib.request`` ONLY — this repo ships no
third-party dependencies. Design authority: the protocol doc
(``~/duckbrain/docs/design/memory-fabric-protocol-mvp.md`` sec 1):

- every request carries ``X-Fabric-Version: 1``, ``x-api-key`` and
  ``Content-Type: application/json`` (a missing version header is a 400
  fail-closed on the server; an unknown major is 400
  ``FABRIC_VERSION_UNSUPPORTED``);
- the error envelope is the house flat form ``{"error": "<msg>", "code":
  "<ENUM>"}``;
- deterministic protocol refusals (HTTP 400/403/409/422) raise
  :class:`FabricRefused` and are NEVER retried;
- retryable failures (HTTP 503, or an envelope carrying code
  ``SERIALIZER_LOCKED`` / ``SUBSCRIBER_LIMIT``) are retried up to
  ``max_attempts`` TOTAL with short jittered backoff, then raised as
  :class:`WireUnavailable` — the controller's degrade-to-deterministic path;
- network errors, timeouts and malformed 2xx bodies follow the same
  retry-then-degrade path. Any other non-2xx (401 auth, unlisted 5xx, a 404
  on a non-binding verb) fails closed as an immediate
  :class:`WireUnavailable` with no retry storm.

Two-system law: this client never persists anything locally; it only speaks
the wire. ``client_stub.FabricWireClient`` stays importable unchanged — this
class is a drop-in for it (same four verbs, same keyword call shapes; the
controller keeps catching ``WireUnavailable``, which :class:`FabricRefused`
subclasses).

Loopback targets (the default self-hosted DuckBrain
``http://127.0.0.1:3000``) bypass proxy environment variables entirely
(MFP-024): urllib honors ``HTTP_PROXY``/``HTTPS_PROXY``/``ALL_PROXY`` with
no loopback exception, so a dead proxy would otherwise break a purely
local wire call. Non-loopback hosts keep urllib's default proxy behavior
(environment proxies plus ``NO_PROXY``).
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .client_stub import WireUnavailable
from .record_contract import SCOPED_RECORDS_ROUTE, canonical_json

FABRIC_VERSION = "1"
API_PREFIX = "/api/fabric/v1"

REFUSED_STATUSES = frozenset({400, 403, 409, 422})
RETRYABLE_CODES = frozenset({"SERIALIZER_LOCKED", "SUBSCRIBER_LIMIT"})
RETRYABLE_STATUS = 503

# Sentinel for "this caller did not ask for special handling" on the scoped
# record verbs: a 404 is an ABSENT RECORD only when the envelope says so.
_UNSET = object()

# urllib.error.URLError subclasses OSError (as do TimeoutError/socket.timeout
# and every Connection* error); http.client.HTTPException is not an OSError.
_NETWORK_ERRORS = (OSError, http.client.HTTPException)

_BACKOFF_BASE_SECONDS = 0.05
_BACKOFF_CAP_SECONDS = 0.4

# MFP-024: loopback targets (the self-hosted DuckBrain daemon default) are
# NEVER routed through proxy environment variables. urllib's env-proxy
# support has no loopback exception on POSIX, so with HTTP_PROXY /
# HTTPS_PROXY / ALL_PROXY set — including a dead proxy — a purely local wire
# call to http://127.0.0.1:3000 would be sent to the proxy and fail. These
# hosts open through a proxy-less opener; every other host keeps urllib's
# default behavior (environment proxies honored, NO_PROXY respected).
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
_PROXYLESS_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _is_loopback_url(url: str) -> bool:
    """True when ``url`` targets a loopback host (never proxied, MFP-024)."""
    try:
        host = urllib.parse.urlsplit(url).hostname
    except ValueError:
        return False
    return host is not None and host.lower() in _LOOPBACK_HOSTS


def _wire_urlopen(request: urllib.request.Request, timeout: float | None) -> Any:
    """Open ``request`` like :func:`urllib.request.urlopen` with one MFP-024
    exception: loopback targets bypass proxy environment variables entirely
    (``ProxyHandler({})`` — the request always connects to the URL's own
    host). Timeouts, error classes and response objects are identical on
    both paths (``timeout=None`` means the system default, as in urllib);
    retry, idempotency and typed-degrade semantics live in ``_call`` and are
    untouched.
    """
    if _is_loopback_url(request.full_url):
        return _PROXYLESS_OPENER.open(request, timeout=timeout)
    return urllib.request.urlopen(request, timeout=timeout)


class FabricRefused(WireUnavailable):
    """Deterministic protocol refusal (HTTP 400/403/409/422 envelope).

    Subclasses :class:`WireUnavailable` so the controller's single
    ``except WireUnavailable`` degrade path keeps working unchanged; callers
    that want to distinguish "the fabric refused this verb" from "the wire is
    unavailable" catch this first. Carries ``.verb``, ``.code``, ``.status``
    and ``.reason`` (the reason text includes the envelope code). Never
    retried.
    """

    def __init__(self, verb: str, code: str, status: int, reason: str) -> None:
        self.code = code
        self.status = status
        super().__init__(verb, reason)


def _describe(status: int, code: str, error_msg: str) -> str:
    """One-line wire failure description that always names the effective code."""
    effective = code or f"HTTP_{status}"
    text = f"http {status} code={effective}"
    if error_msg:
        text += f" {error_msg}"
    return text


def _safe_text(value: str) -> str:
    """Valid UTF-8 text for wire-backed content (lone surrogates replaced).

    DuckBrain rows are JSON text, so a truncated surrogate escape can arrive
    as a Python surrogate. That is not encodable and would otherwise crash the
    receipt hash; replace it deterministically at the boundary.
    """
    if not value:
        return value
    return value.encode("utf-8", "replace").decode("utf-8")


def _decode_body(raw: bytes) -> tuple[bool, Any]:
    """Parse a response body; ``(ok, value)`` — malformed bodies are a retryable
    wire failure, never silently defaulted."""
    try:
        return True, json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return False, None


class FabricHttpClient:
    """Drop-in wire client for the four ``/api/fabric/v1`` verbs.

    Constructor performs NO I/O. ``api_key`` is required (fail-closed: no
    key, no client — a credential-less client could only produce 401s).
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:3000",
        *,
        api_key: str,
        timeout: float = 5.0,
        max_attempts: int = 3,
    ) -> None:
        if not api_key:
            raise ValueError("FabricHttpClient: api_key is required (fail-closed)")
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout
        self._max_attempts = max(1, int(max_attempts))
        # Seams for tests: hermetic suites stub these; behavior is unchanged.
        # ``_urlopen`` dispatches per target (MFP-024): loopback hosts bypass
        # proxy env entirely; other hosts keep urllib's default proxy handling.
        self._sleep = time.sleep
        self._urlopen = _wire_urlopen

    # ------------------------------------------------------------------
    # verbs (same keyword call shapes as client_stub.FabricWireClient)
    # ------------------------------------------------------------------

    def apply_mounts(
        self,
        session_id: str,
        turn: int,
        mounts: Iterable[Mapping[str, Any]] = (),
        unmounts: Iterable[str] = (),
        reslices: Iterable[Mapping[str, Any]] = (),
        idempotency_key: str = "",
        **extra: Any,
    ) -> Mapping[str, Any]:
        """POST /api/fabric/v1/mounts — server-side deltas, one transaction.

        Body carries session_id, turn, mounts[], unmounts[], reslices[] and
        idempotency_key per the protocol example; additive ``extra`` fields
        (e.g. ``project_ns``, ``trigger``) ride along. An empty
        ``idempotency_key`` falls back to the deterministic per-turn default
        ``mounts:{session_id}:{turn}`` so the mutating verb never goes out
        unkeyed.
        """
        body = {
            "session_id": session_id,
            "turn": turn,
            "mounts": [dict(mount) for mount in mounts],
            "unmounts": list(unmounts),
            "reslices": [dict(reslice) for reslice in reslices],
            "idempotency_key": idempotency_key,
        }
        body.update(extra)
        key = idempotency_key or f"mounts:{session_id}:{turn}"
        return self._call(
            "apply_mounts",
            "POST",
            f"{self._base_url}{API_PREFIX}/mounts",
            body,
            key,
        )

    def get_binding(
        self, session_id: str, project_ns: str = ""
    ) -> Mapping[str, Any] | None:
        """GET /api/fabric/v1/binding?session_id=[&project_ns=] — 404 means unbound (None).

        ``project_ns`` names the storage namespace for the grant gate; the
        daemon 400s a malformed value and never silently falls back, so an
        unscoped caller sends nothing (canonical namespace only).
        """
        params: dict[str, str] = {"session_id": session_id}
        if project_ns:
            params["project_ns"] = project_ns
        query = urllib.parse.urlencode(params)
        return self._call(
            "get_binding",
            "GET",
            f"{self._base_url}{API_PREFIX}/binding?{query}",
            None,
            "",
        )

    def validate_record(
        self,
        record: Mapping[str, Any],
        *,
        kind: str,
        project: str,
        sources: Iterable[Mapping[str, Any]] = (),
        actor: str = "plugin",
    ) -> Mapping[str, Any]:
        """POST /api/fabric/v1/records:validate — pre-flight verb only.

        Body = the record merged with {kind, project, sources, actor} per the
        protocol ("record + {kind, project, sources, actor}"). No write, no
        idempotency key.
        """
        body = dict(record)
        body.update(
            {
                "kind": kind,
                "project": project,
                "sources": list(sources),
                "actor": actor,
            }
        )
        return self._call(
            "validate_record",
            "POST",
            f"{self._base_url}{API_PREFIX}/records:validate",
            body,
            "",
        )

    def scoped_record(
        self,
        method: str,
        namespace: str,
        record_id: str,
        body: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        """One call to DuckBrain's scoped durable record family (DF-2026-41).

        ``POST /api/fabric/v1/scoped-records`` creates revision 1;
        ``GET|PATCH|DELETE /api/fabric/v1/scoped-records/:id?namespace=<ns>``
        recalls, revision-check-updates and tombstones. DuckBrain owns the
        record, its revisions, tombstones and receipts — this method only
        speaks the wire and never persists anything locally.

        GET normalizes the three answers a caller must be able to tell apart:
        the stored record (200), ``absent`` for a never-existed id (404
        ``RECORD_NOT_FOUND``) and ``absent + tombstone`` for a soft-deleted id
        (410 ``RECORD_DELETED``). A 404 whose code is ``ROUTE_NOT_FOUND`` — a
        daemon that predates this route — fails closed as
        :class:`WireUnavailable`; it is NEVER reported as "no record".

        Every mutation carries a deterministic ``Idempotency-Key`` derived from
        the method, namespace, record id and canonical body, so an identical
        retry replays the stored first result (same record id and receipt) while
        a changed body is not deduped and meets the store's revision guard.
        """
        verb = str(method or "").upper()
        if verb == "POST":
            url = f"{self._base_url}{SCOPED_RECORDS_ROUTE}"
        elif verb in ("GET", "PATCH", "DELETE"):
            url = (
                f"{self._base_url}{SCOPED_RECORDS_ROUTE}/"
                f"{urllib.parse.quote(record_id, safe='')}"
                f"?namespace={urllib.parse.quote(namespace, safe='')}"
            )
        else:
            raise ValueError(f"scoped_record: unsupported method {method!r}")

        key = ""
        if verb != "GET":
            if body is None:
                raise ValueError("scoped_record: a mutation requires a body")
            key = (
                "scoped:"
                + hashlib.sha256(
                    f"{verb}|{namespace}|{record_id}|{canonical_json(body)}".encode(
                        "utf-8", "replace"
                    )
                ).hexdigest()
            )

        if verb == "GET":
            result = self._call(
                "scoped_record", verb, url, body, key, not_found=None, deleted=True
            )
            if result is None:
                return {
                    "record_id": record_id,
                    "namespace": namespace,
                    "absent": True,
                    "tombstone": False,
                }
            if isinstance(result, Mapping) and result.get("code") == "RECORD_DELETED":
                return {
                    **dict(result),
                    "record_id": result.get("record_id", record_id),
                    "namespace": namespace,
                    "absent": True,
                    "tombstone": True,
                }
            return result
        return self._call("scoped_record", verb, url, body, key)

    def append_receipt(
        self, receipt: Mapping[str, Any], **extra: Any
    ) -> Mapping[str, Any]:
        """POST /api/fabric/v1/receipts — fabric receipt ledger append.

        The Idempotency-Key comes from ``extra["idempotency_key"]`` when the
        caller supplies one, else from the deterministic receipt key
        ``sha256("{session_id}|{turn}")`` (the protocol's receipt_key). A
        receipt without session_id/turn cannot be deduped — refused locally
        (fail-closed), never written unkeyed.
        """
        idempotency_key = extra.pop("idempotency_key", "")
        body = dict(receipt)
        body.update(extra)
        if not idempotency_key:
            session_id = receipt.get("session_id")
            turn = receipt.get("turn")
            if session_id is None or turn is None:
                raise ValueError(
                    "append_receipt: receipt needs session_id and turn to "
                    "derive the deterministic idempotency key"
                )
            idempotency_key = hashlib.sha256(
                f"{session_id}|{turn}".encode()
            ).hexdigest()
        return self._call(
            "append_receipt",
            "POST",
            f"{self._base_url}{API_PREFIX}/receipts",
            body,
            idempotency_key,
        )

    # ------------------------------------------------------------------
    # wire plumbing
    # ------------------------------------------------------------------

    def _call(
        self,
        verb: str,
        method: str,
        url: str,
        payload: Mapping[str, Any] | None,
        idempotency_key: str,
        *,
        not_found: Any = _UNSET,
        deleted: Any = _UNSET,
    ) -> Any:
        headers = {
            "X-Fabric-Version": FABRIC_VERSION,
            "x-api-key": self._api_key,
            "Content-Type": "application/json",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        data = None if payload is None else json.dumps(payload).encode("utf-8")

        reason = f"no attempts made (max_attempts={self._max_attempts})"
        for attempt in range(1, self._max_attempts + 1):
            try:
                status, raw = self._exchange(method, url, data, headers)
            except _NETWORK_ERRORS as exc:
                reason = (
                    f"network error: {exc.__class__.__name__}: {exc} "
                    f"(attempt {attempt}/{self._max_attempts})"
                )
                if attempt < self._max_attempts:
                    self._backoff(attempt)
                    continue
                break

            ok, body = _decode_body(raw)
            envelope = body if ok and isinstance(body, dict) else {}
            error_msg = envelope.get("error")
            code = envelope.get("code")
            code = code if isinstance(code, str) else ""

            if 200 <= status < 300:
                if not ok or not isinstance(body, dict):
                    reason = (
                        f"malformed 2xx body (http {status}) "
                        f"(attempt {attempt}/{self._max_attempts})"
                    )
                    if attempt < self._max_attempts:
                        self._backoff(attempt)
                        continue
                    break
                return body

            description = _describe(
                status, code, error_msg if isinstance(error_msg, str) else ""
            )

            # Retryable is decided by the envelope CODE first (the protocol's
            # semantic channel), then by the 503 status.
            if code in RETRYABLE_CODES or status == RETRYABLE_STATUS:
                reason = f"{description} (attempt {attempt}/{self._max_attempts})"
                if attempt < self._max_attempts:
                    self._backoff(attempt)
                    continue
                break

            if status == 404 and verb == "get_binding":
                return None  # unbound is a NORMAL state, not an error

            # Scoped-record reads: an absent record and a tombstoned record are
            # ONLY the envelope codes the store emits. A 404 with
            # ROUTE_NOT_FOUND (a daemon that predates the route) must fail
            # closed as unavailable — never be reported as "no record".
            if status == 404 and not_found is not _UNSET:
                if code in ("", "RECORD_NOT_FOUND"):
                    return not_found
                raise WireUnavailable(verb, description)
            if status == 410 and deleted is not _UNSET:
                if code == "RECORD_DELETED":
                    return body if isinstance(body, dict) else {"code": code}
                raise WireUnavailable(verb, description)

            if status in REFUSED_STATUSES:
                raise FabricRefused(verb, code or f"HTTP_{status}", status, description)

            # 401 auth, route-missing 404, unlisted 5xx: the wire answered
            # definitively — degrade once, no retry storm.
            raise WireUnavailable(verb, description)

        raise WireUnavailable(verb, reason)

    def _exchange(
        self,
        method: str,
        url: str,
        data: bytes | None,
        headers: Mapping[str, str],
    ) -> tuple[int, bytes]:
        request = urllib.request.Request(
            url, data=data, method=method, headers=dict(headers)
        )
        try:
            with self._urlopen(request, timeout=self._timeout) as response:
                return int(response.getcode() or 0), response.read()
        except urllib.error.HTTPError as exc:
            try:
                raw = exc.read()
            except _NETWORK_ERRORS:  # pragma: no cover - error-body read failure
                raw = b""
            return int(exc.code), raw

    def _backoff(self, failed_attempt: int) -> None:
        """Short jittered exponential backoff between retry attempts."""
        base = min(
            _BACKOFF_BASE_SECONDS * (2 ** (failed_attempt - 1)),
            _BACKOFF_CAP_SECONDS,
        )
        self._sleep(base * (0.5 + random.random()))


# ---------------------------------------------------------------------------
# read-only DuckBrain record reads (MFP-004 T0 fetch seam)
# ---------------------------------------------------------------------------

# A SEPARATE surface from the mutating /api/fabric/v1 verbs above: DuckBrain's
# existing read-only record list. GET only — this seam never POSTs, PUTs or
# DELETEs anything, and it adds no storage, caching or local persistence
# (two-system law; DuckBrain owns all records).
DUCKBRAIN_READ_PATH = "/api/memories"
DEFAULT_DUCKBRAIN_BASE_URL = "http://127.0.0.1:3000"
DEFAULT_DUCKBRAIN_API_KEY_ENV = "DUCKBRAIN_FABRIC_API_KEY"
DEFAULT_READ_TIMEOUT_MS = 4000
DEFAULT_READ_MAX_RECORDS = 50

# DuckBrain's /api/memories domain enum (also used for fabric record kinds).
# Unknown profile kinds must never reach recallTool's enum parser as a 500.
DUCKBRAIN_MEMORY_KINDS = frozenset(
    {
        "person",
        "event",
        "concept",
        "message",
        "config",
        "raw_note",
        "lesson",
        "completed",
        "prd",
    }
)

# Closed set of profile settings this seam understands (engines.duckbrain_read
# mapping). An unknown key is a typed failure — a silently dropped typo'd
# credential/timeout key would look exactly like a working fetch.
_READ_SETTING_KEYS = frozenset(
    {"base_url", "api_key_env", "timeout_ms", "max_records", "q", "contains"}
)


class DuckBrainReadError(Exception):
    """A DuckBrain slice read could not be served deterministically.

    Raised for an unsupported ``duckbrain://`` URI shape, an unsupported rule
    ``take`` form (no semantics are ever invented), a missing credential, and
    any transport failure of the single read attempt. The controller turns
    this into a no-content degraded row detail — never a session error, never
    a retry storm (one attempt, no backoff loop on the read path).
    """


@dataclass(frozen=True)
class DuckBrainReadSettings:
    """Resolved ``engines.duckbrain_read`` profile settings for one session.

    ``api_key`` is resolved eagerly from the environment variable named by
    ``api_key_env`` and is NEVER logged or embedded in a detail string (the
    error text names the variable, not its value). Settings are resolved once
    per provider session: a config edit is effective on the next session with
    no code change.
    """

    base_url: str
    api_key_env: str
    api_key: str
    timeout: float
    max_records: int
    query: str = ""
    contains: str = ""


@dataclass(frozen=True)
class DuckBrainSlice:
    """One fetched record set: the deterministic content text + provenance.

    ``content`` is rendered in the API's returned (newest-first) order with no
    re-ranking and no local storage; ``detail`` names the read that produced
    it (row-provenance for the mount table / receipt).
    """

    content: str
    records: int
    detail: str


def _read_str_setting(raw: Mapping[str, Any], key: str, default: str) -> str:
    value = raw.get(key)
    if value is None:
        return default
    if not isinstance(value, str):
        raise DuckBrainReadError(
            f"engines.duckbrain_read.{key} must be a string, got {type(value).__name__}"
        )
    return value


def _read_int_setting(raw: Mapping[str, Any], key: str, default: int) -> int:
    value = raw.get(key)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise DuckBrainReadError(
            f"engines.duckbrain_read.{key} must be an integer, "
            f"got {type(value).__name__}"
        )
    if value < 1:
        raise DuckBrainReadError(f"engines.duckbrain_read.{key} must be >= 1")
    return value


def resolve_duckbrain_read_settings(
    engines: Mapping[str, Any] | None,
    environ: Mapping[str, str] | None = None,
) -> DuckBrainReadSettings:
    """Resolve ``engines.duckbrain_read`` with defaults, fail-closed.

    Every key has a documented default (base_url http://127.0.0.1:3000,
    api_key_env DUCKBRAIN_FABRIC_API_KEY, timeout_ms 4000, max_records 50);
    an unknown key or malformed value is a typed failure, never guessed. A
    missing/unreadable credential is the deterministic no-content degraded
    state — this function raises :class:`DuckBrainReadError` naming the ENV
    VAR, never the secret.
    """
    environ = os.environ if environ is None else environ
    raw: dict[str, Any] = {}
    if engines is not None:
        candidate = engines.get("duckbrain_read")
        if candidate is not None:
            if not isinstance(candidate, Mapping):
                raise DuckBrainReadError(
                    "engines.duckbrain_read must be a mapping, "
                    f"got {type(candidate).__name__}"
                )
            raw = dict(candidate)

    unknown = sorted(str(k) for k in raw if k not in _READ_SETTING_KEYS)
    if unknown:
        raise DuckBrainReadError(
            f"unknown engines.duckbrain_read key(s) {', '.join(unknown)} "
            f"(closed set: {sorted(_READ_SETTING_KEYS)}; fail-closed)"
        )

    base_url = _read_str_setting(raw, "base_url", DEFAULT_DUCKBRAIN_BASE_URL).strip()
    if not base_url:
        raise DuckBrainReadError("engines.duckbrain_read.base_url must be non-empty")
    try:
        parsed = urllib.parse.urlsplit(base_url)
    except ValueError as exc:
        raise DuckBrainReadError(
            f"engines.duckbrain_read.base_url is not a valid URL: {exc}"
        ) from exc
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise DuckBrainReadError(
            "engines.duckbrain_read.base_url must be an absolute http(s) URL "
            "(fail-closed: no scheme or host is guessed)"
        )
    if (
        parsed.fragment
        or any(ch.isspace() for ch in base_url)
        or not base_url.isascii()
    ):
        raise DuckBrainReadError(
            "engines.duckbrain_read.base_url must be a plain ASCII http(s) URL "
            "without whitespace or a fragment (fail-closed)"
        )
    api_key_env = _read_str_setting(
        raw, "api_key_env", DEFAULT_DUCKBRAIN_API_KEY_ENV
    ).strip()
    if not api_key_env:
        raise DuckBrainReadError("engines.duckbrain_read.api_key_env must be non-empty")
    timeout_ms = _read_int_setting(raw, "timeout_ms", DEFAULT_READ_TIMEOUT_MS)
    max_records = _read_int_setting(raw, "max_records", DEFAULT_READ_MAX_RECORDS)
    query = _read_str_setting(raw, "q", "").strip()
    contains = _read_str_setting(raw, "contains", "").strip()

    api_key = environ.get(api_key_env)
    if api_key is None or not api_key.strip():
        raise DuckBrainReadError(
            f"read credential missing: env {api_key_env!r} is unset or empty "
            "(deterministic no-content state)"
        )
    if not api_key.isascii() or any(
        ord(ch) < 0x20 or ord(ch) == 0x7F for ch in api_key
    ):
        raise DuckBrainReadError(
            f"read credential invalid: env {api_key_env!r} must be printable "
            "ASCII (no control characters; the value is not logged)"
        )
    return DuckBrainReadSettings(
        base_url=base_url.rstrip("/"),
        api_key_env=api_key_env,
        api_key=api_key,
        timeout=timeout_ms / 1000.0,
        max_records=max_records,
        query=query,
        contains=contains,
    )


def parse_duckbrain_read_uri(uri: str) -> tuple[str, str]:
    """Strictly parse ``duckbrain://ns/<namespace>/kinds/<pattern>``.

    Returns ``(namespace, pattern)``. Anything else — other scheme, other
    authority, missing/duplicate path segments, a non-``kinds`` segment, a
    query/fragment, or a pattern other than the whole-kind wildcard ``*`` —
    is a typed failure. This client serves the wildcard kind set only; a
    narrower pattern would need semantics this seam does not have, so it is
    refused, never guessed.
    """
    text = str(uri or "").strip()
    if not text:
        raise DuckBrainReadError("duckbrain uri is empty")
    try:
        parts = urllib.parse.urlsplit(text)
    except ValueError as exc:
        raise DuckBrainReadError(f"duckbrain uri is not parseable: {text!r}") from exc
    if parts.scheme.lower() != "duckbrain":
        raise DuckBrainReadError(
            f"unsupported URI scheme {parts.scheme!r}: duckbrain reads accept "
            f"duckbrain:// only (got {text!r})"
        )
    if parts.query or parts.fragment:
        raise DuckBrainReadError(
            f"duckbrain uri must not carry a query or fragment: {text!r}"
        )
    if parts.netloc.lower() != "ns":
        raise DuckBrainReadError(
            f"unsupported duckbrain uri authority {parts.netloc!r}: only "
            f"'ns' is served (got {text!r})"
        )
    if not parts.path.startswith("/"):
        raise DuckBrainReadError(f"duckbrain uri names no namespace: {text!r}")
    segments = parts.path[1:].split("/")
    if len(segments) != 3:
        raise DuckBrainReadError(
            f"unsupported duckbrain uri shape {text!r}: expected "
            "duckbrain://ns/<namespace>/kinds/<pattern>"
        )
    raw_ns, kinds_seg, raw_pattern = segments
    if kinds_seg != "kinds":
        raise DuckBrainReadError(
            f"unsupported duckbrain uri shape {text!r}: expected the literal "
            f"'kinds' segment, got {kinds_seg!r}"
        )
    namespace = urllib.parse.unquote(raw_ns)
    pattern = urllib.parse.unquote(raw_pattern)
    for name, value in (("namespace", namespace), ("pattern", pattern)):
        if not value:
            raise DuckBrainReadError(f"duckbrain uri {name} is empty: {text!r}")
        if "/" in value or "\x00" in value:
            raise DuckBrainReadError(
                f"duckbrain uri {name} contains a path/NUL character: {text!r}"
            )
    if pattern != "*":
        raise DuckBrainReadError(
            f"unsupported duckbrain uri pattern {pattern!r}: this read seam "
            "serves the whole-kind wildcard '*' only (no invented semantics)"
        )
    return namespace, pattern


class DuckBrainReadQuery(dict[str, str]):
    """Wire parameters plus local-only selection metadata."""

    completed_limit: int | None = None


def build_read_query(
    uri: str, take: str, settings: DuckBrainReadSettings
) -> DuckBrainReadQuery:
    """Translate a rule ``take`` into documented GET /api/memories params.

    Conservative translation (protocol sec 2 rule takes):
    - ``kind:<value>``   -> ``domain=<value>`` (the DuckBrain domain enum);
    - ``last_n_completed:<n>`` -> a bounded, widened recent read, with
      local completed-kind selection and an n-record cap;
    - ANY other take form -> typed failure (no fetch, no invented semantics).

    ``contains``/``q`` ride along only when the profile configures them —
    ``q`` (semantic) is never required for a deterministic fetch.
    """
    namespace, _pattern = parse_duckbrain_read_uri(uri)
    take_text = str(take or "").strip()
    params = DuckBrainReadQuery(namespace=namespace)

    if take_text.startswith("kind:"):
        domain = take_text.split(":", 1)[1].strip()
        if not domain:
            raise DuckBrainReadError(
                f"unsupported take {take_text!r}: 'kind:' needs a domain value"
            )
        if domain not in DUCKBRAIN_MEMORY_KINDS:
            raise DuckBrainReadError(
                f"KIND_NOT_IN_ENUM: unsupported DuckBrain memory kind {domain!r} "
                "(no fetch)"
            )
        params["domain"] = domain
        limit = settings.max_records
    elif take_text.startswith("last_n_completed:"):
        raw_n = take_text.split(":", 1)[1].strip()
        if not raw_n.isdigit():
            raise DuckBrainReadError(
                f"unsupported take {take_text!r}: 'last_n_completed:' needs a "
                "positive integer"
            )
        params.completed_limit = int(raw_n)
        limit = min(params.completed_limit * 16, settings.max_records)
    else:
        raise DuckBrainReadError(
            f"unsupported take {take_text!r} for a duckbrain slice "
            "(no fetch — semantics are never invented)"
        )

    params["limit"] = str(limit)
    if settings.contains:
        params["contains"] = settings.contains
    if settings.query:
        params["q"] = settings.query
    return params


class DuckBrainReadClient:
    """Read-only client for DuckBrain's ``GET /api/memories`` (stdlib urllib).

    ONE attempt per fetch — no retry, no backoff (the read path degrades to a
    no-content row detail instead of storming). Constructor performs no I/O;
    the client is per-session: profile settings (and their env credential) are
    resolved once, so a config change is effective on the next session.
    """

    def __init__(self, settings: DuckBrainReadSettings) -> None:
        self._settings = settings
        # Seam for hermetic suites; behavior is unchanged. Loopback targets
        # (the default self-hosted DuckBrain) bypass proxy env (MFP-024).
        self._urlopen = _wire_urlopen

    def fetch_slice(self, uri: str, take: str) -> DuckBrainSlice:
        """GET the records named by ``uri``/``take``; never writes anything."""
        params = build_read_query(uri, take, self._settings)
        try:
            url = (
                f"{self._settings.base_url}{DUCKBRAIN_READ_PATH}?"
                f"{urllib.parse.urlencode(params)}"
            )
            request = urllib.request.Request(
                url,
                method="GET",
                headers={
                    "x-api-key": self._settings.api_key,
                    "Accept": "application/json",
                },
            )
        except (UnicodeError, ValueError) as exc:
            # URL/header encoding failures must degrade, never escape
            # initialize() as a half-applied session (judge 41d7604e).
            raise DuckBrainReadError(
                f"GET {DUCKBRAIN_READ_PATH} URL is invalid: {type(exc).__name__}"
            ) from exc
        try:
            with self._urlopen(request, timeout=self._settings.timeout) as response:
                status = int(response.getcode() or 0)
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise self._typed_http_error(exc) from exc
        except (UnicodeError, ValueError) as exc:
            raise DuckBrainReadError(
                f"GET {DUCKBRAIN_READ_PATH} could not encode the request: "
                f"{type(exc).__name__}"
            ) from exc
        except _NETWORK_ERRORS as exc:
            raise DuckBrainReadError(
                f"GET {DUCKBRAIN_READ_PATH} unreachable: {type(exc).__name__}: {exc}"
            ) from exc

        if not 200 <= status < 300:
            raise DuckBrainReadError(
                f"GET {DUCKBRAIN_READ_PATH} returned http {status}"
            )
        ok, body = _decode_body(raw)
        if not ok or not isinstance(body, dict):
            raise DuckBrainReadError(
                f"GET {DUCKBRAIN_READ_PATH} returned a malformed body (http {status})"
            )
        items = body.get("items")
        if not isinstance(items, list):
            raise DuckBrainReadError(
                f"GET {DUCKBRAIN_READ_PATH} body carries no items list"
            )

        matched = 0
        kept = 0
        lines: list[str] = []
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                raise DuckBrainReadError(
                    f"GET {DUCKBRAIN_READ_PATH} item {index} is not an object"
                )
            content = item.get("content")
            if not isinstance(content, str) or not content.strip():
                continue  # a contentless row contributes nothing (never invented)
            if params.completed_limit is not None:
                try:
                    decoded = json.loads(content)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(decoded, dict) or decoded.get("kind") != "completed":
                    continue
                matched += 1
                if kept >= params.completed_limit:
                    continue
                kept += 1
            key = item.get("key")
            if isinstance(key, str) and key.strip():
                lines.append(f"[{_safe_text(key)}] {_safe_text(content)}")
            else:
                lines.append(_safe_text(content))
        if params.completed_limit is not None:
            detail = (
                f"duckbrain read ok: GET {DUCKBRAIN_READ_PATH} "
                f"(kind-filtered{' empty' if not matched else ''}, "
                f"window={len(items)}, matched kind=completed {matched}, "
                f"kept {kept}, limit={params.completed_limit})"
            )
        else:
            detail = (
                f"duckbrain read ok: GET {DUCKBRAIN_READ_PATH} "
                f"({len(items)} record(s), {len(lines)} content line(s), "
                f"limit={params.get('limit', '')})"
            )
        return DuckBrainSlice(
            content="\n\n".join(lines),
            records=kept if params.completed_limit is not None else len(items),
            detail=detail,
        )

    @staticmethod
    def _typed_http_error(exc: urllib.error.HTTPError) -> DuckBrainReadError:
        """Envelope-aware typed failure (one attempt; never leaks the key)."""
        try:
            raw = exc.read()
        except _NETWORK_ERRORS:  # pragma: no cover - error-body read failure
            raw = b""
        ok, body = _decode_body(raw)
        code = msg = ""
        if ok and isinstance(body, dict):
            if isinstance(body.get("code"), str):
                code = body["code"]
            if isinstance(body.get("error"), str):
                msg = body["error"][:200]
        text = f"GET {DUCKBRAIN_READ_PATH} returned http {exc.code}"
        if code:
            text += f" code={code}"
        if msg:
            text += f": {msg}"
        return DuckBrainReadError(text)
