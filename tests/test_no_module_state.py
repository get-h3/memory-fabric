"""Multiplexing contract: ZERO module-level profile/session state.

All per-profile and per-session state lives on provider INSTANCES; two
providers initialized with different profiles/tags must not see each other.
"""

from __future__ import annotations

import importlib

from memory_fabric import MemoryFabricProvider

from tests.conftest import RecordingWireClient, SCOPED_TAGS, write_profile

PACKAGE_MODULES = (
    "memory_fabric",
    "memory_fabric.config",
    "memory_fabric.controller",
    "memory_fabric.tools",
    "memory_fabric.client_stub",
)

MUTABLE_CONTAINERS = (dict, list, set, bytearray)


def test_no_module_level_mutable_containers_anywhere_in_package():
    for module_name in PACKAGE_MODULES:
        module = importlib.import_module(module_name)
        offenders = [
            name
            for name, value in vars(module).items()
            if not name.startswith("__") and isinstance(value, MUTABLE_CONTAINERS)
        ]
        assert offenders == [], (
            f"{module_name} has module-level mutable state: {offenders} "
            f"(profile/session state must live on instances)"
        )


def test_two_providers_do_not_share_session_state(tmp_path):
    root_a = write_profile(tmp_path / "a")
    root_b = write_profile(tmp_path / "b")

    client_a = RecordingWireClient()
    client_b = RecordingWireClient()
    provider_a = MemoryFabricProvider(config_root=root_a, client=client_a)
    provider_b = MemoryFabricProvider(config_root=root_b, client=client_b)

    provider_a.initialize("sess-a", session_tags=dict(SCOPED_TAGS))
    provider_b.initialize("sess-b")  # unscoped

    grade_a = provider_a.session_grade
    grade_b = provider_b.session_grade
    assert grade_a is not None and grade_b is not None
    assert grade_a.scoped is True
    assert grade_b.scoped is False
    assert grade_a is not grade_b
    assert provider_a.mount_entries and provider_b.mount_entries == ()
    assert provider_a.system_base.startswith("Memory Fabric active")
    assert provider_b.system_base == ""
    assert client_a.calls and client_b.calls == []

    # mutating A's live state must not leak into B (separate instances, no globals)
    before_b = provider_b.stats()
    provider_a.handle_tool_call(
        name="fabric_mount", uri="duckbrain://manual", layer_id="L2-project"
    )
    assert provider_a.stats()["mounts"] > 1
    assert provider_b.stats() == before_b


def test_reinitialize_resets_instance_state(make_provider):
    provider = make_provider(client=RecordingWireClient())
    provider.initialize("sess-1", session_tags=dict(SCOPED_TAGS))
    assert provider.mount_entries

    provider.initialize("sess-2")  # same instance, new unscoped session
    assert provider.session_id == "sess-2"
    assert provider.session_grade.scoped is False
    assert provider.mount_entries == ()
    assert provider.system_base == ""
    assert provider.degraded_reason == ""
