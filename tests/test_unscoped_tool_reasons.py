"""Unscoped tool refusals expose the same local grading reason as status."""

import json

import pytest

from memory_fabric import MemoryFabricProvider
from tests.conftest import RecordingWireClient


@pytest.mark.parametrize(
    "tool,status",
    [
        ("fabric_mount", "refused"),
        ("fabric_unmount", "refused"),
        ("fabric_write", "quarantined"),
    ],
)
@pytest.mark.parametrize(
    "tags",
    [
        {"project": "example"},
        {"grade": "verified", "chat_id": "chat"},
        {"grade": "invalid-grade-secret-canary", "project": "example"},
    ],
)
def test_unscoped_reason_in_tool_refusal(
    config_root, tmp_path, no_network, tool, status, tags
):
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=config_root, client=client)
    provider.initialize("unscoped", cwd=str(tmp_path), session_tags=tags)
    state = json.loads(provider.handle_tool_call("fabric_status", {}))
    reason = state["unscoped_reason"]
    assert state["scoped"] is False
    assert isinstance(reason, str) and reason
    result = json.loads(
        provider.handle_tool_call(
            tool,
            {
                "uri": "duckbrain://ns/example/kinds/*",
                "content": "write-secret-canary",
                "token": "token-secret-canary",
            },
        )
    )
    assert result["status"] == status
    assert result["ok"] is False
    assert reason in result["error"]
    assert "secret-canary" not in json.dumps(result)
    assert not client.calls
