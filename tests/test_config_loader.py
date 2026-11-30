"""Config loader: profile config lives in ~/.hermes/memory-fabric/ — never in
the plugin tree — and malformed/missing config fails closed (protocol doc
sec 2 + sec 3 item 3.2)."""

from __future__ import annotations

import pytest

from memory_fabric import ConfigError, MemoryFabricProvider, load_profile
from memory_fabric.config import (
    DEFAULT_PROFILE,
    profile_path,
    shipped_template_path,
)

from tests.conftest import (
    DEFAULT_CODING_YAML,
    RecordingWireClient,
    SCOPED_TAGS,
    write_profile,
)


def _custom_yaml(ceiling: int) -> str:
    return DEFAULT_CODING_YAML.replace("ceiling: 1200", f"ceiling: {ceiling}", 1)


# -- location ---------------------------------------------------------------


def test_default_profile_is_coding():
    assert DEFAULT_PROFILE == "coding"


def test_loads_from_injected_config_root(tmp_path):
    root = write_profile(tmp_path, _custom_yaml(777))
    cfg = load_profile("coding", config_root=root)
    l2 = next(layer for layer in cfg.layers if layer.id == "L2-project")
    assert l2.ceiling == 777
    assert cfg.profile == "coding"
    assert cfg.source_path.startswith(str(tmp_path))
    assert cfg.backup_paths() == (cfg.source_path,)


def test_plugin_dir_is_never_a_config_fallback(tmp_path):
    """Point the loader at an EMPTY profile dir: it must refuse, not quietly
    read the template shipped inside the plugin package."""
    empty_root = tmp_path / "empty-profile-dir"
    empty_root.mkdir()
    with pytest.raises(ConfigError) as excinfo:
        load_profile("coding", config_root=str(empty_root))
    assert "not found" in str(excinfo.value)
    # the shipped template does exist — the refusal above is the proof the
    # loader did not fall back to it.
    assert shipped_template_path("coding").endswith("defaults/coding.yaml")


def test_profile_path_points_outside_the_package(tmp_path):
    path = profile_path("coding", str(tmp_path / "root"))
    assert path == str(tmp_path / "root" / "coding.yaml")
    import memory_fabric

    assert not path.startswith(str(memory_fabric.__file__).rsplit("/", 1)[0])


def test_default_profile_path_is_under_hermes_home(tmp_path, monkeypatch):
    monkeypatch.delenv("MEMORY_FABRIC_CONFIG_ROOT", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert profile_path("coding") == str(
        tmp_path / ".hermes" / "memory-fabric" / "coding.yaml"
    )


def test_provider_defaults_resolve_the_live_profile_dir(tmp_path, monkeypatch):
    """No config_root argument: the provider resolves ~/.hermes/memory-fabric
    (HOME-injected here), profile 'coding', and mounts T0 normally."""
    monkeypatch.delenv("MEMORY_FABRIC_CONFIG_ROOT", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    live = tmp_path / ".hermes" / "memory-fabric"
    live.mkdir(parents=True)
    (live / "coding.yaml").write_text(DEFAULT_CODING_YAML, encoding="utf-8")

    client = RecordingWireClient()
    provider = MemoryFabricProvider(client=client)  # no profile/config_root
    provider.initialize("sess-default", session_tags=dict(SCOPED_TAGS))

    grade = provider.session_grade
    assert grade is not None and grade.scoped is True
    assert provider.profile_name == "coding"
    assert client.calls_of("apply_mounts"), "default profile resolved and mounted"
    assert provider.backup_paths() == (str(live / "coding.yaml"),)


def test_shipped_template_is_valid_and_loads(tmp_path):
    """The template we ship must itself pass validation (copied to a live dir)."""
    root = write_profile(tmp_path)  # DEFAULT_CODING_YAML == shipped template
    cfg = load_profile("coding", config_root=root)
    assert [layer.id for layer in cfg.layers] == ["L2-project", "L3-task", "L-file"]
    assert cfg.hold["soft_ms"] == 150
    assert cfg.triggers["t5_cold_turns"] == 8
    # PyYAML 1.1 resolves bare `on:` keys to booleans; the loader normalizes
    # the doc-exact shape back to the string key.
    assert cfg.rules["recent-5"]["on"] == "project_load"


# -- fail-closed validation -------------------------------------------------


@pytest.mark.parametrize(
    "yaml_text, needle",
    [
        ("layers: [unclosed", "malformed YAML"),
        ("- a\n- b\n", "must be a mapping"),
        ("profile: coding\nbudgetz: 5\n", "unknown top-level config key"),
        (_custom_yaml(1200).replace("source: file", "source: dropbox"), "not in"),
        (
            _custom_yaml(1200).replace("ceiling: 800", "ceiling: 200"),
            "floor 400 > ceiling 200",
        ),
        (
            _custom_yaml(1200).replace("profile: coding", "profile: cos"),
            "does not match requested",
        ),
        (
            _custom_yaml(1200).replace("ceiling: 1200", 'ceiling: "1200"'),
            "must be an integer",
        ),
        (
            _custom_yaml(1200).replace(
                "rules: [recent-5, prd-on-load]", "rules: [no-such-rule]"
            ),
            "undefined rule",
        ),
        (
            _custom_yaml(1200).replace("t5_cold_turns: 8", "t9_unknown: 8"),
            "unknown trigger",
        ),
    ],
)
def test_malformed_config_fails_closed(tmp_path, yaml_text, needle):
    root = write_profile(tmp_path, yaml_text)
    with pytest.raises(ConfigError) as excinfo:
        load_profile("coding", config_root=root)
    assert needle in str(excinfo.value)


def test_invalid_profile_name_refused(config_root):
    with pytest.raises(ConfigError):
        load_profile("../coding", config_root=config_root)


def test_missing_config_makes_provider_deterministic_fail_closed(tmp_path):
    """Missing config is NOT an exception for the caller: initialize() degrades
    deterministically (unscoped, no mounts), and is_available() reports false."""
    empty_root = tmp_path / "nowhere"
    empty_root.mkdir()
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=str(empty_root), client=client)

    assert provider.is_available() is False
    assert "not found" in provider.unavailable_reason()

    provider.initialize("sess-cfg", session_tags=dict(SCOPED_TAGS))
    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert grade is not None and "no usable profile config" in grade.reason
    assert client.calls == []
