"""Wire client stub: every verb is a typed, fail-closed refusal with no I/O.

MFP-003 replaces this with the real /api/fabric/v1 client; the skeleton's job
is to prove the seams refuse deterministically and never touch the network.
"""

from __future__ import annotations

import json

import pytest

from memory_fabric import FabricWireClient, WireUnavailable

from tests.conftest import RecordingWireClient, SCOPED_TAGS


@pytest.mark.parametrize(
    "verb,args",
    [
        ("apply_mounts", {"session_id": "s", "turn": 0}),
        ("get_binding", {"session_id": "s"}),
        (
            "validate_record",
            {"record": {"content": "x"}, "kind": "concept", "project": "p"},
        ),
        ("append_receipt", {"receipt": {"session_id": "s", "turn": 0}}),
    ],
)
def test_stub_verbs_raise_typed_unavailable(verb, args):
    client = FabricWireClient()
    with pytest.raises(WireUnavailable) as excinfo:
        getattr(client, verb)(**args)
    assert excinfo.value.verb == verb
    assert "stub" in excinfo.value.reason
    assert isinstance(excinfo.value, Exception)


def test_stub_is_network_free(no_network):
    client = FabricWireClient()
    for verb, args in (
        ("apply_mounts", {"session_id": "s", "turn": 0}),
        ("get_binding", {"session_id": "s"}),
        ("validate_record", {"record": {}, "kind": "concept", "project": "p"}),
        ("append_receipt", {"receipt": {}}),
    ):
        with pytest.raises(WireUnavailable):
            getattr(client, verb)(**args)
    assert no_network.hits == []


def test_controller_catches_stub_and_degrades_without_raising(make_provider):
    provider = make_provider(client=FabricWireClient())
    provider.initialize("sess-stub", session_tags=dict(SCOPED_TAGS))
    # no exception escaped initialize; the state is explicit
    assert provider.degraded_reason.startswith("apply_mounts")
    status = json.loads(provider.handle_tool_call(name="fabric_status"))
    assert status["ok"] is True
    assert status["degraded_reason"]
    assert all(m["status"] == "unapplied" for m in status["mounts"])


def test_receipt_failure_is_a_gap_not_a_turn_failure(make_provider):
    """Mounts succeed, receipts unavailable: the session keeps its applied
    mounts and records the receipt gap (status surface, not a failure)."""
    client = RecordingWireClient(fail_verbs=("append_receipt",))
    provider = make_provider(client=client)
    provider.initialize("sess-gap", session_tags=dict(SCOPED_TAGS))

    assert all(m.status == "applied" for m in provider.mount_entries)
    assert provider.stats()["receipt_gaps"] == 1
    assert "append_receipt" in provider.degraded_reason
