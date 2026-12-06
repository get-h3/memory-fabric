"""MFP-046 — record-scale and retention governance.

The plugin owns POLICY only (two-system law): caps refuse pre-wire,
compaction/TTL produce proposals and receipts, and nothing here deletes.
Storage of record is DuckBrain.

AC coverage map:
  AC1 per-record byte cap pre-wire .............. test_record_cap_*,
                                                  test_per_kind_cap_*
  AC2 revision caps + receipted compaction ...... test_compaction_*,
                                                  test_pinned_*
  AC3 classes, defaults, overrides, no silent
      class change through update ............... test_retention_classes_*,
                                                  test_per_project_override_*,
                                                  test_override_*,
                                                  test_unknown_retention_class_*,
                                                  test_class_change_*,
                                                  test_update_with_*
  AC4 TTL dry-run default + deletion receipts ... test_ttl_*
  AC5 tombstone default, owner-gated hard delete  test_hard_delete_*,
                                                  test_forget_*
  AC6 namespace soft/hard caps warn + propose ... test_namespace_*
  AC7 read-only budget tool ..................... test_fabric_budget_*
  AC8 suite + per-class storage cost docs ....... suite-wide +
                                                  test_docs_state_*
"""

from __future__ import annotations

import json

import pytest

from memory_fabric import record_contract as rc
from memory_fabric import retention
from memory_fabric.retention import (
    OwnerApproval,
    ProjectOverride,
    RetentionPolicy,
    default_policy,
)
from tests.conftest import RecordingWireClient, SCOPED_TAGS

NOW = 1_800_000_000.0  # fixed epoch; the module never reads a clock

# The shipped namespace caps, cited from the module so a config change moves
# both sides together instead of silently failing these assertions.
DEFAULT_SOFT = retention.DEFAULT_NAMESPACE_SOFT_BYTES
DEFAULT_HARD = retention.DEFAULT_NAMESPACE_HARD_BYTES


def call(provider, name, **kwargs):
    return json.loads(provider.handle_tool_call(name, kwargs))


def _scoped(make_provider, client=None, policy=None, **tags):
    client = client if client is not None else RecordingWireClient()
    kwargs = {"client": client}
    if policy is not None:
        kwargs["retention_policy"] = policy
    provider = make_provider(**kwargs)
    provider.initialize("retention-session", session_tags=dict(SCOPED_TAGS, **tags))
    return provider, client


def _forget(provider, record_id, **extra):
    return call(
        provider,
        "fabric_forget",
        record_id=record_id,
        expected_revision=1,
        **extra,
    )


# ---------------------------------------------------------------------------
# AC1 — per-record byte cap enforced pre-wire, machine-readable reason
# ---------------------------------------------------------------------------


def test_record_cap_at_boundary_is_allowed_pure():
    policy = default_policy()
    assert (
        retention.check_record_cap(
            rc.RECORD_MAX_CANONICAL_BYTES, "raw_note", policy, "proj-acme"
        )
        is None
    )


def test_record_cap_one_byte_over_refused_pure():
    policy = default_policy()
    refusal = retention.check_record_cap(
        rc.RECORD_MAX_CANONICAL_BYTES + 1, "raw_note", policy, "proj-acme"
    )
    assert refusal is not None
    assert refusal.reason == "SIZE_OVER_CAP"
    assert refusal.fields["cap"] == rc.RECORD_MAX_CANONICAL_BYTES
    assert refusal.fields["record_bytes"] == rc.RECORD_MAX_CANONICAL_BYTES + 1


