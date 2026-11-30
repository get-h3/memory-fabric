"""Typed-decisions (Jev) seam — MFP-013 unit + provider-level tests.

Covers the seam contract the battery item (f) exercises:

* config gate: absent/empty/``off`` keeps pure-local grading (no engine call,
  no receipt, no wire verb);
* the deterministic local decision shape (receipt-ready ``engine_calls`` item
  per protocol doc sec 1.1: engine/verb/cost_tokens/cost_usd/verdict_ref plus
  lane/model where applicable — zero cost, verdict_ref derived from the REAL
  payload, never invented);
* the failure arm: an injected engine that raises (unavailable, rate-limited,
  timeout surfaced as an exception) or returns a malformed decision is caught
  at the boundary, receipted as FAILURE evidence (empty ``verdict_ref`` +
  ``error``), the grade stays fail-closed unscoped, and nothing raises out of
  ``initialize()``/``prefetch()``.
"""

from __future__ import annotations

import pytest

from memory_fabric import MemoryFabricProvider, monitoring
from memory_fabric.typed_decisions import (
    DECISION_IDENTITY_AMBIGUITY,
    ENGINE_JEV,
    FALLBACK_DETERMINISTIC,
    LANE_LOCAL,
    VERB_GRADE_AMBIGUITY,
    VERDICT_REF_VERSION,
    Decision,
    DecisionRequest,
    LocalJevEngine,
    engine_enabled,
    safe_decide,
)

from tests.conftest import RecordingWireClient, SCOPED_TAGS, write_profile


AMBIGUOUS_TAGS = {
    **SCOPED_TAGS,
    "thread_id": ["thread-a", "thread-b"],  # tags supplied, grading ambiguous
}

# A profile with NO engines block: the seam must stay off (pure-local grading).
_YAML_WITHOUT_ENGINES = """
profile: coding
layers:
  - id: L2-project
    source: duckbrain
    uri: "duckbrain://ns/{project}/kinds/*"
    ceiling: 1200
    rules: [recent-5]
rules:
  recent-5: {on: project_load, take: "last_n_completed:5"}
"""

# Same shape with the seam explicitly configured OFF.
DEFAULT_WITH_ENGINES_OFF = (
    "profile: coding\n"
    "layers:\n"
    "  - id: L2-project\n"
    "    source: duckbrain\n"
    '    uri: "duckbrain://ns/{project}/kinds/*"\n'
    "    ceiling: 1200\n"
    "    rules: [recent-5]\n"
    "rules:\n"
    '  recent-5: {on: project_load, take: "last_n_completed:5"}\n'
    "engines:\n"
    "  typed_decisions: off\n"
)


def _request(session_id: str = "sess-x", reason: str = "ambiguous") -> DecisionRequest:
    return DecisionRequest(
        session_id=session_id,
        decision=DECISION_IDENTITY_AMBIGUITY,
        reason=reason,
        values={},
    )


# -- config gate -------------------------------------------------------------


@pytest.mark.parametrize(
    ("engines", "expected"),
    [
        (None, False),
        ({}, False),
        ({"fast_pass": "deterministic"}, False),  # key absent
        ({"typed_decisions": ""}, False),
        ({"typed_decisions": "off"}, False),
        ({"typed_decisions": "none"}, False),
        ({"typed_decisions": "false"}, False),
        ({"typed_decisions": "deterministic"}, False),
        ({"typed_decisions": False}, False),
        ({"typed_decisions": True}, False),  # non-string names no engine
        ({"typed_decisions": "jev"}, True),
        ({"typed_decisions": "JEV"}, True),  # case-insensitive
        ({"typed_decisions": {"engine": "jev"}}, True),
        ({"typed_decisions": {"engine": "off"}}, False),
    ],
)
def test_engine_enabled_truth_table(engines, expected):
    assert engine_enabled(engines) is expected


# -- deterministic local decision --------------------------------------------


def test_local_decision_shape_is_receipt_ready_and_zero_cost():
    call = LocalJevEngine().decide(_request()).to_engine_call()

    assert call["engine"] == ENGINE_JEV
    assert call["verb"] == VERB_GRADE_AMBIGUITY
    assert call["cost_tokens"] == 0 and isinstance(call["cost_tokens"], int)
    assert call["cost_usd"] == 0.0 and isinstance(call["cost_usd"], float)
    assert isinstance(call["verdict_ref"], str) and call["verdict_ref"]
    assert call["verdict_ref"].startswith(f"{VERDICT_REF_VERSION}:")
    assert call["lane"] == LANE_LOCAL  # honest: local, no remote lane
    assert "model" not in call  # no model produced a local decision


