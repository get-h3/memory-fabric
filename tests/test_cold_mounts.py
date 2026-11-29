"""MFP-006 — cold-K unmount, server-side budget deltas, floors/pins, reslices.

Authority: ``~/duckbrain/docs/design/memory-fabric-protocol-mvp.md``

* sec 1 / ``POST /api/fabric/v1/mounts``: mount rows + budget deltas applied
  SERVER-SIDE in one transaction envelope. A plugin read-compute-PATCH of an
  absolute ``token_cost_chars`` is an application-level lost update the store
  cannot see, so every mutating request carries a signed ``delta_chars``.
  Slices COEXIST per uri and a reslice is a new row + unmount of the old
  (``mount_key = hash(session_id|uri|slice)`` is the single-column PK).
* sec 2: per-layer ``floor``, ``pin: while_task_resolves``, and
  ``triggers.t5_cold_turns`` (the cold-K knob).
* sec 3 item 3 (plugin skeleton): cold-K unmount, receipts every turn,
  configured-but-unreachable backend = deterministic-only turn, never an error.

Every test here is bind-free (no socket): the wire is the recording double from
``conftest`` and the package's own stub is I/O-free by contract.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping

from memory_fabric import MemoryFabricProvider
from memory_fabric.controller import (
    REASON_BUDGET_FLOOR,
    TRIGGER_COLD_UNMOUNT,
    TRIGGER_RESLICE,
    MountEntry,
    effective_session_id,
    mount_delta,
    mount_key,
)

from conftest import (
    DEFAULT_CODING_YAML,
    RecordingWireClient,
    SCOPED_TAGS,
    write_profile,
)

SESSION = "sess-cold"
# The effective wire identity of the scoped SESSION (MFP-012).
SESSION_ID = effective_session_id(SESSION, SCOPED_TAGS)
L2_URI_FRAGMENT = "kinds/*"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _profile_yaml(k=None, floor_l2=None):
    """The shipped template with the knobs this row exercises adjusted."""
    text = DEFAULT_CODING_YAML
    if k is not None:
        text = text.replace("t5_cold_turns: 8", f"t5_cold_turns: {k}")
    if floor_l2 is not None:
        text = text.replace(
            "ceiling: 1200                # chars; floor: 0",
            f"ceiling: 1200\n    floor: {floor_l2}",
        )
    return text


def _provider(tmp_path, *, client=None, k=2, floor_l2=None, tags=None):
    """A scoped provider on an isolated profile; returns (provider, client)."""
    root = write_profile(tmp_path, _profile_yaml(k=k, floor_l2=floor_l2))
    client = client if client is not None else RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize(SESSION, session_tags=dict(tags or SCOPED_TAGS))
    return provider, client


def _applied(provider):
    return [m for m in provider.mount_entries if m.status == "applied"]


def _keys_deep(value):
    """Every mapping key anywhere in a recorded payload (recursive)."""
    if isinstance(value, Mapping):
        for key, item in value.items():
            yield key
            yield from _keys_deep(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _keys_deep(item)


def _entry(
    ceiling=1200, content="", slice_name="whole", uri="duckbrain://ns/p/kinds/*"
):
    return MountEntry(
        uri=uri,
        layer_id="L2-project",
        slice_name=slice_name,
        pinned=False,
        ceiling=ceiling,
        source_rule="manual",
        status="applied",
        content=content,
    )


# ---------------------------------------------------------------------------
# AC2 — mount identity + signed deltas (pure helpers)
# ---------------------------------------------------------------------------


def test_mount_key_is_the_stable_session_uri_slice_hash():
    expected = hashlib.sha256(b"s-1|duckbrain://x|whole").hexdigest()
    assert mount_key("s-1", "duckbrain://x", "whole") == expected
    # stable = same inputs, same key, every call
    assert mount_key("s-1", "duckbrain://x", "whole") == mount_key(
        "s-1", "duckbrain://x", "whole"
    )
    # and every component participates (slices coexist, sessions multiplex)
    assert mount_key("s-2", "duckbrain://x", "whole") != expected
    assert mount_key("s-1", "duckbrain://x", "head") != expected
    assert mount_key("s-1", "duckbrain://y", "whole") != expected


def test_mount_delta_is_signed_and_never_an_absolute():
    entry = _entry(ceiling=1200)
    # no prior recorded chars -> the current POSITIVE delta only
    assert mount_delta(entry, 0, None) == 0
    assert mount_delta(entry, 412, None) == 412
    # signed differences
    assert mount_delta(entry, 412, 412) == 0
    assert mount_delta(entry, 700, 412) == 288
    assert mount_delta(entry, 300, 700) == -400  # served chars shrank
    assert mount_delta(entry, 0, 700) == -700  # row release
    # ceiling-clamped: a mount can only serve its ceiling-clipped tail
    assert mount_delta(entry, 5000, None) == 1200
    assert mount_delta(entry, 5000, 1200) == 0
    assert isinstance(mount_delta(entry, 412, 412), int)


def test_mount_requests_carry_delta_chars_and_never_an_absolute_budget(tmp_path):
    provider, client = _provider(tmp_path, k=2)
    manual = json.loads(
        provider.handle_tool_call(
            "fabric_mount", {"uri": "duckbrain://manual", "layer_id": "L2-project"}
        )
    )
    assert manual["status"] == "ok"

    mount_calls = client.calls_of("apply_mounts")
    assert len(mount_calls) == 2, "T0 + the manual mount"
    for payload in mount_calls:
        assert payload["mounts"], "each of these is a mount request"
        for mount in payload["mounts"]:
            assert isinstance(mount["delta_chars"], int)
            assert mount["delta_chars"] == 0  # nothing served yet
            assert "token_cost_chars" not in mount
    # the absolute budget never appears anywhere on the wire
    assert "token_cost_chars" not in set(_keys_deep(client.calls))


def test_touch_reports_only_the_positive_delta_for_an_unreported_mount(tmp_path):
    provider, client = _provider(tmp_path, k=99)  # far from any cold trigger
    uri = _applied(provider)[0].uri
    provider.deliver_mount_content(uri, "X" * 5000)
    calls_after_init = len(client.calls_of("apply_mounts"))

    provider.sync_turn("q", "a")

    calls = client.calls_of("apply_mounts")
    assert len(calls) == calls_after_init + 1, "one touch transaction for the turn"
    payload = calls[-1]
    assert payload["unmounts"] == [] and payload["reslices"] == []
    touch = next(m for m in payload["mounts"] if m["uri"] == uri)
    # never reported before -> the positive delta only, ceiling-clamped to the
    # 1200 chars the L2 layer can actually serve (5000 were fetched)
    assert touch["delta_chars"] == 1200
    assert provider.stats()["turn"] == 1
    assert provider.mount_entries[0].reported_chars == 1200

    # already reported: an unchanged mount sends no second touch
    before = len(client.calls_of("apply_mounts"))
    provider.sync_turn("q2", "a2")
    assert len(client.calls_of("apply_mounts")) == before


def test_touch_delta_is_signed_when_served_chars_shrink(tmp_path):
    provider, client = _provider(tmp_path, k=99)
    uri = _applied(provider)[0].uri
    provider.deliver_mount_content(uri, "X" * 5000)
    provider.sync_turn()  # reports +1200
    provider.deliver_mount_content(uri, "Y" * 700)
    provider.sync_turn()  # reports 700 - 1200

    touch = next(
        m for m in client.calls_of("apply_mounts")[-1]["mounts"] if m["uri"] == uri
    )
    assert touch["delta_chars"] == -500
    assert "token_cost_chars" not in set(_keys_deep(client.calls))


def test_unmount_release_rides_as_a_signed_delta(tmp_path):
    provider, client = _provider(tmp_path, k=99)
    entry = _applied(provider)[0]
    uri = entry.uri
    provider.deliver_mount_content(uri, "X" * 5000)
    provider.sync_turn()  # reported 1200

    result = json.loads(provider.handle_tool_call("fabric_unmount", {"uri": uri}))
    assert result["status"] == "ok"

    payload = client.calls_of("apply_mounts")[-1]
    release = payload["unmount_deltas"][0]
    assert release["mount_key"] == mount_key(
        SESSION_ID, uri, entry.slice_name
    )
    assert release["delta_chars"] == -1200  # signed release, not an absolute
    assert "token_cost_chars" not in set(_keys_deep(client.calls))


# ---------------------------------------------------------------------------
# AC1 — cold-K unmount
# ---------------------------------------------------------------------------


def test_cold_k_unmounts_non_pinned_applied_mounts_at_the_trigger(tmp_path):
    provider, client = _provider(tmp_path, k=2)
    assert provider.stats()["cold_k"] == 2
    applied = _applied(provider)
    assert applied, "the tagged spawn self-mounts at least one slice"
    calls_after_t0 = len(client.calls_of("apply_mounts"))

    provider.sync_turn("t1", "a")
    assert provider.stats()["cold_turns"] == 1
    assert len(client.calls_of("apply_mounts")) == calls_after_t0, (
        "no mutation before K"
    )

    provider.sync_turn("t2", "b")
    payload = client.calls_of("apply_mounts")[-1]
    assert len(client.calls_of("apply_mounts")) == calls_after_t0 + 1
    assert payload["trigger"] == TRIGGER_COLD_UNMOUNT
    assert payload["turn"] == 2
    assert payload["idempotency_key"] == f"{SESSION_ID}:t2:cold"
    # exactly the non-pinned applied rows, addressed by their synthetic keys
    assert sorted(payload["unmounts"]) == sorted(
        mount_key(SESSION_ID, m.uri, m.slice_name) for m in applied
    )
    assert sorted(d["mount_key"] for d in payload["unmount_deltas"]) == sorted(
        payload["unmounts"]
    )
    assert payload["mounts"] == [] and payload["reslices"] == []

    for entry in applied:
        assert entry.status == "unmounted"
        assert "cold" in entry.detail and "t5_cold_turns=2" in entry.detail
    assert provider.stats()["cold_turns"] == 0

    receipt_call = client.calls_of("append_receipt")[-1]
    receipt = receipt_call["receipt"]
    assert receipt["trigger"] == TRIGGER_COLD_UNMOUNT
    assert receipt["turn"] == 2
    assert sorted(receipt["evicted"]) == sorted(m.uri for m in applied)
    assert receipt["mounted"] == []
    assert receipt_call["idempotency_key"] == (
        f"{SESSION_ID}:t2:{TRIGGER_COLD_UNMOUNT}"
    )


def test_pinned_mounts_are_never_cold_unmounted(tmp_path):
    provider, client = _provider(tmp_path, k=1)  # SCOPED_TAGS carries task_id
    l3_uri = "auger://spec/MFP-006/*"
    mounted = json.loads(
        provider.handle_tool_call(
            "fabric_mount", {"uri": l3_uri, "layer_id": "L3-task"}
        )
    )
    assert mounted["status"] == "ok"

    provider.sync_turn("t1", "a")

    payload = client.calls_of("apply_mounts")[-1]
    assert payload["trigger"] == TRIGGER_COLD_UNMOUNT
    l3_key = mount_key(SESSION_ID, l3_uri, "whole")
    assert l3_key not in payload["unmounts"], "a pinned mount is never cold-unmounted"
    l3 = next(m for m in provider.mount_entries if m.uri == l3_uri)
    assert l3.status == "applied"
    # everything the transaction DID unmount was unpinned
    for key in payload["unmounts"]:
        unmounted = next(
            m
            for m in provider.mount_entries
            if mount_key(SESSION_ID, m.uri, m.slice_name) == key
        )
        assert unmounted.status == "unmounted"


def test_cold_counter_resets_on_a_mount_hit(tmp_path):
    provider, client = _provider(tmp_path, k=2)
    uri = _applied(provider)[0].uri

    provider.sync_turn("t1", "a")
    assert provider.stats()["cold_turns"] == 1

    provider.deliver_mount_content(uri, "served payload " * 40)
    assert uri in provider.prefetch("q")  # delivery = a hit
    provider.sync_turn("t2", "b")
    assert provider.stats()["cold_turns"] == 0

    # the streak starts over, so nothing is unmounted yet
    provider.sync_turn("t3", "c")
    assert provider.stats()["cold_turns"] == 1
    assert _applied(provider)


def test_cold_wire_failure_keeps_the_trigger_pending(tmp_path):
    client = RecordingWireClient()
    provider, _ = _provider(tmp_path, client=client, k=1)
    applied = _applied(provider)
    assert applied
    client.fail_verbs = ("apply_mounts",)

    provider.sync_turn("t1", "a")

    # degraded deterministic-only: statuses untouched, counter still AT K
    assert provider.stats()["cold_turns"] == 1
    assert all(m.status == "applied" for m in applied)
    assert "apply_mounts" in provider.stats()["degraded_reason"]

    # the wire returns: the pending trigger fires on the very next turn
    client.fail_verbs = ()
    provider.sync_turn("t2", "b")
    assert provider.stats()["cold_turns"] == 0
    assert all(m.status == "unmounted" for m in applied)
    assert client.calls_of("apply_mounts")[-1]["trigger"] == TRIGGER_COLD_UNMOUNT


def test_unscoped_sync_turn_never_touches_the_wire(tmp_path):
    root = write_profile(tmp_path, _profile_yaml(k=1))
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize("sess-unscoped")  # no tags: fail-closed

    provider.sync_turn("x", "y")
    provider.sync_turn("x2", "y2")

    assert client.calls == []
    assert provider.stats()["cold_turns"] == 0
    assert provider.stats()["turn"] == 0


# ---------------------------------------------------------------------------
# AC3 — floors hold (refused locally, no network call)
# ---------------------------------------------------------------------------


def test_floor_refuses_an_unmount_locally_with_no_network_call(tmp_path):
    provider, client = _provider(tmp_path, k=99, floor_l2=400)
    uri = _applied(provider)[0].uri
    calls_before = len(client.calls)

    result = json.loads(provider.handle_tool_call("fabric_unmount", {"uri": uri}))

    assert result["status"] == "refused"
    assert result["ok"] is False
    assert result["reason"] == REASON_BUDGET_FLOOR
    assert result["floor"] == 400
    assert REASON_BUDGET_FLOOR in result["error"] and "floor" in result["error"]
    assert len(client.calls) == calls_before, (
        "a refused proposal never reaches the wire"
    )
    assert any(m.uri == uri and m.status == "applied" for m in provider.mount_entries)


def test_floor_holds_when_another_mount_still_meets_it(tmp_path):
    provider, client = _provider(tmp_path, k=99, floor_l2=400)
    keep_uri = "duckbrain://ns/proj-acme/kinds/prd"
    drop_uri = _applied(provider)[0].uri
    mounted = json.loads(
        provider.handle_tool_call(
            "fabric_mount", {"uri": keep_uri, "layer_id": "L2-project"}
        )
    )
    assert mounted["status"] == "ok"
    provider.deliver_mount_content(keep_uri, "Z" * 600)
    provider.sync_turn()  # reports 600 served chars for the remaining mount

    result = json.loads(provider.handle_tool_call("fabric_unmount", {"uri": drop_uri}))

    assert result["status"] == "ok"
    assert drop_uri not in [m.uri for m in provider.mount_entries]
    assert client.calls_of("apply_mounts")[-1]["unmounts"] == [drop_uri]


def test_cold_skips_a_floor_protected_layer_without_a_network_call(tmp_path):
    provider, client = _provider(tmp_path, k=1, floor_l2=400)
    applied = _applied(provider)
    assert applied
    calls_before = len(client.calls)

    provider.sync_turn("t1", "a")

    assert len(client.calls) == calls_before, "no unmount, no receipt, no touch"
    assert provider.stats()["cold_turns"] == 0  # the refused proposal is closed
    for entry in applied:
        assert entry.status == "applied"
        assert REASON_BUDGET_FLOOR in entry.detail
        assert "floor 400" in entry.detail


# ---------------------------------------------------------------------------
# AC4 — the L3 pin (while_task_resolves) and its expiry
# ---------------------------------------------------------------------------


def test_l3_pin_does_not_protect_without_a_task_id(tmp_path):
    tags = {key: value for key, value in SCOPED_TAGS.items() if key != "task_id"}
    provider, client = _provider(tmp_path, k=1, tags=tags)
    l3_uri = "auger://spec/no-task/*"
    mounted = json.loads(
        provider.handle_tool_call(
            "fabric_mount", {"uri": l3_uri, "layer_id": "L3-task"}
        )
    )
    assert mounted["status"] == "ok"

    provider.sync_turn("t1", "a")

    payload = client.calls_of("apply_mounts")[-1]
    assert payload["trigger"] == TRIGGER_COLD_UNMOUNT
    # fail-closed, not inferred: with no graded task_id the pin does not hold,
    # so the row is cold-unmountable — and the pin-expired layer's floor (400)
    # stops protecting it too.
    assert mount_key(SESSION_ID, l3_uri, "whole") in payload["unmounts"]
    l3 = next(m for m in provider.mount_entries if m.uri == l3_uri)
    assert l3.status == "unmounted"


# ---------------------------------------------------------------------------
# AC5 — reslice: new row + unmount of the old, ONE transaction
# ---------------------------------------------------------------------------


def test_reslice_sends_reslice_and_old_row_unmount_in_one_transaction(tmp_path):
    provider, client = _provider(tmp_path, k=99)
    entry = _applied(provider)[0]
    old_slice = entry.slice_name
    old_key = mount_key(SESSION_ID, entry.uri, old_slice)
    provider.deliver_mount_content(entry.uri, "X" * 5000)
    provider.sync_turn()  # reported 1200 served chars
    calls_before = len(client.calls_of("apply_mounts"))

    result = provider.reslice(entry.uri, "task-packet")

    assert result["status"] == "ok" and result["ok"] is True
    assert result["old_slice"] == old_slice
    assert result["slice"] == "task-packet"
    assert result["mount_key"] == old_key
    assert len(client.calls_of("apply_mounts")) == calls_before + 1, "one transaction"

    payload = client.calls_of("apply_mounts")[-1]
    assert payload["trigger"] == TRIGGER_RESLICE
    assert payload["reslices"] == [
        {
            "mount_key": old_key,
            "slice": "task-packet",
            "uri": entry.uri,
            "from_slice": old_slice,
        }
    ]
    assert payload["unmounts"] == [old_key], "the old slice's row is unmounted"
    assert payload["unmount_deltas"] == [
        {
            "mount_key": old_key,
            "uri": entry.uri,
            "slice": old_slice,
            "delta_chars": -1200,
        }
    ]
    assert payload["mounts"] == []

    # in-memory replacement happens ONLY after the wire accepted it; the old row
    # survives as unmounted history (mounted_at history lives in the rows)
    assert entry.status == "unmounted"
    assert "task-packet" in entry.detail
    live = _applied(provider)
    assert sorted(m.slice_name for m in live) == ["kind:prd", "task-packet"]
    assert live[0].reported_chars == 0
    assert "token_cost_chars" not in set(_keys_deep(client.calls))

    receipt_call = client.calls_of("append_receipt")[-1]
    assert receipt_call["receipt"]["trigger"] == TRIGGER_RESLICE
    assert receipt_call["receipt"]["mounted"] == [entry.uri]
    assert receipt_call["receipt"]["evicted"] == [entry.uri]
    assert receipt_call["receipt"]["evicted_chars"] == 1200
    assert receipt_call["idempotency_key"] == (
        f"{SESSION_ID}:t1:{TRIGGER_RESLICE}"
    )


def test_reslice_is_atomic_when_the_wire_is_unavailable(tmp_path):
    client = RecordingWireClient()
    provider, _ = _provider(tmp_path, client=client, k=99)
    entry = _applied(provider)[0]
    before = (len(provider.mount_entries), entry.slice_name, entry.status)
    client.fail_verbs = ("apply_mounts",)

    result = provider.reslice(entry.uri, "task-packet")

    assert result["status"] == "unavailable"
    assert result["verb"] == "apply_mounts"
    assert (len(provider.mount_entries), entry.slice_name, entry.status) == before
    assert "apply_mounts" in provider.stats()["degraded_reason"]


def test_reslice_refusals_never_touch_the_wire(tmp_path):
    provider, client = _provider(tmp_path, k=99)
    entry = _applied(provider)[0]
    calls_before = len(client.calls)

    assert provider.reslice("", "head")["status"] == "refused"
    assert provider.reslice("duckbrain://nope", "head")["status"] == "refused"
    assert provider.reslice(entry.uri, "")["status"] == "refused"
    assert provider.reslice(entry.uri, entry.slice_name)["status"] == "refused"
    assert len(client.calls) == calls_before


def test_reslice_is_refused_for_an_unscoped_session(tmp_path):
    root = write_profile(tmp_path, _profile_yaml(k=2))
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize("sess-unscoped")

    result = provider.reslice("duckbrain://x", "head")

    assert result["status"] == "refused"
    assert "fail-closed" in result["error"]
    assert client.calls == []


def test_fabric_reslice_tool_path_returns_a_json_string(tmp_path):
    provider, _client = _provider(tmp_path, k=99)
    entry = _applied(provider)[0]

    raw = provider.handle_tool_call(
        "fabric_reslice", {"uri": entry.uri, "new_slice": "head"}
    )

    assert isinstance(raw, str)
    parsed = json.loads(raw)
    assert parsed["tool"] == "fabric_reslice"
    assert parsed["ok"] is True
    assert parsed["slice"] == "head"


# ---------------------------------------------------------------------------
# AC6 — receipts: every cold unmount / reslice, gaps counted never raised
# ---------------------------------------------------------------------------


def test_receipt_gap_on_cold_unmount_is_counted_not_raised(tmp_path):
    client = RecordingWireClient()
    provider, _ = _provider(tmp_path, client=client, k=1)
    applied = _applied(provider)
    assert applied
    client.fail_verbs = ("append_receipt",)

    provider.sync_turn("t1", "a")  # cold unmount succeeds, receipt cannot append

    assert all(m.status == "unmounted" for m in applied), "the mutation survives"
    assert provider.stats()["receipt_gaps"] == 1
    assert "append_receipt" in provider.stats()["degraded_reason"]
    status = json.loads(provider.handle_tool_call("fabric_status"))
    assert status["ok"] is True and status["degraded_reason"]


def test_receipt_gap_on_reslice_is_counted_not_raised(tmp_path):
    client = RecordingWireClient()
    provider, _ = _provider(tmp_path, client=client, k=99)
    entry = _applied(provider)[0]
    client.fail_verbs = ("append_receipt",)

    result = provider.reslice(entry.uri, "head")

    assert result["status"] == "ok"
    assert entry.status == "unmounted"
    assert provider.stats()["receipt_gaps"] == 1


# ---------------------------------------------------------------------------
# AC7 — per-session state only, reset by initialize()
# ---------------------------------------------------------------------------


def test_cold_state_is_reset_by_initialize(tmp_path):
    provider, _client = _provider(tmp_path, k=2)
    provider.sync_turn("t1", "a")
    provider.sync_turn("t2", "b")
    assert provider.stats()["turn"] == 2
    assert provider.stats()["cold_turns"] == 0  # fired and cleared at K

    provider.initialize("sess-next", session_tags=dict(SCOPED_TAGS))

    stats = provider.stats()
    assert stats["session_id"] == effective_session_id(
        "sess-next", SCOPED_TAGS
    )
    assert stats["turn"] == 0
    assert stats["cold_turns"] == 0
    assert stats["receipt_gaps"] == 0