def test_record_cap_one_byte_over_refused_pre_wire(make_provider):
    provider, client = _scoped(make_provider)
    # Learn the fixed per-request overhead from a small write, then size the
    # content so the canonical body lands exactly on the cap. The probe uses
    # the SAME key length so the body shape is identical.
    small = call(provider, "fabric_remember", key="k2", content="x")
    assert small["status"] == "ok"
    (write,) = client.calls_of("scoped_record")
    overhead = rc.canonical_byte_length(write["body"]) - len("x")
    at_cap = "x" * (rc.RECORD_MAX_CANONICAL_BYTES - overhead)
    before = len(client.calls)
    ok = call(provider, "fabric_remember", key="k2", content=at_cap)
    assert ok["status"] == "ok", ok
    over = call(provider, "fabric_remember", key="k3", content=at_cap + "x")
    assert over["status"] == "refused"
    assert over["code"] == "SIZE_OVER_CAP"
    assert over["cap"] == rc.RECORD_MAX_CANONICAL_BYTES
    assert over["record_bytes"] == rc.RECORD_MAX_CANONICAL_BYTES + 1
    assert over["persisted"] is False
    # The over-cap write never reached the wire (the at-cap one did).
    assert len(client.calls) == before + 1


def test_per_kind_cap_refused_pre_wire(make_provider):
    policy = default_policy(
        {"proj-acme": ProjectOverride(per_kind_bytes={"raw_note": 4096})}
    )
    provider, client = _scoped(make_provider, policy=policy)
    before = len(client.calls)
    result = call(provider, "fabric_remember", key="k", content="x" * 4096)
    assert result["status"] == "refused"
    assert result["code"] == "KIND_SIZE_OVER_CAP"
    assert result["cap"] == 4096
    assert result["kind"] == "raw_note"
    assert result["persisted"] is False
    assert len(client.calls) == before  # zero wire I/O


# ---------------------------------------------------------------------------
# AC2 — revision caps; oldest non-pinned compacted by explicit receipted policy
# ---------------------------------------------------------------------------


def test_compaction_selects_oldest_non_pinned_first():
    revisions = [
        {"revision": 1, "pinned": False},
        {"revision": 2, "pinned": False},
        {"revision": 3, "pinned": False},
        {"revision": 4, "pinned": False},
        {"revision": 5, "pinned": False},
        {"revision": 6, "pinned": False},
        {"revision": 7, "pinned": False},
    ]
    proposal = retention.select_compaction(revisions, 5)
    assert proposal.compact == (1, 2)  # oldest first
    assert proposal.kept == (3, 4, 5, 6, 7)
    assert proposal.warnings == ()


def test_pinned_revisions_are_never_compacted():
    revisions = [
        {"revision": 1, "pinned": True},
        {"revision": 2, "pinned": False},
        {"revision": 3, "pinned": False},
        {"revision": 4, "pinned": True},
        {"revision": 5, "pinned": False},
        {"revision": 6, "pinned": False},
    ]
    proposal = retention.select_compaction(revisions, 4)
    # Over by 2: the two oldest NON-PINNED go; pinned 1 and 4 stay.
    assert proposal.compact == (2, 3)
    assert proposal.kept == (1, 4, 5, 6)


def test_compaction_blocked_by_pins_warns_instead_of_deleting():
    revisions = [{"revision": n, "pinned": True} for n in range(1, 8)]
    proposal = retention.select_compaction(revisions, 5)
    assert proposal.compact == ()  # nothing may be compacted
    assert proposal.kept == tuple(range(1, 8))
    (warning,) = proposal.warnings
    assert warning.reason == "REVISION_CAP_PINNED"
    assert warning.fields["unresolved"] == 2


def test_compaction_is_an_explicit_receipted_proposal_never_a_deletion():
    revisions = [{"revision": n, "pinned": False} for n in range(1, 8)]
    proposal = retention.select_compaction(revisions, 5)
    assert proposal.reason == "COMPACTION_PROPOSAL"
    assert proposal.policy == "revision-cap:oldest-non-pinned-first"
    view = proposal.to_dict()
    assert view["reason"] == "COMPACTION_PROPOSAL"
    assert view["policy"] == "revision-cap:oldest-non-pinned-first"
    assert view["compact"] == [1, 2]
    # A proposal names the policy that WOULD act; there is no delete verb on it.
    assert "delete" not in view
    assert "executed" not in view


