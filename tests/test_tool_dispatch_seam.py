"""MFP-011: handle_tool_call matches the deployed manager call shape.

The deployed ``MemoryProvider`` ABC declares
``handle_tool_call(self, tool_name: str, args: dict[str, Any], **kwargs) -> str``
and the Hermes manager invokes it POSITIONALLY with provider scope in kwargs
(``handle_tool_call('<tool>', {args}, profile=...)``). These tests pin the
seam: positional tool-name resolution (and its kwarg fallbacks), the
args/kwargs scope merge with the resolved name protected, and a JSON-string
return on every outcome path (ok / refused / quarantined).
"""

from __future__ import annotations

import json

from tests.conftest import RecordingWireClient, SCOPED_TAGS


def _scoped_provider(make_provider, client=None):
    provider = make_provider(client=client or RecordingWireClient())
    provider.initialize("sess-seam", session_tags=dict(SCOPED_TAGS))
    return provider


def test_manager_positional_shape_returns_json_ok(make_provider):
    provider = _scoped_provider(make_provider)
    result = provider.handle_tool_call(
        "fabric_status", {"session_id": "s"}, profile="coding"
    )
    assert isinstance(result, str)
    parsed = json.loads(result)
    assert parsed["ok"] is True
    assert parsed["status"] == "ok"
    assert parsed["tool"] == "fabric_status"


def test_tool_name_resolution_sources_agree(make_provider):
    provider = _scoped_provider(make_provider)
    results = [
        json.loads(provider.handle_tool_call("fabric_status")),  # positional
        json.loads(provider.handle_tool_call(name="fabric_status")),  # kwargs name=
        json.loads(provider.handle_tool_call(tool="fabric_status")),  # kwargs tool=
        json.loads(provider.handle_tool_call(tool_name="fabric_status")),
    ]
    for parsed in results:
        assert parsed["ok"] is True
        assert parsed["tool"] == "fabric_status"
    assert results[0] == results[1] == results[2] == results[3]


def test_args_cannot_override_the_resolved_tool_name(make_provider):
    provider = _scoped_provider(make_provider)
    parsed = json.loads(
        provider.handle_tool_call(
            "fabric_status", {"name": "fabric_write", "tool": "fabric_nope"}
        )
    )
    # the resolved positional name wins; stale args name/tool fields are ignored
    assert parsed["tool"] == "fabric_status"
    assert parsed["status"] == "ok"


def test_unknown_tool_name_is_a_json_refusal_string(make_provider):
    provider = _scoped_provider(make_provider)
    result = provider.handle_tool_call("fabric_nope")
    assert isinstance(result, str)
    parsed = json.loads(result)
    assert parsed["ok"] is False
    assert parsed["status"] == "refused"
    assert "fabric_nope" in parsed["error"]


def test_scoped_mount_through_positional_shape_reaches_the_wire(make_provider):
    client = RecordingWireClient()
    provider = _scoped_provider(make_provider, client=client)
    result = provider.handle_tool_call(
        "fabric_mount",
        {"uri": "duckbrain://seam", "layer_id": "L2-project"},
        profile="coding",
    )
    parsed = json.loads(result)
    assert parsed["ok"] is True
    assert parsed["tool"] == "fabric_mount"
    assert parsed["mount"]["status"] == "applied"
    assert any(m.uri == "duckbrain://seam" for m in provider.mount_entries)
    # args carried the tool's own arguments to the wire (T0 mounts ran first
    # at initialize; the LAST apply_mounts transaction is this manual mount)
    manual = client.calls_of("apply_mounts")[-1]
    assert manual["trigger"] == "manual"
    assert manual["mounts"][0]["uri"] == "duckbrain://seam"


def test_quarantined_write_is_a_json_string(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-seam-q")  # unscoped: fail-closed
    result = provider.handle_tool_call(
        "fabric_write", {"content": "a fact", "kind": "concept"}, profile="coding"
    )
    assert isinstance(result, str)
    parsed = json.loads(result)
    assert parsed["status"] == "quarantined"
    assert parsed["ok"] is False
    assert "fail-closed" in parsed["error"]
    assert client.calls == []  # quarantined writes never reach the wire
