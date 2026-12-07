"""MFP-043 — durable agent CRUD over DuckBrain's scoped record route.

Storage of record is DuckBrain's (two-system law). These tests prove the
plugin half: the contract fields, the local pre-checks that must fire BEFORE
any wire I/O, the persistence receipts, optimistic-concurrency refusal, the
soft-delete/delete-receipt round trip, and the wire shapes of
``/api/fabric/v1/scoped-records``.

AC coverage map (AC5 updated 2026-12-06 — the note under the map says what changed):
  AC1 record contract + storage ownership ....... test_record_contract_*
  AC2 remember -> record_id/revision/receipt .... test_remember_*
  AC3 update/forget semantics ................... test_update_*, test_forget_*
  AC4 no validation-only ok ..................... test_deprecated_write_*,
                                                  test_no_validate_call_on_tool_path
  AC5 live round trip ........................... WIRE PROVEN 2026-12-06 (note below);
                                                  agent-tool verb leg NOT proven here
  AC6 idempotency ............................... test_remember_is_idempotent,
                                                  test_changed_content_same_key_refused
  AC7 undeclared cross-project refused pre-wire .. test_undeclared_*
  AC8 oversize refused pre-wire ................. test_oversize_*
  AC9 suite/docs ................................ suite-wide + docs/full-memory-system.md

AC5 history, kept because it explains why this file has no live test. As landed
for MFP-043 (2026-12-05) the line read:

    AC5 live round trip ........................... NOT HERE (live :3000 predates
                                                    the route — reported, never faked)

That was true at landing: the daemon then running answered ``404
ROUTE_NOT_FOUND`` on ``/api/fabric/v1/scoped-records``, so there was nothing
honest to observe against it. It is no longer true. **Superseded 2026-12-06
(MFP-064):** a live battery drove the full round trip on five lane namespaces —
create 201 -> read 200 -> update 200 -> forget 200 -> read-after-forget 410 —
against a daemon that serves the route (``docs/evidence/MFP-047/live-rollout.md:34``;
5/5 PASS, with per-lane detail at lines 51, 68, 85 and 102 of the same file — the
report itself is ``docs/evidence/MFP-047/pilot-report.json``).

What that proves, and what it does not: the battery drives the scoped-record
route with raw ``urllib`` (``scripts/pilot_rollout.py:772-834``), so the WIRE
leg is live-proven. The AGENT-TOOL leg — ``fabric_remember`` /
``fabric_update`` / ``fabric_forget`` driven by a live agent session through
this plugin — is still *not* live-proven, and nothing in this file claims it:
the tests below exercise the tool verbs against a recording or scripted client,
never against :3000.
"""

from __future__ import annotations

import json
import re

import pytest

from memory_fabric import FabricRefused, FabricWireClient, WireUnavailable
from memory_fabric import record_contract as rc
from memory_fabric.client import FabricHttpClient
from memory_fabric.tools import copy_schemas, tool_names
from tests.conftest import RecordingWireClient, SCOPED_TAGS


def call(provider, name, **kwargs):
    return json.loads(provider.handle_tool_call(name, kwargs))


def _scoped(make_provider, client=None, **tags):
    client = client if client is not None else RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("crud-session", session_tags=dict(SCOPED_TAGS, **tags))
    return provider, client


# ---------------------------------------------------------------------------
# AC1 — the durable record contract (pure helpers; no I/O)
# ---------------------------------------------------------------------------


def test_record_contract_is_deterministic_canonical_json():
    # Same bytes DuckBrain's canonicalStringify produces: sorted keys, no
    # insignificant whitespace, literal UTF-8.
    assert rc.canonical_json({"b": 1, "a": [True, None, "é"]}) == (
        '{"a":[true,null,"é"],"b":1}'
    )
    assert rc.canonical_byte_length({"a": "é"}) == len('{"a":"é"}'.encode())