def test_compaction_under_cap_proposes_nothing():
    revisions = [{"revision": n, "pinned": False} for n in range(1, 4)]
    proposal = retention.select_compaction(revisions, 5)
    assert proposal.compact == ()
    assert proposal.kept == (1, 2, 3)
    assert proposal.warnings == ()


# ---------------------------------------------------------------------------
# AC3 — retention classes: defaults, per-project overrides, no silent change
# ---------------------------------------------------------------------------


def test_retention_classes_have_defaults_and_storage_costs():
    classes = default_policy().classes
    assert tuple(classes) == ("ephemeral", "working", "durable")
    assert classes["ephemeral"].ttl_days == 7
    assert classes["working"].ttl_days == 90
    assert classes["durable"].ttl_days is None  # never TTL-expires
    for name, class_policy in classes.items():
        assert class_policy.name == name
        assert class_policy.storage_cost  # AC8 doc string present


def test_per_project_override_changes_ttl_and_caps():
    policy = default_policy(
        {
            "proj-acme": ProjectOverride(
                ttl_days={"ephemeral": 2},
                per_record_bytes=8192,
                max_revisions=3,
            )
        }
    )
    effective = policy.for_project("proj-acme")
    assert effective.classes["ephemeral"].ttl_days == 2
    assert effective.classes["working"].ttl_days == 90  # default kept
    assert effective.per_record_bytes == 8192
    assert effective.max_revisions == 3
    other = policy.for_project("proj-beta")
    assert other.classes["ephemeral"].ttl_days == 7
    assert other.per_record_bytes == rc.RECORD_MAX_CANONICAL_BYTES


def test_override_naming_an_unknown_class_fails_closed():
    with pytest.raises(retention.PolicyError) as excinfo:
        default_policy({"proj-acme": ProjectOverride(ttl_days={"forever": 1})})
    assert excinfo.value.reason == "RETENTION_CLASS_UNKNOWN"


def test_override_naming_an_unknown_kind_fails_closed():
    with pytest.raises(retention.PolicyError) as excinfo:
        default_policy({"proj-acme": ProjectOverride(per_kind_bytes={"opinion": 10})})
    assert excinfo.value.reason == "KIND_NOT_IN_ENUM"


def test_unknown_retention_class_refused_pre_wire(make_provider):
    provider, client = _scoped(make_provider)
    before = len(client.calls)
    result = call(
        provider,
        "fabric_remember",
        key="k",
        content="x",
        retention_class="forever",
    )
    assert result["status"] == "refused"
    assert result["code"] == "RETENTION_CLASS_UNKNOWN"
    assert result["persisted"] is False
    assert len(client.calls) == before  # zero wire I/O


def test_known_retention_class_is_written_through(make_provider):
    provider, client = _scoped(make_provider)
    result = call(
        provider,
        "fabric_remember",
        key="k",
        content="x",
        retention_class="ephemeral",
    )
    assert result["status"] == "ok"
    (write,) = client.calls_of("scoped_record")
    assert write["body"]["retention_class"] == "ephemeral"


def test_class_change_through_update_is_refused(make_provider):
    provider, client = _scoped(make_provider)
    created = call(
        provider, "fabric_remember", key="k", content="v1", retention_class="working"
    )
    before = len(client.calls)
    result = call(
        provider,
        "fabric_update",
        record_id=created["record_id"],
        content="v2",
        expected_revision=1,
        retention_class="durable",
        current_retention_class="working",
    )
    assert result["status"] == "refused"
    assert result["code"] == "RETENTION_CLASS_CHANGE_REFUSED"
    assert result["current"] == "working"
    assert result["requested"] == "durable"
    assert result["persisted"] is False
    assert len(client.calls) == before  # zero wire I/O


def test_update_with_unknown_current_class_is_refused(make_provider):
    provider, client = _scoped(make_provider)
    created = call(provider, "fabric_remember", key="k", content="v1")
    before = len(client.calls)
    result = call(
        provider,
        "fabric_update",
        record_id=created["record_id"],
        content="v2",
        expected_revision=1,
        retention_class="durable",
    )
    assert result["status"] == "refused"
    assert result["code"] == "RETENTION_CLASS_CHANGE_REFUSED"
    assert len(client.calls) == before


