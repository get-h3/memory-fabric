"""get_status_config() must accept Hermes's one-argument call contract.

Hermes (hermes_cli/memory_setup.py) calls
``provider.get_status_config(memory.<provider> config dict)``. The original
zero-argument signature raised TypeError on the live pilot and blanked the
whole ``hermes memory status`` config block — the shipped battery never called
it the way Hermes does, so nothing caught it. Pin both shapes here.
"""

from __future__ import annotations

from memory_fabric import MemoryFabricProvider

EXPECTED_KEYS = {"profile", "config_path", "backup_paths", "enabled"}


def test_status_config_accepts_hermes_positional_config(config_root):
    provider = MemoryFabricProvider(config_root=config_root)
    view = provider.get_status_config({"profile": "coding", "enabled": True})
    assert EXPECTED_KEYS <= set(view)
    assert view["config_path"].endswith(".yaml")


def test_status_config_still_works_zero_arg(config_root):
    provider = MemoryFabricProvider(config_root=config_root)
    view = provider.get_status_config()
    assert EXPECTED_KEYS <= set(view)


def test_status_config_is_network_free(no_network, config_root):
    provider = MemoryFabricProvider(config_root=config_root)
    provider.get_status_config({})
    assert no_network.hits == []
