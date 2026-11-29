"""is_available() is a pure local check: config present + plugin enabled.
Network-free by contract — the audit-hook fixture fails the test on any socket
or urlopen attempt. A configured-but-unreachable backend is a NORMAL state.
"""

from __future__ import annotations

from memory_fabric import FabricWireClient, MemoryFabricProvider


def test_is_available_true_with_config_and_no_network(no_network, config_root):
    provider = MemoryFabricProvider(config_root=config_root)
    assert provider.is_available() is True
    assert no_network.hits == []


def test_is_available_false_without_config_and_no_network(no_network, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    provider = MemoryFabricProvider(config_root=str(empty))
    assert provider.is_available() is False
    assert "not found" in provider.unavailable_reason()
    assert no_network.hits == []


def test_is_available_false_when_disabled(config_root, no_network):
    provider = MemoryFabricProvider(config_root=config_root, enabled=False)
    assert provider.is_available() is False
    assert "disabled" in provider.unavailable_reason()
    assert no_network.hits == []


def test_is_available_ignores_an_unreachable_backend(no_network, config_root):
    """The wire may be down (stub client raises on every verb) — availability
    is still true: local config decides, the backend is not probed."""
    provider = MemoryFabricProvider(config_root=config_root, client=FabricWireClient())
    assert provider.is_available() is True
    assert no_network.hits == []


def test_whole_local_lifecycle_is_network_free(no_network, config_root):
    """initialize + prefetch + status + tools must not open sockets either."""
    provider = MemoryFabricProvider(config_root=config_root)
    provider.initialize("sess-avail",
                        session_tags={"grade": "verified",
                                      "chat_id": "c", "thread_id": "t",
                                      "project": "p"})
    provider.prefetch("q")
    provider.handle_tool_call(name="fabric_status")
    provider.handle_tool_call(name="fabric_write", content="hello")
    provider.stats()
    assert no_network.hits == []