def test_update_with_matching_class_is_allowed_and_never_sent(make_provider):
    provider, client = _scoped(make_provider)
    created = call(
        provider, "fabric_remember", key="k", content="v1", retention_class="working"
    )
    result = call(
        provider,
        "fabric_update",
        record_id=created["record_id"],
        content="v2",
        expected_revision=1,
        retention_class="working",
        current_retention_class="working",
    )
    assert result["status"] == "ok"
    (write,) = client.calls_of("scoped_record")[-1:]
    assert write["method"] == "PATCH"
    assert "retention_class" not in write["body"]  # stripped, never sent


# ---------------------------------------------------------------------------
# AC4 — TTL is a dry-run plan by default; deletion needs explicit config + receipt
# ---------------------------------------------------------------------------


def _ttl_records():
    return [
        {
            "record_id": "rec_old_ephemeral",
            "retention_class": "ephemeral",
            "updated_at": NOW - 8 * retention.SECONDS_PER_DAY,
        },
        {
            "record_id": "rec_young_working",
            "retention_class": "working",
            "updated_at": NOW - 10 * retention.SECONDS_PER_DAY,
        },
        {
            "record_id": "rec_ancient_durable",
            "retention_class": "durable",
            "updated_at": NOW - 9000 * retention.SECONDS_PER_DAY,
        },
    ]


def test_ttl_dry_run_by_default_produces_receipts_and_zero_deletion():
    plan = retention.plan_ttl(_ttl_records(), NOW, default_policy(), "proj-acme")
    assert plan.dry_run is True
    assert plan.deletions == 0  # a dry run deletes NOTHING
    (action,) = plan.actions
    assert action.record_id == "rec_old_ephemeral"
    assert action.action == "tombstone"  # soft delete is the default
    receipt = action.receipt
    assert receipt["dry_run"] is True
    assert receipt["record_id"] == "rec_old_ephemeral"
    assert receipt["retention_class"] == "ephemeral"
    assert receipt["policy"] == "ttl:ephemeral"
    assert receipt["reason"] == "TTL_EXPIRED"
    assert plan.refused == ()


def test_ttl_enforced_deletion_produces_a_receipt_naming_record_class_policy():
    plan = retention.plan_ttl(
        _ttl_records(), NOW, default_policy(), "proj-acme", enforce=True
    )
    assert plan.dry_run is False
    assert plan.deletions == 1  # the receipt set the store executes
    (action,) = plan.actions
    receipt = action.receipt
    assert receipt["dry_run"] is False
    assert receipt["record_id"] == "rec_old_ephemeral"
    assert receipt["retention_class"] == "ephemeral"
    assert receipt["policy"] == "ttl:ephemeral"
    assert receipt["namespace"] == "proj-acme"


def test_ttl_unexpired_and_durable_records_are_never_planned():
    plan = retention.plan_ttl(_ttl_records(), NOW, default_policy(), "proj-acme")
    planned = {action.record_id for action in plan.actions}
    assert "rec_young_working" not in planned  # inside its 90-day TTL
    assert "rec_ancient_durable" not in planned  # durable: no TTL expiry


def test_ttl_records_with_unknown_class_or_missing_age_are_refused():
    records = [
        {
            "record_id": "rec_mystery",
            "retention_class": "forever",
            "updated_at": NOW - 999 * retention.SECONDS_PER_DAY,
        },
        {"record_id": "rec_ageless", "retention_class": "ephemeral"},
    ]
    plan = retention.plan_ttl(records, NOW, default_policy(), "proj-acme")
    assert plan.actions == ()  # nothing planned from unverifiable rows
    reasons = {refusal.reason for refusal in plan.refused}
    assert reasons == {"RETENTION_CLASS_UNKNOWN", "TTL_RECORD_INVALID"}


# ---------------------------------------------------------------------------
# AC5 — tombstone default; hard delete requires owner policy approval
# ---------------------------------------------------------------------------