def test_record_contract_names_every_field_and_the_cap():
    assert rc.SCOPED_RECORDS_ROUTE == "/api/fabric/v1/scoped-records"
    assert rc.RECORD_MAX_CANONICAL_BYTES == 64 * 1024
    assert rc.DEFAULT_RECORD_KIND in rc.RECORD_KINDS
    assert "raw_note" in rc.RECORD_KINDS
    assert rc.RETENTION_CLASSES == ("ephemeral", "working", "durable")


def test_record_contract_cap_boundary():
    # A body at the cap is allowed; one canonical byte over is refused.
    base = {"content": "x"}
    over = rc.RECORD_MAX_CANONICAL_BYTES - rc.canonical_byte_length(base)
    at_cap = {"content": "x" * (1 + over)}
    assert rc.canonical_byte_length(at_cap) == rc.RECORD_MAX_CANONICAL_BYTES
    assert rc.over_cap(at_cap) is False
    assert rc.over_cap({"content": "x" * (2 + over)}) is True


def test_record_id_derivation_is_namespace_scoped_and_valid():
    keyed = rc.derive_record_id("ns-a", "my-key", "v1")
    assert keyed == rc.derive_record_id("ns-a", "my-key", "v1")
    assert keyed != rc.derive_record_id("ns-b", "my-key", "v1")
    # Same key + changed content is the SAME record (identity is the key).
    assert keyed == rc.derive_record_id("ns-a", "my-key", "v2")
    # A keyless write is content-addressed.
    keyless = rc.derive_record_id("ns-a", "", "hello")
    assert keyless == rc.derive_record_id("ns-a", "", "hello")
    assert keyless != rc.derive_record_id("ns-a", "", "hello!")
    assert rc.RECORD_ID_RE.fullmatch(keyed)


def test_expected_revision_and_sources_validation():
    assert rc.valid_expected_revision(1) is True
    for bad in (0, -1, True, "1", None, 1.0):
        assert rc.valid_expected_revision(bad) is False
    sources, error = rc.clean_sources([{"uri": "a", "snapshot_hash": "b"}])
    assert error == "" and sources == [{"uri": "a", "snapshot_hash": "b"}]
    _, error = rc.clean_sources([{"uri": "a"}])
    assert "snapshot_hash" in error
    _, error = rc.clean_sources("nope")
    assert error


def test_tool_schemas_expose_the_durable_verbs():
    names = tool_names()
    for name in ("fabric_remember", "fabric_update", "fabric_forget", "fabric_recall"):
        assert name in names
    by_name = {schema["name"]: schema for schema in copy_schemas()}
    remember = by_name["fabric_remember"]
    legacy = by_name["fabric_write"]
    assert "persist" in str(remember["description"]).lower()
    assert "deprecated" in str(legacy["description"]).lower()
    # remember only requires content: the key is optional (content-addressed).
    assert list(remember["parameters"]["required"]) == ["content"]


# ---------------------------------------------------------------------------
# AC2 — remember writes through the scoped route and returns real receipts
# ---------------------------------------------------------------------------


def test_remember_persists_and_returns_the_record_contract(make_provider):
    provider, client = _scoped(make_provider)
    result = call(
        provider,
        "fabric_remember",
        key="decision-1",
        content="Mount DuckBrain rows, never copy them",
        kind="concept",
        sources=[
            {"uri": "duckbrain://ns/acme/rows/1", "snapshot_hash": "sha256:abc123"}
        ],
    )
    assert result["status"] == "ok" and result["ok"] is True
    assert result["persisted"] is True
    assert result["namespace"] == "proj-acme"
    assert result["revision"] == 1
    assert isinstance(result["receipt_id"], str) and result["receipt_id"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,128}", result["record_id"])

    (write,) = client.calls_of("scoped_record")
    assert write["method"] == "POST"
    body = write["body"]
    assert body["project_ns"] == "proj-acme"
    assert body["project"] == "proj-acme"
    assert body["id"] == result["record_id"]
    assert body["key"] == "decision-1"
    assert body["kind"] == "concept"
    assert body["domain"] == "concept"
    assert body["content"] == "Mount DuckBrain rows, never copy them"
    assert body["actor"] == "plugin"
    # The store row carries the EFFECTIVE session identity (thread-distinct).
    assert body["session"].startswith("crud-session")
    assert body["sources"][0]["snapshot_hash"] == "sha256:abc123"


