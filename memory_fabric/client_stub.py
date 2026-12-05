"""Minimal fail-closed wire client stub for the Memory Fabric plugin.

MFP-003 builds the real ``/api/fabric/v1`` client (HTTP JSON on DuckBrain
:3000 behind ``x-api-key``, ``X-Fabric-Version: 1``, flat error envelope,
Idempotency-Key, retryable 503 ``SERIALIZER_LOCKED``, degrade-to-deterministic).
The skeleton needs the SEAMS, not the transport: every verb raises a typed
:class:`WireUnavailable` — deterministic, no I/O, no retry storm (retry policy
is the MFP-003 client's job, not the controller's).

Two-system law: this client never persists anything locally. Storage belongs
to DuckBrain; the only thing this module owns is the typed refusal.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional

STUB_REASON = (
    "wire client stub: no transport (MFP-003 builds the /api/fabric/v1 client)"
)


class WireUnavailable(Exception):
    """Typed unavailable result for a fabric wire verb.

    Never surfaces as a turn-blocking error: the controller catches it and
    degrades to deterministic-only for the turn (a configured-but-unreachable
    backend is a NORMAL state, not a failure).
    """

    def __init__(self, verb: str, reason: str = STUB_REASON) -> None:
        self.verb = verb
        self.reason = reason
        super().__init__(f"{verb}: {reason}")


class FabricWireClient:
    """Fail-closed stub: every verb raises :class:`WireUnavailable`.

    No socket, no http, no persistence — safe to construct and call anywhere,
    including tests that assert network-freedom.
    """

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
        """POST /api/fabric/v1/mounts — server-side deltas, one transaction."""
        raise WireUnavailable("apply_mounts")

    def get_binding(
        self, session_id: str, project_ns: str = ""
    ) -> Optional[Mapping[str, Any]]:
        """GET /api/fabric/v1/binding?session_id=[&project_ns=] — 404 means unbound."""
        raise WireUnavailable("get_binding")

    def validate_record(
        self,
        record: Mapping[str, Any],
        *,
        kind: str,
        project: str,
        sources: Iterable[Mapping[str, Any]] = (),
        actor: str = "plugin",
    ) -> Mapping[str, Any]:
        """POST /api/fabric/v1/records:validate — pre-flight verb only."""
        raise WireUnavailable("validate_record")

    def scoped_record(
        self,
        method: str,
        namespace: str,
        record_id: str,
        body: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        """``/api/fabric/v1/scoped-records`` — create/recall/update/tombstone."""
        raise WireUnavailable("scoped_record")

    def append_receipt(
        self, receipt: Mapping[str, Any], **extra: Any
    ) -> Mapping[str, Any]:
        """POST /api/fabric/v1/receipts — new-family fabric receipt ledger."""
        raise WireUnavailable("append_receipt")
