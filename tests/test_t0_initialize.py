"""T0 mounts happen in initialize(), never in prefetch(); prefetch delivers the
tail of already-mounted content and never edits the immutable system base
(protocol doc sec 3 item 3.3: manager bounds external prefetch at 8s)."""

from __future__ import annotations

import json

import pytest

from memory_fabric import FabricWireClient, MemoryFabricProvider
from memory_fabric.client import (
    DUCKBRAIN_MEMORY_KINDS,
    DuckBrainReadClient,
    DuckBrainReadError,
    DuckBrainReadSettings,
    build_read_query,
)
from memory_fabric.controller import effective_session_id

from tests.conftest import (
    DEFAULT_CODING_YAML,
    RecordingWireClient,
    SCOPED_TAGS,
    write_profile,
)


def test_t0_mounts_execute_during_initialize(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-t0", session_tags=dict(SCOPED_TAGS))
    effective = effective_session_id("sess-t0", SCOPED_TAGS)

    # MFP-012: the scoped wire identity is the binding identity, and the
    # non-fatal binding read precedes the T0 transaction.
    assert client.verbs() == ["get_binding", "apply_mounts", "append_receipt"]
    assert client.calls_of("get_binding")[0]["session_id"] == effective
    mount_calls = client.calls_of("apply_mounts")
    assert len(mount_calls) == 1, "exactly one T0 mount transaction at initialize"
    payload = mount_calls[0]
    assert payload["session_id"] == effective
    assert provider.session_id == effective
    assert payload["trigger"] == "T0"
    assert payload["turn"] == 0
    assert payload["idempotency_key"] == f"{effective}:t0"
    assert len(payload["mounts"]) >= 1  # tagged spawn self-mounts >=1 slice
    assert all(m["uri"] for m in payload["mounts"])
    # and a T0 receipt attempt (new-family ledger; stub/recording double decides outcome)
    assert len(client.calls_of("append_receipt")) == 1


def test_binding_read_failure_is_nonfatal_and_t0_still_mounts(make_provider):
    """The binding read degrades like every other wire verb: one surfaced
    ``get_binding`` gap, then the T0 mounts still execute (MFP-012)."""
    client = RecordingWireClient(fail_verbs=("get_binding",))
    provider = make_provider(client=client)
    provider.initialize("sess-t0-binding-down", session_tags=dict(SCOPED_TAGS))

    assert client.calls_of("get_binding") != []
    assert "get_binding" in provider.degraded_reason
    assert any(m.status == "applied" for m in provider.mount_entries), (
        "the binding gap must not prevent the T0 mounts"
    )
    assert provider.prefetch("q") is not None


def test_prefetch_never_mounts(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-t1", session_tags=dict(SCOPED_TAGS))
    calls_after_init = list(client.calls)

    provider.prefetch("any user query")
    provider.prefetch("second turn query", session_id="sess-t1")

    assert client.calls == calls_after_init, "prefetch must not touch the wire"


def test_prefetch_delivers_tail_without_editing_system_base(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-t2", session_tags=dict(SCOPED_TAGS))

    base_before = provider.system_prompt_block()
    assert base_before  # scoped: a stable base line exists

    uri = next(m.uri for m in provider.mount_entries if m.status == "applied")
    provider.deliver_mount_content(uri, "HEAD-MARKER " + "X" * 5000)

    pack = provider.prefetch("q")
    assert pack.startswith("<memory-fabric")
    assert uri in pack
    # L2-project ceiling is 1200 -> only the TAIL is delivered, never the head
    assert "HEAD-MARKER" not in pack
    block = next(line for line in pack.splitlines() if uri in line)
    body = block.split(" :: ", 1)[1]
    assert len(body) == 1200
    assert body == ("HEAD-MARKER " + "X" * 5000)[-1200:]

    # repeated prefetch is stable, and the system base never moves
    assert provider.prefetch("q-again") == pack
    assert provider.system_prompt_block() == base_before


def test_prefetch_empty_when_no_content_fetched_yet(make_provider):
    provider = make_provider(client=RecordingWireClient())
    provider.initialize("sess-t3", session_tags=dict(SCOPED_TAGS))
    # T0 mounts exist, but no fetch path has attached content yet.
    assert any(m.status == "applied" for m in provider.mount_entries)
    assert provider.prefetch("q") == ""


def test_unscoped_prefetch_returns_nothing(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-t4")  # unscoped
    assert provider.prefetch("q") == ""
    assert provider.system_prompt_block() == ""


def test_unavailable_wire_degrades_deterministically(make_provider):
    """Default stub: configured-but-unreachable backend is a NORMAL state —
    no exception, mounts tracked as unapplied, turn stays deterministic."""
    provider = make_provider(client=FabricWireClient())
    provider.initialize("sess-t5", session_tags=dict(SCOPED_TAGS))

    assert provider.session_grade.scoped is True
    assert provider.degraded_reason  # surfaced, not raised
    assert all(m.status == "unapplied" for m in provider.mount_entries)
    assert provider.mount_entries, "the plan is still tracked for the record"
    assert provider.prefetch("q") == ""  # deterministic-only turn

    status = json.loads(provider.handle_tool_call(name="fabric_status"))
    assert status["ok"] is True
    assert status["degraded_reason"]


def test_t0_mount_request_carries_rule_and_layer_provenance(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-t6", session_tags=dict(SCOPED_TAGS))
    mounts = client.calls_of("apply_mounts")[0]["mounts"]
    l2 = next(m for m in mounts if m["layer_id"] == "L2-project")
    assert l2["source_rule"] == "recent-5"
    assert l2["ceiling"] == 1200
    assert l2["slice"] == "last_n_completed:5"


def test_every_t0_firing_rule_mounts_as_coexisting_slices(make_provider):
    """Both project_load rules on L2 mount: slices coexist per uri."""
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-rules", session_tags=dict(SCOPED_TAGS))

    l2_rows = [
        m
        for m in client.calls_of("apply_mounts")[0]["mounts"]
        if m["layer_id"] == "L2-project"
    ]
    assert [m["source_rule"] for m in l2_rows] == ["recent-5", "prd-on-load"]
    assert [m["slice"] for m in l2_rows] == [
        "last_n_completed:5",
        "kind:prd",
    ]
    assert len({m["uri"] for m in l2_rows}) == 1
    assert len({(m["uri"], m["slice"]) for m in l2_rows}) == 2


def test_take_to_memory_kind_mapping_and_local_refusal():
    accepted = {
        "person",
        "event",
        "concept",
        "message",
        "config",
        "raw_note",
        "lesson",
        "completed",
        "prd",
    }
    assert DUCKBRAIN_MEMORY_KINDS == accepted
    settings = DuckBrainReadSettings("http://127.0.0.1:1", "TEST", "token", 1, 50)
    uri = "duckbrain://ns/fabric-pilot/kinds/*"
    for kind in accepted:
        assert build_read_query(uri, f"kind:{kind}", settings) == {
            "namespace": "fabric-pilot",
            "domain": kind,
            "limit": "50",
        }
    query = build_read_query(uri, "last_n_completed:5", settings)
    assert query == {"namespace": "fabric-pilot", "limit": "50"}
    assert query.completed_limit == 5
    assert build_read_query(uri, "last_n_completed:10", settings)["limit"] == "50"
    client = DuckBrainReadClient(settings)
    calls = []
    client._urlopen = lambda *args, **kwargs: calls.append(args)
    for kind in ("spec_packet", "incident", "decision", "other"):
        with pytest.raises(DuckBrainReadError, match="KIND_NOT_IN_ENUM"):
            client.fetch_slice(uri, f"kind:{kind}")
    assert calls == []


def test_non_lowercase_or_malformed_placeholder_fails_closed(tmp_path):
    """A placeholder is never mounted literally, whatever its spelling."""
    for placeholder in ("{Project}", "{task-id}", "{project"):
        yaml_text = DEFAULT_CODING_YAML.replace(
            "duckbrain://ns/{project}/kinds/*",
            f"duckbrain://ns/{placeholder}/kinds/*",
        )
        root = write_profile(tmp_path / placeholder.strip("{} -"), yaml_text)
        client = RecordingWireClient()
        provider = MemoryFabricProvider(config_root=root, client=client)
        provider.initialize("sess-placeholder", session_tags=dict(SCOPED_TAGS))

        l2 = next(m for m in provider.mount_entries if m.layer_id == "L2-project")
        assert l2.status == "skipped", placeholder
        assert "placeholder" in l2.detail
        assert "apply_mounts" not in client.verbs()


def test_disabled_provider_is_parked_with_no_provider_io(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client, enabled=False)

    provider.initialize("sess-parked", session_tags=dict(SCOPED_TAGS))

    assert client.calls == []
    assert provider.mount_entries == ()
    assert provider.system_prompt_block() == ""
    assert provider.session_grade.scoped is False
    assert "disabled" in provider.session_grade.reason
    assert provider.unavailable_reason() == "plugin disabled"


def test_every_mount_payload_carries_delta_chars_and_never_an_absolute(make_provider):
    """Budget law (protocol doc sec 1.1): mutating mount payloads carry a
    signed ``delta_chars`` and NEVER an absolute ``token_cost_chars`` — a T0
    mount has served nothing yet, so its opening delta is 0."""
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-delta", session_tags=dict(SCOPED_TAGS))

    calls = client.calls_of("apply_mounts")
    assert calls, "T0 mounts executed"
    for payload in calls:
        for mount in payload["mounts"]:
            assert isinstance(mount["delta_chars"], int)
            assert mount["delta_chars"] == 0  # nothing served at T0 open
            assert "token_cost_chars" not in mount