def test_remember_without_a_key_is_content_addressed(make_provider):
    provider, _client = _scoped(make_provider)
    first = call(provider, "fabric_remember", content="same fact")
    second = call(provider, "fabric_remember", content="same fact")
    other = call(provider, "fabric_remember", content="different fact")
    assert first["persisted"] and second["persisted"] and other["persisted"]
    assert first["record_id"] == second["record_id"]
    assert first["record_id"] != other["record_id"]


def test_remember_into_a_declared_project_is_allowed(make_provider):
    provider, client = _scoped(make_provider, projects="proj-beta")
    result = call(
        provider, "fabric_remember", key="k", content="beta note", project="proj-beta"
    )
    assert result["status"] == "ok" and result["namespace"] == "proj-beta"
    assert client.calls_of("scoped_record")[-1]["namespace"] == "proj-beta"


def test_scope_is_an_alias_for_the_project_target(make_provider):
    provider, client = _scoped(make_provider, projects="proj-beta")
    result = call(
        provider, "fabric_remember", key="k", content="beta note", scope="proj-beta"
    )
    assert result["status"] == "ok" and result["namespace"] == "proj-beta"
    # ... and an UNDECLARED scope is refused exactly like an undeclared project.
    before = len(client.calls)
    refused = call(
        provider, "fabric_remember", key="k", content="x", scope="proj-gamma"
    )
    assert refused["reason"] == "UNDECLARED_NAMESPACE"
    assert len(client.calls) == before


def test_ttl_is_refused_rather_than_silently_ignored(make_provider):
    provider, client = _scoped(make_provider)
    before = len(client.calls)
    result = call(provider, "fabric_remember", key="k", content="x", ttl="7d")
    assert result["status"] == "refused"
    assert result["code"] == "TTL_NOT_SUPPORTED"
    assert result["persisted"] is False
    assert len(client.calls) == before


def test_remember_kind_outside_the_enum_is_refused_pre_wire(make_provider):
    provider, client = _scoped(make_provider)
    before = len(client.calls)  # initialize() already did its T0 reads
    result = call(provider, "fabric_remember", key="k", content="x", kind="opinion")
    assert result["status"] == "refused"
    assert result["code"] == "KIND_NOT_IN_ENUM"
    assert result["persisted"] is False
    assert len(client.calls) == before


def test_remember_with_a_bad_source_is_refused_pre_wire(make_provider):
    provider, client = _scoped(make_provider)
    before = len(client.calls)
    result = call(
        provider, "fabric_remember", key="k", content="x", sources=[{"uri": "only-uri"}]
    )
    assert result["status"] == "refused"
    assert result["code"] == "SNAPSHOT_CITATION_MISSING"
    assert len(client.calls) == before


# ---------------------------------------------------------------------------
# AC3 — revision-checked update, tombstoning forget, recall distinguishes both
# ---------------------------------------------------------------------------


def test_update_requires_expected_revision_pre_wire(make_provider):
    provider, client = _scoped(make_provider)
    before = len(client.calls)
    result = call(provider, "fabric_update", record_id="rec_x", content="new")
    assert result["status"] == "refused"
    assert result["code"] == "EXPECTED_REVISION_REQUIRED"
    assert result["persisted"] is False
    assert len(client.calls) == before


def test_update_at_the_expected_revision_advances_and_receipts(make_provider):
    provider, _client = _scoped(make_provider)
    created = call(provider, "fabric_remember", key="k", content="v1")
    updated = call(
        provider,
        "fabric_update",
        record_id=created["record_id"],
        content="v2",
        expected_revision=created["revision"],
        reason="correction",
    )
    assert updated["status"] == "ok" and updated["persisted"] is True
    assert updated["revision"] == 2
    assert updated["receipt_id"] != created["receipt_id"]
    recalled = call(provider, "fabric_recall", record_id=created["record_id"])
    assert recalled["status"] == "ok"
    assert recalled["record"]["content"] == "v2"
    assert recalled["record"]["revision"] == 2


