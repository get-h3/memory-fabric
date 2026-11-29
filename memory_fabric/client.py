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
"""

from __future__ import annotations

import hashlib
import http.client
import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Mapping
from typing import Any

from .client_stub import WireUnavailable

FABRIC_VERSION = "1"
API_PREFIX = "/api/fabric/v1"

REFUSED_STATUSES = frozenset({400, 403, 409, 422})
RETRYABLE_CODES = frozenset({"SERIALIZER_LOCKED", "SUBSCRIBER_LIMIT"})
RETRYABLE_STATUS = 503

# urllib.error.URLError subclasses OSError (as do TimeoutError/socket.timeout
# and every Connection* error); http.client.HTTPException is not an OSError.
_NETWORK_ERRORS = (OSError, http.client.HTTPException)

_BACKOFF_BASE_SECONDS = 0.05
_BACKOFF_CAP_SECONDS = 0.4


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
        self._sleep = time.sleep
        self._urlopen = urllib.request.urlopen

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

    def get_binding(self, session_id: str) -> Mapping[str, Any] | None:
        """GET /api/fabric/v1/binding?session_id= — 404 means unbound (None)."""
        query = urllib.parse.urlencode({"session_id": session_id})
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
