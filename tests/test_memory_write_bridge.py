"""MFP-015: the built-in memory-write bridge (``on_memory_write``) contract.

Hermetic: the RecordingWireClient doubles the wire, the ``no_network`` audit
hook is available, and nothing here touches storage (the bridge is a
``records:validate`` PRE-FLIGHT only — two-system law).
"""

from __future__ import annotations

import hashlib
import inspect
import logging

from tests.conftest import RecordingWireClient, SCOPED_TAGS

CONTENT = "a committed fact"
PREVIOUS = "the prior committed version"
TARGET = "memory://notes/1"


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def _scoped_provider(make_provider, fail_verbs=()):
    client = RecordingWireClient(fail_verbs=fail_verbs)
    provider = make_provider(client=client)
    provider.initialize("sess-write", session_tags=dict(SCOPED_TAGS))
    return provider, client


def test_scoped_bridge_sends_exactly_one_validate_record(make_provider):
    provider, client = _scoped_provider(make_provider)
    before = len(client.calls)

    provider.on_memory_write("write", TARGET, CONTENT, None)

    new_calls = client.calls[before:]
    assert [verb for verb, _payload in new_calls] == ["validate_record"]
    payload = new_calls[0][1]
    assert payload["record"] == {"content": CONTENT}
    assert payload["kind"] == "raw_note"  # the call's default
    assert payload["project"] == "proj-acme"  # from the GRADED tag, never guessed
    assert payload["actor"] == "plugin"
    assert payload["sources"] == [{"uri": TARGET, "snapshot_hash": _hash(CONTENT)}]
    # success is silent: no degraded surface, no state change, and no wire
    # call of any other verb FROM THE HOOK (the T0 receipt came from
    # initialize, before `before`).
    assert provider.degraded_reason == ""
    assert all(verb == "validate_record" for verb, _payload in client.calls[before:])


def test_kind_and_snapshot_follow_the_committed_metadata(make_provider):
    provider, client = _scoped_provider(make_provider)

    provider.on_memory_write(
        "replace", TARGET, CONTENT, {"kind": "concept", "previous_content": PREVIOUS}
    )

    payload = client.calls_of("validate_record")[-1]
    assert payload["kind"] == "concept"  # a metadata kind is honored
    assert payload["sources"] == [{"uri": TARGET, "snapshot_hash": _hash(PREVIOUS)}]


def test_previous_content_is_taken_from_committed_metadata_only(make_provider):
    provider, client = _scoped_provider(make_provider)

    # committed metadata wins: the snapshot hash changes with it
    provider.on_memory_write("replace", TARGET, CONTENT, {"previous_content": PREVIOUS})
    with_meta = client.calls_of("validate_record")[-1]["sources"][0]["snapshot_hash"]
    assert with_meta == _hash(PREVIOUS)

    # absent metadata: content hash — a previous hash is never invented
    provider.on_memory_write("write", TARGET, CONTENT, None)
    without_meta = client.calls_of("validate_record")[-1]["sources"][0]["snapshot_hash"]
    assert without_meta == _hash(CONTENT)
    assert without_meta != with_meta

    # untrusted metadata SHAPES contribute nothing: non-mapping metadata,
    # an empty-string previous_content, and a non-string value all fall
    # back to the content hash instead of minting a previous hash.
    for untrusted in (
        "previous_content as a bare string arg shape",
        {"previous_content": ""},
        {"previous_content": ["list"], "kind": "concept"},
    ):
        provider.on_memory_write("replace", TARGET, CONTENT, untrusted)
        fallback = client.calls_of("validate_record")[-1]["sources"][0]["snapshot_hash"]
        assert fallback == _hash(CONTENT), untrusted

    # structural proof: the ABC signature has NO channel (no old_text arg, no
    # **kwargs) through which an args-side previous_content could ever arrive.
    # (inspect drops `self` on the bound method.)
    params = list(inspect.signature(provider.on_memory_write).parameters)
    assert params == ["action", "target", "content", "metadata"]


def test_unscoped_hook_is_a_silent_quarantine(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-q")  # unscoped (fail-closed law)
    grade_before = provider.session_grade

    provider.on_memory_write("replace", TARGET, CONTENT, {"previous_content": PREVIOUS})

    assert client.calls == []  # zero wire calls of any verb
    assert provider.degraded_reason == ""  # no state mutation at all
    assert provider.session_grade is grade_before
    assert provider.system_base == ""

    # a parked (disabled) provider is equally silent
    parked_client = RecordingWireClient()
    parked = make_provider(client=parked_client, enabled=False)
    parked.initialize("sess-parked")
    parked.on_memory_write("write", TARGET, CONTENT, None)
    assert parked_client.calls == []


def test_wire_unavailable_degrades_without_raising_or_touching_mounts(make_provider):
    provider, client = _scoped_provider(make_provider, fail_verbs=("validate_record",))
    mounts_before = tuple(m.view() for m in provider.mount_entries)

    provider.on_memory_write("replace", TARGET, CONTENT, {"previous_content": PREVIOUS})

    # surfaced like every other verb, never raised
    assert "validate_record" in provider.degraded_reason
    assert provider.stats()["degraded_reason"] == provider.degraded_reason
    # ONE pre-flight attempt (no retry storm) and mount state is untouched
    assert len(client.calls_of("validate_record")) == 1
    assert tuple(m.view() for m in provider.mount_entries) == mounts_before


def test_payloads_never_reach_the_logs(caplog, make_provider):
    provider, _client = _scoped_provider(make_provider)

    with caplog.at_level(logging.DEBUG, logger="memory_fabric"):
        provider.on_memory_write(
            "replace", TARGET, CONTENT, {"previous_content": PREVIOUS}
        )
        provider.on_memory_write("write", TARGET, CONTENT, None)

    joined = "\n".join(repr(record) for record in caplog.records)
    assert CONTENT not in joined
    assert PREVIOUS not in joined