def test_stale_revision_is_a_machine_readable_conflict_with_no_mutation(make_provider):
    provider, _client = _scoped(make_provider)
    created = call(provider, "fabric_remember", key="k", content="v1")
    call(
        provider,
        "fabric_update",
        record_id=created["record_id"],
        content="v2",
        expected_revision=1,
    )
    stale = call(
        provider,
        "fabric_update",
        record_id=created["record_id"],
        content="v3",
        expected_revision=1,
    )
    assert stale["status"] == "conflict"
    assert stale["code"] == "REVISION_CONFLICT"
    assert stale["persisted"] is False
    recalled = call(provider, "fabric_recall", record_id=created["record_id"])
    assert recalled["record"]["content"] == "v2"  # unchanged
    assert recalled["record"]["revision"] == 2


def test_forget_returns_a_delete_receipt_and_recall_reports_deleted(make_provider):
    provider, _client = _scoped(make_provider)
    created = call(provider, "fabric_remember", key="k", content="v1")
    forgotten = call(
        provider,
        "fabric_forget",
        record_id=created["record_id"],
        expected_revision=1,
        reason="owner asked",
    )
    assert forgotten["status"] == "ok"
    assert forgotten["persisted"] is True
    assert forgotten["tombstone"] is True
    assert forgotten["hard_deleted"] is False
    assert isinstance(forgotten["receipt_id"], str) and forgotten["receipt_id"]

    recalled = call(provider, "fabric_recall", record_id=created["record_id"])
    assert recalled["status"] == "deleted"
    assert recalled["absent"] is True
    assert recalled["tombstone"] is True

    never = call(provider, "fabric_recall", record_id="rec_never_existed")
    assert never["status"] == "absent"
    assert never["absent"] is True
    assert never["tombstone"] is False


def test_forget_with_a_stale_revision_is_refused(make_provider):
    provider, _client = _scoped(make_provider)
    created = call(provider, "fabric_remember", key="k", content="v1")
    call(
        provider,
        "fabric_update",
        record_id=created["record_id"],
        content="v2",
        expected_revision=1,
    )
    stale = call(
        provider,
        "fabric_forget",
        record_id=created["record_id"],
        expected_revision=1,
    )
    assert stale["status"] == "conflict"
    assert stale["code"] == "REVISION_CONFLICT"
    assert stale["persisted"] is False


# ---------------------------------------------------------------------------
# AC4 — no validation-only success anywhere on the tool surface
# ---------------------------------------------------------------------------


def test_deprecated_write_alias_persists_instead_of_validating(make_provider):
    provider, client = _scoped(make_provider)
    result = call(provider, "fabric_write", content="legacy caller")
    assert result["status"] == "ok"
    assert result["persisted"] is True
    assert client.calls_of("validate_record") == []
    assert len(client.calls_of("scoped_record")) == 1


def test_deprecated_write_never_claims_ok_without_persisting(make_provider):
    provider = make_provider(client=FabricWireClient())  # stub: always unavailable
    provider.initialize("crud-unavailable", session_tags=dict(SCOPED_TAGS))
    result = call(provider, "fabric_write", content="x")
    assert result["status"] == "unavailable"
    assert result["ok"] is False
    assert result["persisted"] is False


def test_no_validate_call_on_any_write_tool_path():
    """Source-level guard: the CRUD verbs never call the validate-only verb."""
    import inspect

    from memory_fabric.controller import MemoryFabricProvider

    source = inspect.getsource(MemoryFabricProvider._tool_crud)
    assert "validate_record" not in source
    # The validation-only tool method is gone entirely (no ok from it).
    assert not hasattr(MemoryFabricProvider, "_tool_write")