def test_hard_delete_refused_without_owner_policy():
    refusal = retention.guard_hard_delete(None)
    assert refusal is not None
    assert refusal.reason == "HARD_DELETE_REFUSED"
    assert refusal.fields["requires"] == "OWNER_POLICY_REQUIRED"
    # An approval without a named source is not an approval.
    assert (
        retention.guard_hard_delete(OwnerApproval(approved=True, source="")) is not None
    )


def test_ttl_hard_delete_without_approval_refuses_and_falls_back_to_tombstone():
    plan = retention.plan_ttl(
        _ttl_records(),
        NOW,
        default_policy(),
        "proj-acme",
        enforce=True,
        hard_delete=True,
    )
    (action,) = plan.actions
    assert action.action == "tombstone"  # the safe default, never hard
    (refusal,) = plan.refused
    assert refusal.reason == "HARD_DELETE_REFUSED"
    assert refusal.fields["record_id"] == "rec_old_ephemeral"


def test_ttl_hard_delete_with_owner_approval_is_planned():
    approval = OwnerApproval(approved=True, source="owner:test", policy="ttl-policy-1")
    plan = retention.plan_ttl(
        _ttl_records(),
        NOW,
        default_policy(),
        "proj-acme",
        enforce=True,
        hard_delete=True,
        owner_approval=approval,
    )
    (action,) = plan.actions
    assert action.action == "hard_delete"
    assert plan.refused == ()


def test_forget_with_hard_delete_is_refused_pre_wire_without_owner_policy(
    make_provider,
):
    provider, client = _scoped(make_provider)
    created = call(provider, "fabric_remember", key="k", content="v1")
    before = len(client.calls)
    result = _forget(provider, created["record_id"], hard_delete=True)
    assert result["status"] == "refused"
    assert result["code"] == "HARD_DELETE_REFUSED"
    assert result["persisted"] is False
    assert len(client.calls) == before  # zero wire I/O


def test_forget_with_owner_approval_sends_the_named_source(make_provider):
    policy = RetentionPolicy(
        owner_approval=OwnerApproval(approved=True, source="owner:test")
    )
    provider, client = _scoped(make_provider, policy=policy)
    created = call(provider, "fabric_remember", key="k", content="v1")
    result = _forget(provider, created["record_id"], hard_delete=True)
    assert result["status"] == "ok"
    (write,) = client.calls_of("scoped_record")[-1:]
    assert write["method"] == "DELETE"
    assert write["body"]["hard_delete"] is True
    assert write["body"]["hard_delete_approval"] == "owner:test"


def test_forget_default_remains_a_tombstone(make_provider):
    provider, client = _scoped(make_provider)
    created = call(provider, "fabric_remember", key="k", content="v1")
    result = _forget(provider, created["record_id"])
    assert result["status"] == "ok"
    assert result["tombstone"] is True
    assert result["hard_deleted"] is False
    (write,) = client.calls_of("scoped_record")[-1:]
    assert "hard_delete" not in write["body"]


# ---------------------------------------------------------------------------
# AC6 — namespace soft/hard caps: warning + compaction proposal, never deletion
# ---------------------------------------------------------------------------


def test_namespace_under_soft_cap_is_ok():
    verdict = retention.evaluate_namespace_usage(
        "proj-acme", 1024, default_policy(), "proj-acme"
    )
    assert verdict.status == "ok"
    assert verdict.warning is None
    assert verdict.proposal is None
    assert verdict.writes_allowed is True


def test_namespace_at_soft_cap_warns_and_proposes_compaction():
    policy = default_policy()
    soft = policy.namespace_soft_bytes
    verdict = retention.evaluate_namespace_usage("proj-acme", soft, policy, "proj-acme")
    assert verdict.status == "warning"
    assert verdict.warning is not None
    assert verdict.warning.reason == "NAMESPACE_SOFT_CAP"
    assert verdict.proposal is not None
    assert verdict.proposal.reason == "NAMESPACE_SOFT_CAP"
    assert verdict.proposal.policy == "namespace-compaction:oldest-non-pinned-first"
    assert verdict.writes_allowed is True  # soft cap warns, never blocks
    # A proposal, never silent deletion: no delete/executed fields.
    view = verdict.to_dict()
    assert "delete" not in view["proposal"]
    assert "executed" not in view["proposal"]