def test_local_verdict_ref_is_stable_and_payload_derived():
    engine = LocalJevEngine()
    same = engine.decide(_request()).to_engine_call()["verdict_ref"]
    again = engine.decide(_request()).to_engine_call()["verdict_ref"]
    assert same == again, "the same graded facts must mint the same verdict_ref"

    other = engine.decide(_request(reason="ambiguous tag 'chat_id'")).to_engine_call()
    assert other["verdict_ref"] != same, "a different payload must differ"
    assert other["verdict_ref"].startswith(f"{VERDICT_REF_VERSION}:")


# -- failure boundary (safe_decide) ------------------------------------------


class FailingEngine:
    """A remote-capable engine whose lane is down (timeout/429 shape)."""

    engine = ENGINE_JEV
    lane = "glm-5.3-flash@zai"
    model = "jev-remote"

    def decide(self, request: DecisionRequest) -> Decision:
        raise RuntimeError("lane unavailable: 429 rate limited")


class EmptyVerdictEngine:
    """A misbehaving engine: returns a decision with no verdict reference."""

    engine = ENGINE_JEV

    def decide(self, request: DecisionRequest) -> Decision:
        return Decision(
            engine=ENGINE_JEV,
            verb=VERB_GRADE_AMBIGUITY,
            outcome="unscoped",
            verdict_ref="",  # malformed: the seam must refuse to receipt it
        )


@pytest.mark.parametrize("engine", [FailingEngine(), EmptyVerdictEngine()])
def test_safe_decide_failure_is_recorded_never_raised(engine):
    calls = safe_decide(engine, _request(), verb=VERB_GRADE_AMBIGUITY)

    assert len(calls) == 1
    call = calls[0]
    assert call["engine"] == ENGINE_JEV
    assert call["verb"] == VERB_GRADE_AMBIGUITY
    assert call["verdict_ref"] == "", "a failure has NO verdict; never invented"
    assert call["error"], "the failure must name what actually failed"
    assert call["fallback"] == FALLBACK_DETERMINISTIC
    assert call["cost_tokens"] == 0 and call["cost_usd"] == 0.0


def test_safe_decide_failure_carries_lane_and_model_when_applicable():
    (call,) = safe_decide(FailingEngine(), _request(), verb=VERB_GRADE_AMBIGUITY)

    assert call["lane"] == "glm-5.3-flash@zai"
    assert call["model"] == "jev-remote"
    assert "RuntimeError" in call["error"]
    assert "429" in call["error"]


def test_safe_decide_local_success_keeps_verdict_and_drops_model():
    (call,) = safe_decide(LocalJevEngine(), _request(), verb=VERB_GRADE_AMBIGUITY)

    assert call["verdict_ref"]  # success keeps its real, derived ref
    assert "error" not in call and "fallback" not in call


# -- provider-level wiring ---------------------------------------------------


def _ambiguous_provider(tmp_path, yaml_text, client, **kwargs) -> MemoryFabricProvider:
    root = write_profile(tmp_path, yaml_text)
    return MemoryFabricProvider(config_root=root, client=client, **kwargs)


def test_ambiguous_session_receipts_exactly_one_jev_call(tmp_path, make_provider):
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-amb", session_tags=dict(AMBIGUOUS_TAGS))

    # fail-closed grade is untouched
    assert provider.session_grade.scoped is False
    assert "ambiguous" in provider.session_grade.reason
    assert provider.mount_entries == ()

    receipts = client.calls_of("append_receipt")
    assert len(receipts) == 1, "one ambiguity receipt, nothing else on the wire"
    assert [verb for verb, _ in client.calls] == ["append_receipt"]
    body = receipts[0]["receipt"]
    assert body["session_id"] == "sess-amb"  # caller id, never minted
    assert body["turn"] == 0
    assert body["trigger"] == "T0"
    assert body["mounted"] == [] and body["evicted"] == []

    (jev_call,) = body["engine_calls"]
    assert jev_call["engine"] == ENGINE_JEV
    assert jev_call["verb"] == VERB_GRADE_AMBIGUITY
    assert isinstance(jev_call["verdict_ref"], str) and jev_call["verdict_ref"]
    assert jev_call["cost_tokens"] == 0 and jev_call["cost_usd"] == 0.0
    assert jev_call["lane"] == LANE_LOCAL
    assert "model" not in jev_call and "error" not in jev_call

    # prefetch stays wire-free and deterministic-only; no engine call inline
    calls_before = len(client.calls)
    assert provider.prefetch("q") == ""
    assert provider.prefetch("q-2", session_id="sess-amb") == ""
    assert len(client.calls) == calls_before


