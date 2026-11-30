"""MFP-019 — declared multi-project alignment (owner directive 11-30).

An agent may DECLARE multi-project scope at runtime (own project + extras) and
receive mounts from every declared namespace. Every declaration is explicit,
receipted and visible; nothing is inferred from mount URIs, layer config or
profile content. WRITES stay bound to the session's own project by default; a
write into a second DECLARED project is allowed only when the caller names it
explicitly and is receipted. Undeclared/implicit cross-project access is
REFUSED fail-closed with zero wire I/O. Jev (the typed-decisions seam)
arbitrates ONLY ambiguous declarations (conflicting declaration sources).

Every test here is bind-free: the wire is the ``RecordingWireClient`` double
from ``conftest`` (the suite's audit hook forbids sockets outright).
"""

from __future__ import annotations

import json

import pytest

from memory_fabric import MemoryFabricProvider
from memory_fabric.controller import (
    REASON_UNDECLARED_NAMESPACE,
    grade_session_tags,
    grade_namespace_scope,
)
from memory_fabric import typed_decisions

from tests.conftest import (
    DEFAULT_CODING_YAML,
    RecordingWireClient,
    SCOPED_TAGS,
    write_profile,
)

SESSION = "sess-declared"
ACME = SCOPED_TAGS["project"]  # "proj-acme"
OWN_URI = f"duckbrain://ns/{ACME}/kinds/*"
RULE_ANCHOR = "  on-mention: {on: path_or_mention_hit, take: whole}"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _profile_yaml(*, extra_layers=(), typed_decisions_value=None):
    """The shipped template plus optional extra duckbrain layers + rules.

    ``extra_layers`` is a sequence of ``(layer_id, uri)`` pairs; each layer gets
    its own T0-firing rule so it mounts at initialize exactly like L2-project.
    """
    text = DEFAULT_CODING_YAML
    if typed_decisions_value is not None:
        text = text.replace(
            "typed_decisions: jev", f"typed_decisions: {typed_decisions_value}"
        )
    if extra_layers:
        layers = []
        rules = []
        for layer_id, uri in extra_layers:
            layers.append(
                f"  - id: {layer_id}\n"
                f"    source: duckbrain\n"
                f'    uri: "{uri}"\n'
                f"    ceiling: 400\n"
                f"    rules: [{layer_id}-on-load]"
            )
            rules.append(
                f'  {layer_id}-on-load: {{on: project_load, take: "last_n_completed:3"}}'
            )
        text = text.replace("\nrules:", "\n" + "\n".join(layers) + "\nrules:", 1)
        assert RULE_ANCHOR in text
        text = text.replace(RULE_ANCHOR, RULE_ANCHOR + "\n" + "\n".join(rules), 1)
    return text


def _provider(
    tmp_path,
    *,
    tags=None,
    extra_layers=(),
    typed_decisions_value=None,
    typed_engine=None,
    client=None,
    session=SESSION,
):
    root = write_profile(
        tmp_path,
        _profile_yaml(
            extra_layers=extra_layers, typed_decisions_value=typed_decisions_value
        ),
    )
    client = client if client is not None else RecordingWireClient()
    provider = MemoryFabricProvider(
        config_root=root, client=client, typed_engine=typed_engine
    )
    provider.initialize(session, session_tags=dict(tags or SCOPED_TAGS))
    return provider, client


def _binding_namespaces(client):
    return [call["project_ns"] for call in client.calls_of("get_binding")]


def _mount_namespaces(client):
    return [call["project_ns"] for call in client.calls_of("apply_mounts")]


def _declaration_receipts(client):
    """Receipt bodies that carry the additive ``declarations`` field."""
    return [
        call["receipt"]
        for call in client.calls_of("append_receipt")
        if "declarations" in call["receipt"]
    ]


def _refused_mounts(provider):
    return [m for m in provider.mount_entries if m.status == "refused"]


class _CountingEngine(typed_decisions.LocalJevEngine):
    """A local engine that records how many times the seam consulted it."""

    def __init__(self):
        self.requests = []

    def decide(self, request):
        self.requests.append(request)
        return super().decide(request)


class _FailingEngine:
    engine = "jev"
    lane = "glm-5.3-flash@zai"
    model = "jev-remote"

    def decide(self, request):  # pragma: no cover - the seam catches this
        raise RuntimeError("429 rate limited")