def test_namespace_at_hard_cap_refuses_writes_and_still_only_proposes():
    policy = default_policy()
    hard = policy.namespace_hard_bytes
    verdict = retention.evaluate_namespace_usage("proj-acme", hard, policy, "proj-acme")
    assert verdict.status == "refused"
    assert verdict.warning is not None
    assert verdict.warning.reason == "NAMESPACE_HARD_CAP"
    assert verdict.proposal is not None
    assert verdict.proposal.policy == "namespace-compaction:oldest-non-pinned-first"
    assert verdict.writes_allowed is False
    assert "delete" not in verdict.to_dict()["proposal"]


def test_namespace_one_byte_under_soft_cap_is_still_ok():
    policy = default_policy()
    verdict = retention.evaluate_namespace_usage(
        "proj-acme", policy.namespace_soft_bytes - 1, policy, "proj-acme"
    )
    assert verdict.status == "ok"


# ---------------------------------------------------------------------------
# AC7 — the read-only budget tool
# ---------------------------------------------------------------------------


def test_fabric_budget_reports_remaining_per_record_kind_and_project(make_provider):
    policy = default_policy(
        {"proj-acme": ProjectOverride(per_kind_bytes={"concept": 1000})}
    )
    provider, _client = _scoped(make_provider, policy=policy)
    result = call(
        provider,
        "fabric_budget",
        usage={
            "record_bytes": 100,
            "project_bytes": 5000,
            "kind_bytes": {"concept": 40},
        },
    )
    assert result["status"] == "ok" and result["ok"] is True
    budget = result["budget"]
    assert budget["project"] == "proj-acme"
    assert budget["usage_source"] == "caller-supplied"
    per_record = budget["per_record"]
    assert per_record["cap_bytes"] == rc.RECORD_MAX_CANONICAL_BYTES
    assert per_record["used_bytes"] == 100
    assert per_record["remaining_bytes"] == rc.RECORD_MAX_CANONICAL_BYTES - 100
    concept = budget["per_kind"]["concept"]
    assert concept["cap_bytes"] == 1000
    assert concept["remaining_bytes"] == 960
    # Kinds without a declared cap report an uncapped budget, never a zero.
    assert budget["per_kind"]["event"]["cap_bytes"] is None
    assert budget["per_kind"]["event"]["remaining_bytes"] is None
    per_project = budget["per_project"]
    assert per_project["used_bytes"] == 5000
    assert per_project["remaining_soft_bytes"] == policy.namespace_soft_bytes - 5000
    assert budget["max_revisions_per_key"] == 5
    assert set(budget["classes"]) == {"ephemeral", "working", "durable"}


def test_fabric_budget_without_usage_reports_caps_as_unmeasured(make_provider):
    """MFP-055: unmeasured is not zero — used/remaining are null, not 0/cap."""
    provider, _client = _scoped(make_provider)
    result = call(provider, "fabric_budget")
    assert result["status"] == "ok"
    budget = result["budget"]
    assert budget["usage_source"] == "none"
    assert budget["measured"] is False
    # The missing server surface is named instead of a bare "none".
    detail = budget["usage_source_detail"]
    assert "no usage counter" in detail
    assert "used_bytes" in detail and "unmeasured, not zero" in detail
    # Caps are still reported in full; the usage side is absent, not zero.
    assert budget["per_record"]["cap_bytes"] == rc.RECORD_MAX_CANONICAL_BYTES
    assert budget["per_record"]["used_bytes"] is None
    assert budget["per_record"]["remaining_bytes"] is None
    assert budget["per_project"]["used_bytes"] is None
    assert budget["per_project"]["remaining_soft_bytes"] is None
    assert budget["per_project"]["remaining_hard_bytes"] is None
    assert budget["per_project"]["soft_bytes"] == DEFAULT_SOFT
    assert budget["per_project"]["hard_bytes"] == DEFAULT_HARD