def test_engine_disabled_or_absent_keeps_pure_local_grading(tmp_path):
    client = RecordingWireClient()
    provider = _ambiguous_provider(tmp_path, _YAML_WITHOUT_ENGINES, client)
    provider.initialize("sess-off", session_tags=dict(AMBIGUOUS_TAGS))

    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert grade is not None and "ambiguous" in grade.reason
    assert client.calls == [], "no engine config: no engine call, no receipt"
    assert provider.prefetch("q") == ""


def test_engine_off_string_also_keeps_pure_local_grading(tmp_path):
    yaml_text = DEFAULT_WITH_ENGINES_OFF
    client = RecordingWireClient()
    provider = _ambiguous_provider(tmp_path, yaml_text, client)
    provider.initialize("sess-off2", session_tags=dict(AMBIGUOUS_TAGS))

    grade = provider.session_grade
    assert grade is not None and grade.scoped is False
    assert client.calls == []


def test_failing_engine_receipts_failure_and_degrades_deterministically(
    tmp_path, make_provider
):
    client = RecordingWireClient()
    provider = make_provider(client=client, typed_engine=FailingEngine())

    provider.initialize("sess-fail", session_tags=dict(AMBIGUOUS_TAGS))  # no raise

    assert provider.session_grade.scoped is False, "grade stays fail-closed"
    assert provider.prefetch("q") == ""

    receipts = client.calls_of("append_receipt")
    assert len(receipts) == 1
    (failure,) = receipts[0]["receipt"]["engine_calls"]
    assert failure["engine"] == ENGINE_JEV
    assert failure["verdict_ref"] == "", "no invented verdict for a dead lane"
    assert failure["error"] and "429" in failure["error"]
    assert failure["fallback"] == FALLBACK_DETERMINISTIC
    assert failure["lane"] == "glm-5.3-flash@zai" and failure["model"] == "jev-remote"
    assert receipts[0]["idempotency_key"].endswith(":ambiguity")


def test_no_tags_session_never_receipts_even_with_engine_on(tmp_path, make_provider):
    """Battery item (b) compatibility: a NO-TAGS session performs zero I/O."""
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-none", session_tags=None)

    assert provider.session_grade.scoped is False
    assert provider.session_grade.ambiguous is False
    assert client.calls == [], "an unscoped no-tags session performs no provider I/O"


def test_malformed_tags_session_never_receipts(tmp_path, make_provider):
    """Only a REAL ambiguity receipts; a not-a-mapping grade stays silent."""
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-garbage", session_tags="garbage")

    assert provider.session_grade.scoped is False
    assert provider.session_grade.ambiguous is False
    assert client.calls == []


# -- consumer guard: the new receipt body must not corrupt the watchdog -------


def test_ambiguity_receipt_is_watchdog_neutral(tmp_path, make_provider):
    """The seam's receipt is protocol-shaped for its existing consumer.

    ``monitoring.analyze`` reads every receipt body: a NON-protocol trigger
    name would land in ``unknown_trigger_counts`` (reported as protocol drift)
    and a ``scoped: false`` / ``quarantined`` marker would be counted as an
    unscoped WRITE attempt — an ambiguity DECISION is neither. This pins the
    body shape the seam emits so a later edit cannot silently corrupt the
    watchdog tally.
    """
    client = RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("sess-watch", session_tags=dict(AMBIGUOUS_TAGS))
    (posted,) = client.calls_of("append_receipt")
    body = posted["receipt"]

    verdict = monitoring.analyze(changes=[], receipts=[body])

    assert verdict.window["triggers"] == {"T0": 1}, "a known trigger, not drift"
    assert verdict.signals["unknown_trigger_counts"] == {}
    assert verdict.signals["malformed_receipts"] == 0
    assert verdict.signals["unscoped_write_count"] == 0, "a decision is not a write"
    assert verdict.denominators["write_attempts"] == 0
    assert verdict.window["receipts_count"] == 1
    assert verdict.signals["receipt_gap_count"] == 0