# ---------------------------------------------------------------------------
# AC1 — explicit declaration grading (nothing inferred)
# ---------------------------------------------------------------------------


def test_ac1_declaration_fans_out_over_own_and_declared_namespace(tmp_path):
    tags = dict(SCOPED_TAGS, projects=f"{ACME}+beta")
    provider, client = _provider(
        tmp_path, tags=tags, extra_layers=[("L2-beta", "duckbrain://ns/beta/kinds/*")]
    )

    grade = provider.session_grade
    assert grade is not None
    assert grade.scoped is True
    scope = provider.namespace_scope
    assert scope is not None
    assert scope.write_ns == ACME, "the write target stays the graded project tag"
    assert scope.read_namespaces == (ACME, "beta")
    assert scope.declared == ("beta",)
    assert scope.source == "tag:projects"

    # reads fan out: one binding read + one mount apply per declared namespace.
    assert _binding_namespaces(client) == [ACME, "beta"]
    assert _mount_namespaces(client) == [ACME, "beta"]

    acme_call, beta_call = client.calls_of("apply_mounts")
    assert {m["uri"] for m in acme_call["mounts"]} == {OWN_URI}
    assert [m["uri"] for m in beta_call["mounts"]] == ["duckbrain://ns/beta/kinds/*"]

    # AC4: the declaration is receipted with namespaces + source.
    first, second = _declaration_receipts(client)
    assert first["mounted"] == [], "the declaration receipt mounts nothing"
    assert first["declarations"]["namespaces"] == [ACME, "beta"]
    assert first["declarations"]["source"] == "tag:projects"
    assert first["declarations"]["write_namespace"] == ACME
    assert second["declarations"]["namespaces"] == [ACME, "beta"]


@pytest.mark.parametrize(
    "tag,value,expected",
    [
        ("projects", "beta", (ACME, "beta")),
        ("projects", f"{ACME}+beta", (ACME, "beta")),
        ("projects", "beta + gamma", (ACME, "beta", "gamma")),
        ("declared_projects", "beta,gamma", (ACME, "beta", "gamma")),
        ("declared_projects", ["beta"], (ACME, "beta")),
        ("declared_projects", ["beta", "beta"], (ACME, "beta")),
    ],
)
def test_ac1_declaration_value_forms_grade_to_the_same_scope(tag, value, expected):
    grade = grade_session_tags({**SCOPED_TAGS, tag: value})
    assert grade.scoped is True
    scope = grade_namespace_scope(grade)
    assert scope.read_namespaces == expected
    assert scope.ambiguous is False
    assert scope.refused_reason == ""


def test_ac1_multi_element_container_is_still_ambiguous_and_unscoped(make_provider):
    """The accepted declaration forms are a joined string or a single-element
    container; two distinct values stay fail-closed unscoped (existing law)."""
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize(
        "sess-multi", session_tags=dict(SCOPED_TAGS, projects=["beta", "gamma"])
    )
    assert provider.session_grade.scoped is False
    assert provider.mount_entries == ()
    assert "apply_mounts" not in client.verbs()