def test_source_grep_finds_no_validation_only_ok_path():
    """AC4 grep: no validate-only success status survives in the controller."""
    from pathlib import Path

    import memory_fabric.controller as controller_module

    text = Path(controller_module.__file__).read_text(encoding="utf-8")
    assert '"status": "validated"' not in text
    crud = text.split("def _tool_crud", 1)[1]
    assert "validate_record" not in crud
    # validate_record survives ONLY as the documented on_memory_write pre-flight.
    assert text.count("self._client.validate_record(") == 1


def test_every_failure_shape_carries_persisted_false(make_provider):
    provider, _client = _scoped(make_provider)
    outcomes = [
        call(provider, "fabric_remember", content=""),
        call(provider, "fabric_remember", content="x", kind="bogus"),
        call(provider, "fabric_update", record_id="rec_x", content="y"),
        call(provider, "fabric_recall", record_id="not a valid id"),
        call(provider, "fabric_forget", record_id="rec_x"),
    ]
    for outcome in outcomes:
        assert outcome["ok"] is False
        assert outcome["persisted"] is False
        assert outcome["status"] != "ok"


def test_unscoped_session_quarantines_every_crud_verb(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("unscoped-session")  # no tags: fail-closed
    for name, args in (
        ("fabric_remember", {"content": "x"}),
        (
            "fabric_update",
            {"record_id": "rec_x", "content": "y", "expected_revision": 1},
        ),
        ("fabric_forget", {"record_id": "rec_x", "expected_revision": 1}),
        ("fabric_recall", {"record_id": "rec_x"}),
        ("fabric_write", {"content": "x"}),
    ):
        result = call(provider, name, **args)
        assert result["status"] == "quarantined", name
        assert result["persisted"] is False
    assert client.calls == []


# ---------------------------------------------------------------------------
# AC6 — idempotency: identical content replays, changed content is refused
# ---------------------------------------------------------------------------


def test_remember_is_idempotent_for_the_same_key_and_content(make_provider):
    provider, client = _scoped(make_provider)
    first = call(provider, "fabric_remember", key="k", content="fact")
    second = call(provider, "fabric_remember", key="k", content="fact")
    assert first["record_id"] == second["record_id"]
    assert first["revision"] == second["revision"] == 1
    assert first["receipt_id"] == second["receipt_id"]
    # Both calls carry the same derived identity, so the store can replay.
    assert len(client.calls_of("scoped_record")) == 2


def test_changed_content_under_the_same_key_is_refused_without_expected_revision(
    make_provider,
):
    provider, client = _scoped(make_provider)
    created = call(provider, "fabric_remember", key="k", content="v1")
    client.scoped_conflicts["POST"] = "RECORD_EXISTS"  # the store's guard
    changed = call(provider, "fabric_remember", key="k", content="v2")
    assert changed["status"] == "conflict"
    assert changed["code"] == "RECORD_EXISTS"
    assert changed["persisted"] is False
    # The record is untouched.
    recalled = call(provider, "fabric_recall", record_id=created["record_id"])
    assert recalled["record"]["content"] == "v1"


# ---------------------------------------------------------------------------
# AC7 / AC8 — local refusals BEFORE any wire I/O
# ---------------------------------------------------------------------------


def test_undeclared_cross_project_write_is_refused_before_wire_io(make_provider):
    provider, client = _scoped(make_provider, projects="proj-beta")
    before = len(client.calls)
    for name, args in (
        ("fabric_remember", {"content": "x", "project": "proj-gamma"}),
        ("fabric_recall", {"record_id": "rec_x", "project": "proj-gamma"}),
        (
            "fabric_update",
            {
                "record_id": "rec_x",
                "content": "y",
                "expected_revision": 1,
                "project": "proj-gamma",
            },
        ),
    ):
        result = call(provider, name, **args)
        assert result["status"] == "refused", name
        assert result["reason"] == "UNDECLARED_NAMESPACE"
        assert result["persisted"] is False
    assert len(client.calls) == before


def test_oversize_record_is_refused_before_wire_io(make_provider):
    provider, client = _scoped(make_provider)
    before = len(client.calls)
    huge = "x" * (rc.RECORD_MAX_CANONICAL_BYTES + 1)
    result = call(provider, "fabric_remember", key="k", content=huge)
    assert result["status"] == "refused"
    assert result["code"] == "SIZE_OVER_CAP"
    assert result["persisted"] is False
    assert result["cap"] == rc.RECORD_MAX_CANONICAL_BYTES
    assert len(client.calls) == before


def test_oversize_update_is_refused_before_wire_io(make_provider):
    provider, client = _scoped(make_provider)
    created = call(provider, "fabric_remember", key="k", content="v1")
    before = len(client.calls)
    result = call(
        provider,
        "fabric_update",
        record_id=created["record_id"],
        content="y" * (rc.RECORD_MAX_CANONICAL_BYTES + 1),
        expected_revision=1,
    )
    assert result["code"] == "SIZE_OVER_CAP"
    assert len(client.calls) == before


class _ScopedRefusalWire:
    """Scripted wire: mounts answer benignly, a RECORD write is refused.

    Lets a test prove how the plugin reports a refusal that came BACK FROM THE
    SERVER (the layer that holds the record), as opposed to one it made itself.
    Only a body carrying ``content`` is treated as a record write — the cold
    binding applies through the same route with a ``mounts`` envelope.
    """

    def __init__(self, status: int, payload: dict[str, object]) -> None:
        self.refusal = (status, payload)
        self.calls: list[dict] = []

    def __call__(self, method, url, data, headers):
        body = json.loads(data or b"{}")
        self.calls.append({"method": method, "url": url, "body": body})
        if method == "POST" and url.endswith("/scoped-records") and "content" in body:
            status, payload = self.refusal
        else:
            status, payload = 200, {"ok": True}
        return status, json.dumps(payload).encode()


def test_server_side_size_refusal_is_reported_as_a_refusal(make_provider):
    """MFP-055: a server SIZE_OVER_CAP is a refusal, never "unavailable".

    The plugin's own cap is the pre-wire shield, but the server is the
    authority; if it refuses, the tool must keep the machine-readable code and
    the HTTP status instead of degrading it into a transport failure.
    """
    client = FabricHttpClient(
        base_url="http://127.0.0.1:3000", api_key="k", max_attempts=1
    )
    exchange = _ScopedRefusalWire(
        400,
        {
            "error": "record is 69815 canonical bytes (cap 65536)",
            "code": "SIZE_OVER_CAP",
        },
    )
    client._exchange = exchange
    client._sleep = lambda _s: None
    provider = make_provider(client=client)
    provider.initialize("crud-server-refusal", session_tags=dict(SCOPED_TAGS))

    result = call(provider, "fabric_remember", key="k", content="small record")
    assert result["status"] == "refused"
    assert result["ok"] is False
    assert result["persisted"] is False
    assert result["code"] == "SIZE_OVER_CAP"
    assert result["http_status"] == 400
    assert "SIZE_OVER_CAP" in result["error"]
    posts = [c for c in exchange.calls if "content" in c["body"]]
    assert len(posts) == 1  # the refusal was a single, un-retried attempt


# ---------------------------------------------------------------------------
# wire shapes of /api/fabric/v1/scoped-records (transport, no sockets)
# ---------------------------------------------------------------------------


class _ScriptedExchange:
    """Swap FabricHttpClient._exchange for a recording, scripted wire."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, data, headers):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "body": json.loads(data or b"{}"),
                "headers": headers,
            }
        )
        status, payload = self.responses.pop(0)
        return status, json.dumps(payload).encode()


def _wire(responses):
    client = FabricHttpClient(
        base_url="http://127.0.0.1:3000", api_key="k", max_attempts=1
    )
    exchange = _ScriptedExchange(responses)
    client._exchange = exchange
    client._sleep = lambda _s: None
    return client, exchange


def test_wire_create_uses_the_scoped_route_with_version_and_auth():
    client, exchange = _wire(
        [
            (
                201,
                {
                    "record_id": "rec_a",
                    "namespace": "ns",
                    "revision": 1,
                    "receipt_id": "r1",
                    "persisted": True,
                },
            )
        ]
    )
    result = client.scoped_record(
        "POST", "ns", "rec_a", {"project_ns": "ns", "id": "rec_a", "content": "x"}
    )
    assert result["persisted"] is True
    (request,) = exchange.calls
    assert request["method"] == "POST"
    assert request["url"] == "http://127.0.0.1:3000/api/fabric/v1/scoped-records"
    assert request["headers"]["X-Fabric-Version"] == "1"
    assert request["headers"]["x-api-key"] == "k"
    assert request["headers"]["Idempotency-Key"]
    assert request["body"]["project_ns"] == "ns"


def test_wire_update_and_delete_carry_the_namespace_query_and_revision():
    client, exchange = _wire(
        [
            (
                200,
                {
                    "record_id": "rec_a",
                    "namespace": "ns",
                    "revision": 2,
                    "receipt_id": "r2",
                    "persisted": True,
                },
            ),
            (
                200,
                {
                    "record_id": "rec_a",
                    "namespace": "ns",
                    "revision": 3,
                    "receipt_id": "r3",
                    "persisted": True,
                    "tombstone": True,
                },
            ),
        ]
    )
    client.scoped_record(
        "PATCH", "ns", "rec_a", {"expected_revision": 1, "content": "y"}
    )
    client.scoped_record("DELETE", "ns", "rec_a", {"expected_revision": 2})
    patch, delete = exchange.calls
    assert patch["method"] == "PATCH"
    assert patch["url"].endswith("/scoped-records/rec_a?namespace=ns")
    assert patch["body"]["expected_revision"] == 1
    assert delete["method"] == "DELETE"
    assert delete["body"]["expected_revision"] == 2


def test_wire_recall_maps_absent_tombstone_and_route_missing():
    # 200 -> the stored record
    client, _ = _wire([(200, {"record_id": "rec_a", "content": "x", "revision": 2})])
    assert client.scoped_record("GET", "ns", "rec_a")["content"] == "x"

    # 404 RECORD_NOT_FOUND -> absent, NOT an error
    client, _ = _wire(
        [(404, {"error": "Record not found", "code": "RECORD_NOT_FOUND"})]
    )
    absent = client.scoped_record("GET", "ns", "rec_missing")
    assert absent["absent"] is True and absent["tombstone"] is False

    # 410 RECORD_DELETED -> absent + tombstone (distinguishable from never-existed)
    client, _ = _wire(
        [
            (
                410,
                {
                    "error": "Record deleted",
                    "code": "RECORD_DELETED",
                    "record_id": "rec_a",
                    "revision": 3,
                },
            )
        ]
    )
    deleted = client.scoped_record("GET", "ns", "rec_a")
    assert deleted["absent"] is True and deleted["tombstone"] is True
    assert deleted["revision"] == 3

    # 404 ROUTE_NOT_FOUND -> a route-missing daemon, never "no record". This is a
    # classification rule, not a live-state claim: the live :3000 daemon has served
    # the route since 2026-12-06 (docs/evidence/MFP-047/live-rollout.md:34).
    client, _ = _wire(
        [(404, {"error": "Route GET ... not found", "code": "ROUTE_NOT_FOUND"})]
    )
    with pytest.raises(WireUnavailable) as excinfo:
        client.scoped_record("GET", "ns", "rec_a")
    assert "ROUTE_NOT_FOUND" in excinfo.value.reason


def test_wire_conflict_is_a_typed_refusal_with_the_store_code():
    client, _ = _wire([(409, {"error": "stale", "code": "REVISION_CONFLICT"})])
    with pytest.raises(FabricRefused) as excinfo:
        client.scoped_record(
            "PATCH", "ns", "rec_a", {"expected_revision": 9, "content": "z"}
        )
    assert excinfo.value.code == "REVISION_CONFLICT"
    assert excinfo.value.status == 409
