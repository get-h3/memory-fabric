"""MFP-045: selectable memory profiles — named presets, precedence, reslice.

AC1: coding/review/ops/research ship as validated presets (layers, rules,
budgets, triggers, write policy). AC2: precedence is call request > lane
mapping > default, and selection never changes the project scope. AC3:
fabric_reslice is a documented typed tool; unscoped/undeclared requests are
refused with zero wire I/O. AC4: invalid names, unknown rules and budget
overflow fail closed with actionable errors. AC5: two profiles in the same
lane mount different rule sets under the SAME project namespace.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from memory_fabric import (
    ConfigError,
    MemoryFabricProvider,
    load_profile,
    load_profile_registry,
    resolve_profile_name,
    record_contract,
)
from memory_fabric.config import shipped_template_path
from memory_fabric.tools import copy_schemas

from tests.conftest import (
    DEFAULT_CODING_YAML,
    SCOPED_TAGS,
    RecordingWireClient,
    write_profile,
)

SHIPPED_PROFILES = ("coding", "review", "ops", "research")

# The shipped coding preset's writable-kind block, verbatim. Tests anchor on
# the real shipped bytes (not a copy) so a preset edit cannot silently drop a
# lifecycle kind the MFP-044 preload depends on.
CODING_KINDS_ANCHOR = (
    "kinds:\n"
    "    [person, event, concept, message, config, raw_note, lesson, completed, prd]"
)


def _template(name: str) -> str:
    return Path(shipped_template_path(name)).read_text(encoding="utf-8")


def _registry_root(tmp_path, names=SHIPPED_PROFILES, coding_yaml=None) -> str:
    root = tmp_path / "memory-fabric"
    root.mkdir(parents=True, exist_ok=True)
    for name in names:
        text = coding_yaml if (name == "coding" and coding_yaml) else _template(name)
        (root / f"{name}.yaml").write_text(text, encoding="utf-8")
    return str(root)


def _applied(provider):
    return [m for m in provider.mount_entries if m.status == "applied"]


# ---------------------------------------------------------------------------
# AC1: named presets exist and are validated at load
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", SHIPPED_PROFILES)
def test_shipped_profile_validates_and_declares_the_contract(tmp_path, name):
    root = _registry_root(tmp_path, names=(name,))
    cfg = load_profile(name, root)
    assert cfg.profile == name
    assert cfg.layers, "a preset declares layers"
    assert cfg.rules, "a preset declares rules"
    assert cfg.budgets["max_layer_ceiling_chars"] >= 1
    assert cfg.budgets["max_total_ceiling_chars"] >= 1
    assert cfg.triggers["t5_cold_turns"] >= 1
    assert cfg.write["default"] == "allow"
    assert cfg.write["kinds"], "a preset declares its writable kinds"


def test_shipped_profiles_have_distinct_rule_sets(tmp_path):
    rule_sets = {}
    for name in SHIPPED_PROFILES:
        root = _registry_root(tmp_path / name, names=(name,))
        cfg = load_profile(name, root)
        rule_sets[name] = frozenset(cfg.rules)
    assert len(set(rule_sets.values())) == len(SHIPPED_PROFILES), (
        f"presets must be distinguishable by rule set: {rule_sets}"
    )


def test_registry_loads_and_validates_every_profile(tmp_path):
    registry = load_profile_registry(_registry_root(tmp_path))
    assert tuple(sorted(registry)) == tuple(sorted(SHIPPED_PROFILES))
    assert registry["review"].profile == "review"
    assert registry["coding"].budgets["max_total_ceiling_chars"] == 8000


def test_registry_fails_closed_on_any_invalid_profile(tmp_path):
    root = _registry_root(
        tmp_path,
        coding_yaml=DEFAULT_CODING_YAML + "\nbogus_key: 1\n",
    )
    with pytest.raises(ConfigError) as excinfo:
        load_profile_registry(root)
    assert "unknown top-level config key" in str(excinfo.value)


def test_registry_fails_closed_on_undeclared_lane_target(tmp_path):
    root = _registry_root(
        tmp_path,
        coding_yaml=DEFAULT_CODING_YAML.replace(
            "lane_profiles: {}", 'lane_profiles: {"lane-x": "ghost"}'
        ),
    )
    with pytest.raises(ConfigError) as excinfo:
        load_profile_registry(root)
    assert "undeclared profile 'ghost'" in str(excinfo.value)


def test_registry_refuses_an_empty_root(tmp_path):
    root = tmp_path / "memory-fabric"
    root.mkdir()
    with pytest.raises(ConfigError) as excinfo:
        load_profile_registry(str(root))
    assert "no profiles declared" in str(excinfo.value)


# ---------------------------------------------------------------------------
# AC2: precedence — call request > lane mapping > default; scope is untouchable
# ---------------------------------------------------------------------------


def test_resolve_profile_name_precedence_is_explicit():
    lane_map = {"lane-a": "review", "family-b": "ops"}
    # call request beats the lane mapping and the default
    assert resolve_profile_name("research", ("lane-a",), lane_map, "coding") == (
        "research",
        "call",
    )
    # lane mapping beats the default; the FIRST mapped lane id wins
    assert resolve_profile_name(None, ("lane-a", "family-b"), lane_map, "coding") == (
        "review",
        "lane",
    )
    # no call, no mapping -> the default profile
    assert resolve_profile_name(None, ("lane-z",), lane_map, "coding") == (
        "coding",
        "default",
    )
    assert resolve_profile_name("", (), None, "coding") == ("coding", "default")


def test_lane_mapping_selects_the_profile(tmp_path):
    root = _registry_root(
        tmp_path,
        coding_yaml=DEFAULT_CODING_YAML.replace(
            "lane_profiles: {}", 'lane_profiles: {"lane-review-1": "review"}'
        ),
    )
    provider = MemoryFabricProvider(config_root=root, client=RecordingWireClient())
    tags = dict(SCOPED_TAGS, project="lane-review-1")
    provider.initialize("sess-lane", session_tags=tags)
    assert provider.profile_name == "review"
    assert provider.profile_source == "lane"
    assert any(m.layer_id == "L2-review" for m in _applied(provider))


def test_canonical_family_lane_id_is_matched_after_the_raw_id(tmp_path):
    root = _registry_root(
        tmp_path,
        coding_yaml=DEFAULT_CODING_YAML.replace(
            "lane_profiles: {}", 'lane_profiles: {"proj-acme": "review"}'
        ).replace(
            'projects:\n  "9router-docs": "9router"',
            'projects:\n  "lane-raw-1": "proj-acme"\n  "9router-docs": "9router"',
        ),
    )
    provider = MemoryFabricProvider(config_root=root, client=RecordingWireClient())
    tags = dict(SCOPED_TAGS, project="lane-raw-1")  # aliases to proj-acme
    provider.initialize("sess-canon", session_tags=tags)
    assert provider.profile_name == "review"
    assert provider.profile_source == "lane"
    # the canonicalised namespace is the alias target, unchanged by selection
    assert all(m.namespace == "proj-acme" for m in _applied(provider))


def test_call_request_beats_the_lane_mapping(tmp_path):
    root = _registry_root(
        tmp_path,
        coding_yaml=DEFAULT_CODING_YAML.replace(
            "lane_profiles: {}", 'lane_profiles: {"lane-review-1": "review"}'
        ),
    )
    provider = MemoryFabricProvider(config_root=root, client=RecordingWireClient())
    tags = dict(SCOPED_TAGS, project="lane-review-1")
    provider.initialize("sess-call", session_tags=tags, profile="coding")
    assert provider.profile_name == "coding"
    assert provider.profile_source == "call"


def test_default_profile_when_no_call_and_no_mapping(make_provider):
    provider = make_provider(client=RecordingWireClient())
    provider.initialize("sess-default", session_tags=dict(SCOPED_TAGS))
    assert provider.profile_name == "coding"
    assert provider.profile_source == "default"


def test_a_call_changes_the_selection_never_the_project_scope(tmp_path):
    root = _registry_root(tmp_path)
    provider = MemoryFabricProvider(config_root=root, client=RecordingWireClient())
    provider.initialize("sess-scope", session_tags=dict(SCOPED_TAGS), profile="review")
    assert provider.profile_name == "review"
    scope = provider.namespace_scope
    assert scope is not None and scope.write_ns == "proj-acme"
    applied = _applied(provider)
    assert applied, "the review preset mounts inside the same scope"
    assert all(m.namespace == "proj-acme" for m in applied)
    assert any(m.layer_id == "L2-review" for m in applied)
    status = json.loads(provider.handle_tool_call("fabric_status", {}))
    assert status["profile"] == "review"
    assert status["profile_source"] == "call"


# ---------------------------------------------------------------------------
# AC3: authorised reslice through a documented typed tool, zero-I/O refusals
# ---------------------------------------------------------------------------


def test_fabric_reslice_schema_is_typed_and_documented():
    schema = next(s for s in copy_schemas() if s["name"] == "fabric_reslice")
    params = schema["parameters"]
    assert params["type"] == "object"
    assert tuple(params["required"]) == ("uri", "new_slice")
    for field in ("uri", "new_slice", "trigger"):
        assert params["properties"][field]["type"] == "string"
    assert "zero wire I/O" in schema["description"]


def test_unscoped_reslice_is_refused_with_zero_wire_io(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-q")  # unscoped
    result = json.loads(
        provider.handle_tool_call(
            name="fabric_reslice",
            uri="duckbrain://ns/proj-acme/kinds/*",
            new_slice="kind:adr",
        )
    )
    assert result["status"] == "refused"
    assert result["ok"] is False
    assert client.calls == []


def test_unmounted_uri_reslice_is_refused_with_zero_wire_io(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-r", session_tags=dict(SCOPED_TAGS))
    before = len(client.calls)
    result = json.loads(
        provider.handle_tool_call(
            name="fabric_reslice",
            uri="duckbrain://ns/proj-acme/never-mounted",
            new_slice="kind:adr",
        )
    )
    assert result["status"] == "refused"
    assert "not mounted" in result["error"]
    assert len(client.calls) == before, "a refused reslice never reaches the wire"


def test_scoped_reslice_rides_one_wire_transaction(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-ok", session_tags=dict(SCOPED_TAGS))
    uri = _applied(provider)[0].uri
    result = json.loads(
        provider.handle_tool_call(name="fabric_reslice", uri=uri, new_slice="kind:adr")
    )
    assert result["status"] == "ok"
    assert result["tool"] == "fabric_reslice"
    assert result["slice"] == "kind:adr"
    mounts_calls = client.calls_of("apply_mounts")
    assert mounts_calls[-1]["reslices"], "the new slice rides the transaction"
    assert mounts_calls[-1]["unmounts"], "the old row is unmounted in the same call"


# ---------------------------------------------------------------------------
# AC4: invalid names, unknown rules and budget overflow fail closed
# ---------------------------------------------------------------------------


def test_unknown_call_profile_fails_closed_with_zero_wire_io(tmp_path):
    root = _registry_root(tmp_path)
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize("sess-ghost", session_tags=dict(SCOPED_TAGS), profile="ghost")
    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert "ghost" in provider.config_error
    assert client.calls == [], "an invalid selection performs no provider I/O"


def test_lane_mapped_missing_profile_fails_closed(tmp_path):
    root = _registry_root(
        tmp_path,
        names=("coding",),  # 'review' is NOT declared in this root
        coding_yaml=DEFAULT_CODING_YAML.replace(
            "lane_profiles: {}", 'lane_profiles: {"lane-x": "review"}'
        ),
    )
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    tags = dict(SCOPED_TAGS, project="lane-x")
    provider.initialize("sess-lane-ghost", session_tags=tags)
    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert "review" in provider.config_error
    assert provider.mount_entries == ()
    assert client.calls == []


@pytest.mark.parametrize(
    "anchor, replacement, needle",
    [
        (
            "budgets:\n  max_layer_ceiling_chars: 4000",
            "budgets:\n  max_layer_ceiling_chars: 100",
            "budget overflow: layer 'L2-project' ceiling 1200 exceeds",
        ),
        (
            "budgets:\n  max_layer_ceiling_chars: 4000\n  max_total_ceiling_chars: 8000",
            "budgets:\n  max_layer_ceiling_chars: 4000\n  max_total_ceiling_chars: 100",
            "budget overflow: layer ceilings sum to 4000 chars",
        ),
        (
            "budgets:\n  max_layer_ceiling_chars: 4000",
            "budgets:\n  max_layer_ceiling_chars: 4000\n  bogus_budget: 1",
            "unknown budgets key 'bogus_budget'",
        ),
        (
            "write:\n  default: allow",
            "write:\n  default: maybe",
            "write.default must be one of",
        ),
        (
            CODING_KINDS_ANCHOR,
            "kinds: [concept, secret]",
            "unknown record kind(s) ['secret']",
        ),
        (
            CODING_KINDS_ANCHOR,
            "kinds: [concept]\n  max_record_bytes: 99999999",
            "exceeds the store cap",
        ),
        (
            "write:\n  default: allow",
            "write:\n  default: allow\n  bogus_write: 1",
            "unknown write key 'bogus_write'",
        ),
    ],
)
def test_budget_and_write_policy_overflow_fail_closed(
    tmp_path, anchor, replacement, needle
):
    root = write_profile(tmp_path, DEFAULT_CODING_YAML.replace(anchor, replacement))
    with pytest.raises(ConfigError) as excinfo:
        load_profile("coding", root)
    assert needle in str(excinfo.value)


def test_uncapped_layer_under_a_total_cap_fails_closed(tmp_path):
    yaml_text = DEFAULT_CODING_YAML.replace("    ceiling: 2000\n", "", 1)
    root = write_profile(tmp_path, yaml_text)
    with pytest.raises(ConfigError) as excinfo:
        load_profile("coding", root)
    assert "uncapped" in str(excinfo.value)


def test_unknown_rule_reference_still_fails_closed(tmp_path):
    root = write_profile(
        tmp_path,
        DEFAULT_CODING_YAML.replace(
            "rules: [recent-5, prd-on-load]", "rules: [no-such-rule]"
        ),
    )
    with pytest.raises(ConfigError) as excinfo:
        load_profile("coding", root)
    assert "undefined rule" in str(excinfo.value)


# -- write policy enforcement (zero wire I/O) --------------------------------


def _policy_root(tmp_path, write_block: str) -> str:
    yaml_text = DEFAULT_CODING_YAML.replace(
        f"write:\n  default: allow\n  {CODING_KINDS_ANCHOR}",
        write_block,
    )
    assert yaml_text != DEFAULT_CODING_YAML, "write-policy anchor must match"
    return write_profile(tmp_path, yaml_text)


def test_write_policy_refuses_a_disallowed_kind_with_zero_wire_io(tmp_path):
    root = _policy_root(tmp_path, "write:\n  default: allow\n  kinds: [config]")
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize("sess-pol", session_tags=dict(SCOPED_TAGS))
    result = json.loads(
        provider.handle_tool_call(
            name="fabric_remember", content="a finding", kind="concept"
        )
    )
    assert result["status"] == "refused"
    assert result["code"] == "KIND_NOT_WRITABLE_BY_PROFILE"
    assert "config" in result["error"]
    assert client.calls_of("scoped_record") == []


# -- MFP-044: the lifecycle kinds must be writable (mirror + preset) ---------


DOCUMENTED_WRITE_KINDS = {
    # Exact per-preset write policies as documented in docs/profiles.md
    # ("write policy kinds" column). These are intentional narrowings of the
    # daemon's closed nine-kind enum: coding and research admit prd; review
    # and ops deliberately stop at lesson+completed.
    "coding": {
        "person",
        "event",
        "concept",
        "message",
        "config",
        "raw_note",
        "lesson",
        "completed",
        "prd",
    },
    "review": {"concept", "config", "raw_note", "lesson", "completed"},
    "ops": {"event", "config", "raw_note", "lesson", "completed"},
    "research": {"concept", "raw_note", "lesson", "completed", "prd"},
}


def test_shipped_profiles_write_kinds_match_the_documented_policy(tmp_path):
    """Every preset's write.kinds equals exactly its docs/profiles.md policy.

    MFH-012 judge round 1 (run 19356e83): the earlier guard asserted only
    ``{lesson, completed} <= kinds`` while its docstring promised "every
    preset accept lesson/completed/prd" — any unpinned kind (prd included)
    could silently narrow or widen and land green through CI. The exact
    per-preset sets are pinned here so drift in either direction fails, and
    every set must stay inside the nine-kind mirror.
    """
    assert record_contract.RECORD_KINDS[-3:] == ("lesson", "completed", "prd")
    assert set(DOCUMENTED_WRITE_KINDS) == set(SHIPPED_PROFILES)
    for name in SHIPPED_PROFILES:
        root = write_profile(tmp_path / name, _template(name), name)
        cfg = load_profile(name, root)
        declared = set(cfg.write["kinds"])
        assert declared == DOCUMENTED_WRITE_KINDS[name], (name, sorted(declared))
        assert declared <= set(record_contract.RECORD_KINDS), (name, sorted(declared))


def test_coding_profile_writes_a_completed_record_through_the_provider(tmp_path):
    root = write_profile(tmp_path)
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize("sess-preload", session_tags=dict(SCOPED_TAGS))
    result = json.loads(
        provider.handle_tool_call(
            name="fabric_remember",
            content="completed board row MFP-044",
            kind="completed",
        )
    )
    assert result["status"] == "ok", result
    assert result["persisted"] is True
    (write,) = client.calls_of("scoped_record")
    assert write["method"] == "POST"
    assert write["body"]["kind"] == "completed"


def test_unknown_kind_is_still_refused_after_the_enum_widening(tmp_path):
    root = write_profile(tmp_path)
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize("sess-preload", session_tags=dict(SCOPED_TAGS))
    result = json.loads(
        provider.handle_tool_call(
            name="fabric_remember",
            content="a spec packet is not a store kind",
            kind="spec_packet",
        )
    )
    assert result["status"] == "refused"
    assert result["code"] == "KIND_NOT_IN_ENUM"
    assert client.calls_of("scoped_record") == []


def test_write_policy_quarantine_refuses_all_mutations(tmp_path):
    root = _policy_root(tmp_path, "write:\n  default: quarantine")
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize("sess-quar", session_tags=dict(SCOPED_TAGS))
    result = json.loads(
        provider.handle_tool_call(name="fabric_remember", content="a fact")
    )
    assert result["status"] == "quarantined"
    assert result["code"] == "WRITE_QUARANTINED_BY_PROFILE"
    assert client.calls_of("scoped_record") == []


def test_write_policy_max_record_bytes_refuses_oversize_content(tmp_path):
    root = _policy_root(tmp_path, "write:\n  default: allow\n  max_record_bytes: 8")
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize("sess-cap", session_tags=dict(SCOPED_TAGS))
    result = json.loads(
        provider.handle_tool_call(name="fabric_remember", content="x" * 64)
    )
    assert result["status"] == "refused"
    assert result["code"] == "SIZE_OVER_PROFILE_CAP"
    assert result["cap"] == 8
    assert client.calls_of("scoped_record") == []


# ---------------------------------------------------------------------------
# AC5: two profiles, same lane — different rules, same project namespace
# ---------------------------------------------------------------------------


def test_two_profiles_same_lane_different_mounts_same_namespace(tmp_path):
    root = _registry_root(tmp_path)
    client_a = RecordingWireClient()
    client_b = RecordingWireClient()
    provider_a = MemoryFabricProvider(config_root=root, client=client_a)
    provider_b = MemoryFabricProvider(config_root=root, client=client_b)
    provider_a.initialize("sess-a", session_tags=dict(SCOPED_TAGS))
    provider_b.initialize("sess-b", session_tags=dict(SCOPED_TAGS), profile="review")

    uris_a = {m.uri for m in _applied(provider_a)}
    uris_b = {m.uri for m in _applied(provider_b)}
    rules_a = {m.source_rule for m in _applied(provider_a)}
    rules_b = {m.source_rule for m in _applied(provider_b)}

    assert uris_a and uris_b
    assert uris_a == uris_b == {"duckbrain://ns/proj-acme/kinds/*"}
    assert rules_a != rules_b, "different profiles mount different rule sets"
    # the project namespace is IDENTICAL — selection never touches scope
    assert {m.namespace for m in _applied(provider_a)} == {"proj-acme"}
    assert {m.namespace for m in _applied(provider_b)} == {"proj-acme"}
    assert provider_a.namespace_scope is not None
    assert provider_b.namespace_scope is not None
    assert provider_a.namespace_scope.write_ns == "proj-acme"
    assert provider_b.namespace_scope.write_ns == "proj-acme"
    status_a = json.loads(provider_a.handle_tool_call("fabric_status", {}))
    status_b = json.loads(provider_b.handle_tool_call("fabric_status", {}))
    assert status_a["profile"] == "coding"
    assert status_b["profile"] == "review"