def test_ac1_without_the_tag_the_session_behaves_exactly_as_today(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-plain", session_tags=dict(SCOPED_TAGS))

    assert client.verbs() == ["get_binding", "apply_mounts", "append_receipt"]
    assert _binding_namespaces(client) == [ACME]
    assert _mount_namespaces(client) == [ACME]
    receipt = client.calls_of("append_receipt")[0]["receipt"]
    assert "declarations" not in receipt, "no declaration -> no additive field"
    assert "write" not in receipt
    scope = provider.namespace_scope
    assert scope is not None and scope.read_namespaces == (ACME,)
    assert scope.source == "" and scope.declared == ()


def test_ac1_declaration_is_never_inferred_from_mount_uris_or_layer_config(tmp_path):
    """Layers naming other namespaces do NOT declare them (fail-closed)."""
    provider, client = _provider(
        tmp_path,
        tags=dict(SCOPED_TAGS),  # no declaration tag
        extra_layers=[
            ("L2-beta", "duckbrain://ns/beta/kinds/*"),
            ("L2-gamma", "duckbrain://ns/gamma/kinds/*"),
        ],
    )
    assert _binding_namespaces(client) == [ACME]
    assert _mount_namespaces(client) == [ACME]
    refused = _refused_mounts(provider)
    assert [m.layer_id for m in refused] == ["L2-beta", "L2-gamma"]
    assert _declaration_receipts(client) == []


# ---------------------------------------------------------------------------
# AC2 — declared order governs the wire; nothing undeclared rides a payload
# ---------------------------------------------------------------------------


def test_ac2_declared_order_governs_every_fan_out_call(tmp_path):
    tags = dict(SCOPED_TAGS, declared_projects="gamma + beta")
    provider, client = _provider(
        tmp_path,
        tags=tags,
        extra_layers=[
            ("L2-beta", "duckbrain://ns/beta/kinds/*"),
            ("L2-gamma", "duckbrain://ns/gamma/kinds/*"),
        ],
    )
    assert _binding_namespaces(client) == [ACME, "gamma", "beta"]
    assert _mount_namespaces(client) == [ACME, "gamma", "beta"]
    for call in client.calls_of("apply_mounts"):
        for mount in call["mounts"]:
            assert mount["uri"].split("/")[3] == call["project_ns"]


def test_ac2_no_wire_payload_carries_an_undeclared_namespace(tmp_path):
    tags = dict(SCOPED_TAGS, projects="beta")
    provider, client = _provider(
        tmp_path,
        tags=tags,
        extra_layers=[
            ("L2-beta", "duckbrain://ns/beta/kinds/*"),
            ("L2-delta", "duckbrain://ns/delta/kinds/*"),
        ],
    )
    for _verb, payload in client.calls:
        wire_text = json.dumps(payload, default=str)
        assert "ns/delta/" not in wire_text and '"delta"' not in wire_text
    assert [m.layer_id for m in _refused_mounts(provider)] == ["L2-delta"]
    scope = provider.namespace_scope
    assert scope is not None
    assert scope.read_namespaces == (ACME, "beta")


# ---------------------------------------------------------------------------
# AC3 — writes stay on the own project; declared cross-writes are receipted
# ---------------------------------------------------------------------------


def test_ac3_default_write_targets_the_own_project(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-write", session_tags=dict(SCOPED_TAGS, projects="beta"))

    result = json.loads(
        provider.handle_tool_call("fabric_write", {"content": "own-project note"})
    )
    assert result["status"] == "ok"
    (validated,) = [
        call for call in client.calls_of("validate_record") if call["record"]
    ]
    assert validated["project"] == ACME
    assert not [r for r in _declaration_receipts(client) if "write" in r]


def test_ac3_write_into_a_declared_project_is_allowed_and_receipted(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-xwrite", session_tags=dict(SCOPED_TAGS, projects="beta"))

    result = json.loads(
        provider.handle_tool_call(
            "fabric_write", {"content": "beta note", "project": "beta"}
        )
    )
    assert result["status"] == "ok"
    assert result["project"] == "beta"
    validated = client.calls_of("validate_record")[-1]
    assert validated["project"] == "beta"

    receipt = client.calls_of("append_receipt")[-1]
    assert receipt["receipt"]["write"]["namespace"] == "beta"
    assert receipt["receipt"]["declarations"]["namespaces"] == [ACME, "beta"]


def test_ac3_write_into_an_undeclared_project_is_refused_with_zero_io(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize(
        "sess-badwrite", session_tags=dict(SCOPED_TAGS, projects="beta")
    )
    before = len(client.calls)

    result = json.loads(
        provider.handle_tool_call(
            "fabric_write", {"content": "nope", "project": "gamma"}
        )
    )
    assert result["status"] == "refused"
    assert result["ok"] is False
    assert result["reason"] == REASON_UNDECLARED_NAMESPACE
    assert len(client.calls) == before, "a refused write performs no wire I/O"


# ---------------------------------------------------------------------------
# AC4 — declaration visible on the binding surface and in the receipt
# ---------------------------------------------------------------------------


def test_ac4_binding_rows_and_mounts_name_the_declared_set(tmp_path):
    tags = dict(SCOPED_TAGS, projects="beta")
    provider, client = _provider(
        tmp_path, tags=tags, extra_layers=[("L2-beta", "duckbrain://ns/beta/kinds/*")]
    )
    scope = provider.namespace_scope
    assert scope is not None
    declared = set(scope.read_namespaces)
    assert declared == {ACME, "beta"}

    binding_ns = _binding_namespaces(client)
    assert binding_ns == [ACME, "beta"], "one binding row read per declared space"
    for call in client.calls_of("apply_mounts"):
        assert call["project_ns"] in declared
        for mount in call["mounts"]:
            assert mount["uri"].split("/")[3] in declared
    # the receipt reproduces the declared set (audit trail, not storage).
    assert _declaration_receipts(client)[0]["declarations"]["namespaces"] == [
        ACME,
        "beta",
    ]


# ---------------------------------------------------------------------------
# AC5 — undeclared / implicit cross-project access refused, zero I/O
# ---------------------------------------------------------------------------


def test_ac5_t0_layer_of_an_undeclared_namespace_is_refused_with_zero_io(tmp_path):
    provider, client = _provider(
        tmp_path,
        tags=dict(SCOPED_TAGS, projects="beta"),
        extra_layers=[("L2-gamma", "duckbrain://ns/gamma/kinds/*")],
    )
    (refused,) = _refused_mounts(provider)
    assert refused.layer_id == "L2-gamma"
    assert refused.detail.startswith(REASON_UNDECLARED_NAMESPACE)
    assert "gamma" not in "".join(_mount_namespaces(client))
    for _verb, payload in client.calls:
        assert "gamma" not in json.dumps(payload, default=str)


def test_ac5_manual_mount_of_an_undeclared_namespace_is_refused(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-manual", session_tags=dict(SCOPED_TAGS, projects="beta"))
    before = len(client.calls)

    result = json.loads(
        provider.handle_tool_call(
            "fabric_mount",
            {"uri": "duckbrain://ns/gamma/kinds/*", "layer_id": "L2-project"},
        )
    )
    assert result["status"] == "refused"
    assert result["reason"] == REASON_UNDECLARED_NAMESPACE
    assert len(client.calls) == before


def test_ac5_manual_mount_of_a_declared_namespace_uses_that_namespace(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize(
        "sess-manual-ok", session_tags=dict(SCOPED_TAGS, projects="beta")
    )

    result = json.loads(
        provider.handle_tool_call(
            "fabric_mount",
            {"uri": "duckbrain://ns/beta/kinds/*", "layer_id": "L2-project"},
        )
    )
    assert result["status"] == "ok"
    assert client.calls_of("apply_mounts")[-1]["project_ns"] == "beta"


def test_ac5_dropped_namespace_uri_is_refused_fail_closed(make_provider):
    """A uri that claims a namespace slot but names nothing usable
    (``duckbrain://ns/``) is unprovable -> refused, no wire I/O."""
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-malformed", session_tags=dict(SCOPED_TAGS))
    before = len(client.calls)

    result = json.loads(
        provider.handle_tool_call(
            "fabric_mount",
            {"uri": "duckbrain://ns//kinds/*", "layer_id": "L2-project"},
        )
    )
    assert result["status"] == "refused"
    assert result["reason"] == REASON_UNDECLARED_NAMESPACE
    assert len(client.calls) == before


# ---------------------------------------------------------------------------
# AC6 — Jev arbitrates ONLY ambiguous declarations
# ---------------------------------------------------------------------------


def test_ac6_conflicting_declarations_are_refused_and_arbitrated_once(tmp_path):
    engine = _CountingEngine()
    client = RecordingWireClient()
    provider = MemoryFabricProvider(
        config_root=write_profile(tmp_path, _profile_yaml()),
        client=client,
        typed_engine=engine,
    )
    provider.initialize(
        SESSION,
        session_tags=dict(SCOPED_TAGS, projects="beta", declared_projects="gamma"),
    )

    grade = provider.session_grade
    assert grade is not None
    assert grade.scoped is True, "the identity itself is fine"
    scope = provider.namespace_scope
    assert scope is not None
    assert scope.ambiguous is True
    assert scope.declared == (), "a conflicting declaration expands nothing"
    assert scope.read_namespaces == (ACME,)
    # deterministic refusal: no beta/gamma read on the wire.
    assert _binding_namespaces(client) == [ACME]
    assert _mount_namespaces(client) == [ACME]

    assert len(engine.requests) == 1, "arbitrated exactly once"
    request = engine.requests[0]
    assert request.decision == typed_decisions.DECISION_DECLARATION_AMBIGUITY
    assert request.verb == typed_decisions.VERB_ARBITRATE_DECLARATION
    assert request.values == {"projects": "beta", "declared_projects": "gamma"}

    declaration_receipt = _declaration_receipts(client)[0]
    assert declaration_receipt["declarations"]["ambiguous"] is True
    assert declaration_receipt["declarations"]["namespaces"] == [ACME]
    (call,) = declaration_receipt["engine_calls"]
    assert call["verb"] == typed_decisions.VERB_ARBITRATE_DECLARATION
    assert call["verdict_ref"], "a real decision is receipted, not invented"


def test_ac6_agreeing_declaration_sources_do_not_need_arbitration(tmp_path):
    engine = _CountingEngine()
    client = RecordingWireClient()
    provider = MemoryFabricProvider(
        config_root=write_profile(tmp_path, _profile_yaml()),
        client=client,
        typed_engine=engine,
    )
    provider.initialize(
        SESSION,
        session_tags=dict(SCOPED_TAGS, projects="beta", declared_projects="beta"),
    )
    assert engine.requests == [], "Jev arbitrates ONLY ambiguous declarations"
    scope = provider.namespace_scope
    assert scope is not None
    assert scope.read_namespaces == (ACME, "beta")
    assert scope.source == "tags:projects,declared_projects"


def test_ac6_no_engine_configured_keeps_refusal_and_records_the_failure(tmp_path):
    client = RecordingWireClient()
    provider, client = _provider(
        tmp_path,
        tags=dict(SCOPED_TAGS, projects="beta", declared_projects="gamma"),
        typed_decisions_value="off",
        client=client,
    )
    scope = provider.namespace_scope
    assert scope is not None
    assert scope.read_namespaces == (ACME,)
    (call,) = _declaration_receipts(client)[0]["engine_calls"]
    assert call["engine"] == typed_decisions.ENGINE_NONE
    assert call["error"], "the absent engine is recorded, never hidden"
    assert call["verdict_ref"] == ""
    assert call["fallback"] == typed_decisions.FALLBACK_DETERMINISTIC


def test_ac6_failing_engine_receipts_failure_and_keeps_deterministic_refusal(tmp_path):
    client = RecordingWireClient()
    provider, client = _provider(
        tmp_path,
        tags=dict(SCOPED_TAGS, projects="beta", declared_projects="gamma"),
        typed_engine=_FailingEngine(),
        client=client,
    )
    scope = provider.namespace_scope
    assert scope is not None
    assert scope.read_namespaces == (ACME,)
    (call,) = _declaration_receipts(client)[0]["engine_calls"]
    assert call["verdict_ref"] == ""
    assert "429" in call["error"]
    assert call["fallback"] == typed_decisions.FALLBACK_DETERMINISTIC
    assert _mount_namespaces(client) == [ACME]


# ---------------------------------------------------------------------------
# AC7 — the turn path keeps every namespace's rows in its own namespace
# ---------------------------------------------------------------------------


def test_ac7_turn_transactions_are_grouped_per_declared_namespace(tmp_path):
    tags = dict(SCOPED_TAGS, projects="beta")
    provider, client = _provider(
        tmp_path,
        tags=tags,
        extra_layers=[("L2-beta", "duckbrain://ns/beta/kinds/*")],
    )
    acme_uri = next(
        m.uri
        for m in provider.mount_entries
        if m.namespace == ACME and m.status == "applied"
    )
    beta_uri = next(
        m.uri
        for m in provider.mount_entries
        if m.namespace == "beta" and m.status == "applied"
    )
    provider.deliver_mount_content(acme_uri, "acme-marker")
    provider.deliver_mount_content(beta_uri, "beta-marker")

    pack = provider.prefetch("q")
    assert "acme-marker" in pack and "beta-marker" in pack

    before = len(client.calls_of("apply_mounts"))
    provider.sync_turn("u", "a")
    turn_calls = client.calls_of("apply_mounts")[before:]
    assert sorted(call["project_ns"] for call in turn_calls) == sorted([ACME, "beta"])
    keys = [call["idempotency_key"] for call in turn_calls]
    assert len(set(keys)) == len(keys), "per-namespace calls need distinct keys"
    for call in turn_calls:
        for mount in call["mounts"]:
            assert mount["uri"].split("/")[3] == call["project_ns"]
