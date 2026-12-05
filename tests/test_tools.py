"""Tool contract: every exposed name is fabric_*; handle_tool_call follows the
deployed ABC call shape (tool_name, args, **kwargs) -> JSON string; unscoped
writes are quarantined (fail-closed)."""

from __future__ import annotations

import json

from memory_fabric import FabricWireClient, TOOL_SCHEMAS, tool_names

from tests.conftest import RecordingWireClient, SCOPED_TAGS


def test_every_tool_name_starts_with_fabric_prefix():
    names = tool_names()
    assert names, "the plugin must expose at least one tool"
    assert all(name.startswith("fabric_") for name in names)
    assert len(set(names)) == len(names)
    # schemas and names stay in lockstep
    assert tuple(s["name"] for s in TOOL_SCHEMAS) == names


def test_handle_tool_call_accepts_arbitrary_unknown_kwargs(make_provider):
    provider = make_provider(client=RecordingWireClient())
    provider.initialize("sess-tools", session_tags=dict(SCOPED_TAGS))

    result = json.loads(
        provider.handle_tool_call(
            name="fabric_status",
            totally_unknown_kwarg=object(),
            another="value",
            nested={"a": 1},
        )
    )
    assert result["status"] == "ok"
    assert result["tool"] == "fabric_status"
    assert result["scoped"] is True


def test_unknown_tool_name_is_a_typed_refusal(make_provider):
    provider = make_provider(client=RecordingWireClient())
    result = json.loads(provider.handle_tool_call(name="fabric_nope"))
    assert result["status"] == "refused"
    assert result["ok"] is False
    assert "fabric_nope" in result["error"]

    # no name at all is also a refusal, never an exception
    assert json.loads(provider.handle_tool_call())["status"] == "refused"


def test_unscoped_writes_are_quarantined(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-q")  # unscoped

    result = json.loads(
        provider.handle_tool_call(
            name="fabric_write", content="a fact", kind="concept", project="proj"
        )
    )
    assert result["status"] == "quarantined"
    assert result["ok"] is False
    assert "fail-closed" in result["error"]
    assert client.calls == []  # quarantined writes never reach the wire


def test_unscoped_mount_and_unmount_are_refused(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-q2")

    mount = json.loads(
        provider.handle_tool_call(
            name="fabric_mount", uri="duckbrain://x", layer_id="L2-project"
        )
    )
    unmount = json.loads(
        provider.handle_tool_call(name="fabric_unmount", uri="duckbrain://x")
    )
    assert mount["status"] == "refused"
    assert unmount["status"] == "refused"
    assert client.calls == []


def test_scoped_write_lands_a_durable_scoped_record(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-w", session_tags=dict(SCOPED_TAGS))

    result = json.loads(
        provider.handle_tool_call(name="fabric_write", content="a fact", kind="concept")
    )
    assert result["status"] == "ok"
    writes = client.calls_of("scoped_record")
    assert len(writes) == 1
    assert writes[0]["body"]["kind"] == "concept"
    assert writes[0]["namespace"] == "proj-acme"
    assert result["persisted"] is True


def test_scoped_write_with_unavailable_wire_is_typed_unavailable(make_provider):
    provider = make_provider(client=FabricWireClient())  # stub: always unavailable
    provider.initialize("sess-w2", session_tags=dict(SCOPED_TAGS))
    result = json.loads(
        provider.handle_tool_call(name="fabric_write", content="a fact")
    )
    assert result["status"] == "unavailable"
    assert result["verb"] == "scoped_record"


def test_manual_mount_requires_a_configured_layer(make_provider):
    provider = make_provider(client=RecordingWireClient())
    provider.initialize("sess-m", session_tags=dict(SCOPED_TAGS))
    refused = json.loads(
        provider.handle_tool_call(name="fabric_mount", uri="duckbrain://x")
    )
    assert refused["status"] == "refused"
    ok = json.loads(
        provider.handle_tool_call(
            name="fabric_mount", uri="duckbrain://x", layer_id="L2-project"
        )
    )
    assert ok["status"] == "ok"
    assert any(m.uri == "duckbrain://x" for m in provider.mount_entries)


def test_get_tool_schemas_returns_copies_not_module_state(make_provider):
    provider = make_provider(client=RecordingWireClient())
    first = provider.get_tool_schemas()
    first[0]["name"] = "mutated"
    first[0]["parameters"]["properties"]["injected"] = True
    second = provider.get_tool_schemas()
    assert second[0]["name"] == "fabric_status"
    assert "injected" not in second[0]["parameters"]["properties"]
