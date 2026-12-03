"""Lane -> project-namespace alias map (alignment law).

A scheduler row is a LANE id (``9router-foreman``); its memory lives under the
project FAMILY namespace (``9router``). The map is explicit profile data, is
fail-closed on malformed targets, and canonicalises READ and WRITE scope the
same way — an unmapped id keeps its own value and therefore mounts nothing
(empty is honest; another project's memory would be wrong).
"""

from __future__ import annotations

import pytest

from memory_fabric import ConfigError, load_profile
from memory_fabric.controller import canonical_project_values

from tests.conftest import DEFAULT_CODING_YAML, write_profile


def _with_projects(block: str) -> str:
    return DEFAULT_CODING_YAML.rstrip("\n") + "\n\n" + block


def test_alias_map_parsed(tmp_path):
    root = write_profile(
        tmp_path,
        _with_projects(
            'projects:\n  "speclang-foreman": "speclang"\n  "9router-docs": "9router"\n'
        ),
    )
    cfg = load_profile("coding", config_root=root)
    assert dict(cfg.projects) == {
        "speclang-foreman": "speclang",
        "9router-docs": "9router",
    }


def test_absent_map_is_empty(tmp_path):
    # The shipped template carries the derived alias map; strip it to model a
    # profile that has no map at all (an unmapped project must still load).
    stripped = DEFAULT_CODING_YAML.split("\nprojects:")[0] + "\n"
    root = write_profile(tmp_path, stripped)
    assert dict(load_profile("coding", config_root=root).projects) == {}


def test_path_shaped_target_refuses_whole_profile(tmp_path):
    root = write_profile(
        tmp_path, _with_projects('projects:\n  "lane": "../other-project"\n')
    )
    with pytest.raises(ConfigError):
        load_profile("coding", config_root=root)


def test_uppercase_target_refuses_whole_profile(tmp_path):
    root = write_profile(tmp_path, _with_projects('projects:\n  "lane": "SpecLang"\n'))
    with pytest.raises(ConfigError):
        load_profile("coding", config_root=root)


def test_empty_target_refuses(tmp_path):
    root = write_profile(tmp_path, _with_projects('projects:\n  "lane": "  "\n'))
    with pytest.raises(ConfigError):
        load_profile("coding", config_root=root)


# -- resolution -------------------------------------------------------------


def test_mapped_value_is_rewritten():
    out = canonical_project_values(
        {"project": "9router-foreman"}, {"9router-foreman": "9router"}
    )
    assert out["project"] == "9router"


def test_unmapped_value_keeps_its_own_identity():
    values = {"project": "lane-repair"}
    assert canonical_project_values(values, {"9router-foreman": "9router"}) is values


def test_no_map_returns_input_unchanged():
    values = {"project": "speclang"}
    assert canonical_project_values(values, {}) is values


def test_other_tags_are_preserved():
    out = canonical_project_values(
        {"project": "speclang-docs", "task_id": "T-1", "grade": "declared"},
        {"speclang-docs": "speclang"},
    )
    assert out == {"project": "speclang", "task_id": "T-1", "grade": "declared"}


# -- end to end through the provider ---------------------------------------


def test_lane_wake_mounts_the_family_namespace(tmp_path):
    """A lane id mounts the FAMILY namespace, on the binding and the mount."""
    from memory_fabric import MemoryFabricProvider
    from tests.conftest import RecordingWireClient, SCOPED_TAGS

    root = write_profile(
        tmp_path,
        _with_projects(
            'projects:\n  "speclang-foreman": "speclang"\n  "speclang-docs": "speclang"\n'
        ),
    )
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize(
        "sess-alias", session_tags=dict(SCOPED_TAGS, project="speclang-foreman")
    )
    assert [c["project_ns"] for c in client.calls_of("get_binding")] == ["speclang"]
    assert provider.mount_entries, "a mapped lane must mount"
    assert all("ns/speclang/" in e.uri for e in provider.mount_entries)
    assert provider.session_grade is not None, "a graded session must expose grades"
    assert provider.session_grade.values["project"] == "speclang"


def test_unmapped_lane_keeps_its_own_namespace(tmp_path):
    from memory_fabric import MemoryFabricProvider
    from tests.conftest import RecordingWireClient, SCOPED_TAGS

    root = write_profile(
        tmp_path, _with_projects('projects:\n  "speclang-foreman": "speclang"\n')
    )
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize(
        "sess-plain-lane", session_tags=dict(SCOPED_TAGS, project="lane-repair")
    )
    assert [c["project_ns"] for c in client.calls_of("get_binding")] == ["lane-repair"]