def test_fabric_budget_echoes_partial_usage_without_inventing_zeros(make_provider):
    """A caller who measured only one axis gets that axis, not a filled-in 0."""
    provider, _client = _scoped(make_provider)
    result = call(provider, "fabric_budget", usage={"project_bytes": 5000})
    budget = result["budget"]
    assert budget["measured"] is True
    assert budget["usage_source"] == "caller-supplied"
    assert "cannot verify" in budget["usage_source_detail"]
    assert budget["per_project"]["used_bytes"] == 5000
    assert budget["per_project"]["remaining_soft_bytes"] == DEFAULT_SOFT - 5000
    # No record_bytes supplied -> that axis is unmeasured, never zero.
    assert budget["per_record"]["used_bytes"] is None
    assert budget["per_record"]["remaining_bytes"] is None


def test_fabric_budget_measured_zero_stays_zero(make_provider):
    """0 supplied by the caller IS a measurement and must survive as 0."""
    provider, _client = _scoped(make_provider)
    result = call(provider, "fabric_budget", usage={"record_bytes": 0})
    per_record = result["budget"]["per_record"]
    assert per_record["used_bytes"] == 0
    assert per_record["remaining_bytes"] == rc.RECORD_MAX_CANONICAL_BYTES


def test_fabric_budget_all_null_usage_is_not_called_measured(make_provider):
    """A usage object with no actual counts is still unmeasured, not a source."""
    provider, _client = _scoped(make_provider)
    result = call(provider, "fabric_budget", usage={"record_bytes": None})
    budget = result["budget"]
    assert budget["measured"] is False
    assert budget["usage_source"] == "none"
    assert budget["per_record"]["used_bytes"] is None


def test_fabric_budget_is_read_only_no_wire_calls(make_provider):
    provider, client = _scoped(make_provider)
    before = len(client.calls)
    result = call(provider, "fabric_budget", usage={"project_bytes": 1})
    assert result["status"] == "ok"
    assert len(client.calls) == before  # no wire I/O of any kind


def test_fabric_budget_refused_for_an_unscoped_session(make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("unscoped-budget")  # no tags: fail-closed
    result = call(provider, "fabric_budget")
    assert result["status"] == "refused"
    assert result["ok"] is False
    assert client.calls == []


def test_fabric_budget_refuses_undeclared_project_and_bad_usage(make_provider):
    provider, client = _scoped(make_provider)
    undeclared = call(provider, "fabric_budget", project="proj-gamma")
    assert undeclared["status"] == "refused"
    assert undeclared["reason"] == "UNDECLARED_NAMESPACE"
    bad_kind = call(provider, "fabric_budget", usage={"kind_bytes": {"opinion": 1}})
    assert bad_kind["status"] == "refused"
    assert bad_kind["code"] == "KIND_NOT_IN_ENUM"
    bad_shape = call(provider, "fabric_budget", usage={"mystery": 1})
    assert bad_shape["status"] == "refused"
    assert bad_shape["code"] == "BUDGET_USAGE_INVALID"
    assert client.calls_of("scoped_record") == []  # still zero record I/O


# ---------------------------------------------------------------------------
# AC8 — docs state the storage cost of each class and the two-system law
# ---------------------------------------------------------------------------


def test_docs_state_storage_cost_per_class_and_duckbrain_ownership():
    from pathlib import Path

    doc = (Path(__file__).resolve().parent.parent / "docs" / "retention.md").read_text(
        encoding="utf-8"
    )
    assert "DuckBrain" in doc  # storage of record is DuckBrain
    for name in ("ephemeral", "working", "durable"):
        assert name in doc
    assert "storage cost" in doc.lower()
    # Every class's documented cost string comes from the same policy object.
    for class_policy in default_policy().classes.values():
        assert class_policy.storage_cost.split(";")[0].strip() in doc
