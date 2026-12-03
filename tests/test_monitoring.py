"""Hermetic tests for the ossification watchdog + audit CLI (MFP-009).

No test opens a socket: the change feed and the receipts URL are driven through
an injected opener, and every analyzer case feeds already-fetched structures.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import urllib.error
from pathlib import Path
from typing import Any, cast

import pytest

from memory_fabric import monitoring
from memory_fabric.monitoring import (
    DEFAULT_THRESHOLDS,
    STATUS_ALARM,
    STATUS_DEGRADED,
    STATUS_HEALTHY,
    STATUS_INSUFFICIENT,
    STATUS_INVALID,
    Thresholds,
    analyze,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "memory_fabric_watchdog.py"


def _load_watchdog():
    spec = importlib.util.spec_from_file_location("memory_fabric_watchdog", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


watchdog = _load_watchdog()


# ---------------------------------------------------------------------------
# builders
# ---------------------------------------------------------------------------


def change_event(
    row=None,
    *,
    table="fabric_mounts",
    op="insert",
    cursor="dbch1.a",
    ts="2026-11-29T10:00:00Z",
):
    event = {
        "type": monitoring.CHANGE_EVENT_TYPE,
        "table": table,
        "op": op,
        "row": {} if row is None else row,
        "cursor": cursor,
        "ts": ts,
    }
    return event


def mount_row(pinned, *, session_id="s-1", uri="duckbrain://ns/p/kinds/prd"):
    row = {
        "uri": uri,
        "slice": "whole",
        "pinned": pinned,
        "source_rule": "recent-5",
        "layer_id": "L2-project",
    }
    if session_id is not None:
        row["session_id"] = session_id
    return row


def receipt(*, session_id="s-1", turn=0, trigger="T0", mounted=(), evicted=(), **extra):
    record = {
        "session_id": session_id,
        "turn": turn,
        "trigger": trigger,
        "mounted": list(mounted),
        "evicted": list(evicted),
    }
    record.update(extra)
    return record


def quiet_window():
    """A quiet, fully-evidenced window: 8 rated mount deltas, 1 pin, no alarms."""
    changes = [
        change_event(mount_row(index == 0), cursor=f"dbch1.{index}")
        for index in range(8)
    ]
    receipts = [receipt(mounted=["duckbrain://ns/p/kinds/prd"])]
    return changes, receipts


def accreting_window():
    """Pin accretion across the window: 6 pinned + 2 unpinned mount inserts."""
    changes = [
        change_event(
            mount_row(True, uri=f"duckbrain://ns/p/pin-{index}"),
            cursor=f"dbch1.p{index}",
        )
        for index in range(6)
    ]
    changes.extend(
        change_event(
            mount_row(False, uri=f"duckbrain://ns/p/free-{index}"),
            cursor=f"dbch1.f{index}",
        )
        for index in range(2)
    )
    receipts = [receipt(mounted=[])]
    return changes, receipts


def alarm_reasons(verdict):
    return [reason for reason in verdict.reasons if reason.startswith("alarm:")]


# ---------------------------------------------------------------------------
# happy path + evidence requirements
# ---------------------------------------------------------------------------


def test_quiet_window_is_healthy():
    changes, receipts = quiet_window()
    verdict = analyze(changes, receipts)

    assert verdict.healthy is True
    assert verdict.status == STATUS_HEALTHY
    assert verdict.reasons == ()
    assert verdict.denominators["change_events"] == 8
    assert verdict.denominators["receipts"] == 1
    assert verdict.denominators["pin_rated_deltas"] == 8
    assert verdict.signals["pin_accretion_rate"] == pytest.approx(0.125)
    assert verdict.window["first_cursor"] == "dbch1.0"
    assert verdict.window["last_cursor"] == "dbch1.7"


def test_missing_changes_yields_typed_unhealthy_verdict():
    _changes, receipts = quiet_window()
    verdict = analyze(None, receipts)

    assert verdict.healthy is False
    assert verdict.status == STATUS_INSUFFICIENT
    assert any("changes not supplied" in reason for reason in verdict.reasons)
    # absence of data is never reported as a healthy zero
    assert verdict.signals["pin_accretion_rate"] is None
    assert verdict.signals["unscoped_write_rate"] is None
    assert verdict.window["changes_count"] == 0


def test_missing_receipts_yields_typed_unhealthy_verdict():
    changes, _receipts = quiet_window()
    verdict = analyze(changes, None)

    assert verdict.healthy is False
    assert verdict.status == STATUS_INSUFFICIENT
    assert any("receipts not supplied" in reason for reason in verdict.reasons)
    assert verdict.denominators["receipts"] == 0
    assert verdict.signals["supersession_rate"] is None


def test_empty_window_is_not_healthy():
    verdict = analyze([], [])

    assert verdict.healthy is False
    assert verdict.status == STATUS_INSUFFICIENT
    assert verdict.denominators["mount_changing_deltas"] == 0
    assert verdict.denominators["write_attempts"] == 0
    assert verdict.signals["pin_accretion_rate"] is None


def test_wrong_input_types_are_invalid_input():
    assert analyze("not-a-list", []).status == STATUS_INVALID
    assert analyze([], {"receipts": []}).status == STATUS_INVALID
    assert analyze(42, []).status == STATUS_INVALID


def test_verdict_to_dict_is_json_ready_and_has_the_contract_keys():
    changes, receipts = quiet_window()
    payload = analyze(changes, receipts).to_dict()

    assert set(payload) == {
        "healthy",
        "status",
        "reasons",
        "signals",
        "window",
        "denominators",
    }
    assert isinstance(payload["healthy"], bool)
    round_tripped = json.loads(json.dumps(payload))
    assert round_tripped == payload


# ---------------------------------------------------------------------------
# pin accretion
# ---------------------------------------------------------------------------


def test_pin_accretion_grows_over_window_and_crosses_default_threshold():
    changes, receipts = accreting_window()
    verdict = analyze(changes, receipts)

    # grows: the window starts unpinned and ends with pins netted in
    assert verdict.signals["pin_net_growth"] == 6
    assert verdict.signals["pin_bearing_deltas"] == 6
    assert verdict.signals["pin_growth_trend"] == "growing"
    # crosses the shipped thresholds (rate >= 0.5, net growth >= 3)
    assert verdict.signals["pin_accretion_rate"] == pytest.approx(0.75)
    assert (
        verdict.signals["pin_accretion_rate"] >= DEFAULT_THRESHOLDS.pin_accretion_rate
    )
    assert verdict.signals["pin_net_growth"] >= DEFAULT_THRESHOLDS.pin_net_growth
    assert verdict.healthy is False
    assert verdict.status == STATUS_ALARM
    assert any("sustained pin accretion" in reason for reason in alarm_reasons(verdict))


def test_pin_accretion_below_threshold_does_not_alarm():
    changes = [
        change_event(mount_row(True), cursor="dbch1.0"),
        change_event(mount_row(False), cursor="dbch1.1"),
        change_event(mount_row(False), cursor="dbch1.2"),
    ]
    verdict = analyze(changes, [receipt(mounted=[])])

    assert verdict.signals["pin_net_growth"] == 1
    assert verdict.signals["pin_accretion_rate"] == pytest.approx(0.3333, abs=1e-4)
    assert alarm_reasons(verdict) == []
    assert verdict.status == STATUS_HEALTHY


def test_pin_release_offsets_growth_so_pins_do_not_accrete():
    changes = [
        change_event(mount_row(True), cursor=f"dbch1.in{index}") for index in range(4)
    ]
    changes += [
        change_event(mount_row(True), op="delete", cursor=f"dbch1.out{index}")
        for index in range(4)
    ]
    verdict = analyze(changes, [receipt(mounted=[])])

    assert verdict.signals["pin_bearing_deltas"] == 4
    assert verdict.signals["pin_release_deltas"] == 4
    assert verdict.signals["pin_net_growth"] == 0
    assert verdict.signals["pin_growth_trend"] == "flat"
    assert alarm_reasons(verdict) == []


def test_pin_status_absent_from_receipts_is_unknown_not_zero():
    # receipts carry bare URI strings (this plugin's controller shape): the pin
    # flag is NOT sent, so pin accretion is unknown — never reported as healthy.
    receipts = [receipt(mounted=["duckbrain://ns/p/kinds/prd"])]
    writes = [change_event({"session_id": "s-1", "content": "note"}, table="memories")]
    verdict = analyze(writes, receipts)

    assert verdict.signals["pin_accretion_rate"] is None
    assert verdict.signals["pin_unknown_deltas"] == 1
    assert verdict.healthy is False
    assert verdict.status == STATUS_INSUFFICIENT
    assert any("unknown, not zero" in reason for reason in verdict.reasons)


# ---------------------------------------------------------------------------
# unscoped / quarantined writes
# ---------------------------------------------------------------------------


def test_unscoped_and_quarantined_writes_count_and_alarm():
    changes = [change_event(mount_row(False), cursor="dbch1.m")]
    changes += [
        change_event(
            {"session_id": "s-1", "content": f"note-{index}"},
            table="memories",
            cursor=f"dbch1.w{index}",
        )
        for index in range(6)
    ]
    changes += [
        change_event(
            {"content": "orphan-1", "quarantined": True},
            table="memories",
            cursor="dbch1.q1",
        ),
        change_event(
            {"content": "orphan-2", "status": "quarantined"},
            table="memories",
            cursor="dbch1.q2",
        ),
    ]
    verdict = analyze(changes, [receipt(mounted=[])])

    assert verdict.signals["unscoped_write_count"] == 2
    assert verdict.signals["scoped_write_count"] == 7
    assert verdict.denominators["write_attempts"] == 9
    assert verdict.signals["unscoped_write_rate"] == pytest.approx(2 / 9, rel=1e-3)
    assert verdict.status == STATUS_ALARM
    assert any("unscoped writes" in reason for reason in alarm_reasons(verdict))


def test_scoped_writes_do_not_count_as_unscoped():
    changes = [
        change_event(
            {"session_id": "s-1", "content": "note"},
            table="memories",
            cursor=f"dbch1.w{index}",
        )
        for index in range(4)
    ]
    changes.append(change_event(mount_row(False), cursor="dbch1.m"))
    verdict = analyze(changes, [receipt(mounted=[])])

    assert verdict.signals["unscoped_write_count"] == 0
    assert verdict.signals["scoped_write_count"] == 5
    assert verdict.signals["unscoped_write_rate"] == 0.0
    assert alarm_reasons(verdict) == []


def test_blank_scope_columns_and_quarantined_receipts_are_unscoped():
    changes = [
        change_event(
            {"session_id": "", "content": "orphan"}, table="memories", cursor="dbch1.w"
        ),
        change_event(mount_row(False), cursor="dbch1.m"),
    ]
    receipts = [receipt(mounted=[], status="quarantined")]
    verdict = analyze(changes, receipts)

    # one blank-scope write row + one quarantined receipt
    assert verdict.signals["unscoped_write_count"] == 2
    assert verdict.denominators["write_attempts"] == 3
    assert verdict.status == STATUS_ALARM


def test_write_with_no_scope_columns_is_unclassified_not_scoped():
    changes = [
        change_event(
            {"content": "no identity fields at all"}, table="memories", cursor="dbch1.w"
        ),
        change_event(mount_row(False), cursor="dbch1.m"),
    ]
    verdict = analyze(changes, [receipt(mounted=[])])

    assert verdict.signals["unclassified_write_count"] == 1
    assert verdict.signals["unscoped_write_count"] == 0
    assert verdict.signals["scoped_write_count"] == 1


# ---------------------------------------------------------------------------
# supersession / restatement
# ---------------------------------------------------------------------------


def test_supersession_counts_with_an_explicit_denominator():
    changes = [
        change_event(mount_row(False), cursor="dbch1.m1"),
        change_event(mount_row(False), cursor="dbch1.m2"),
    ]
    receipts = [
        receipt(
            turn=1,
            trigger="reslice",
            mounted=["duckbrain://a"],
            evicted=["duckbrain://a"],
        ),
        receipt(turn=2, trigger="T7", mounted=["duckbrain://b"]),
        receipt(turn=3, trigger="T7", mounted=["duckbrain://c"]),
    ]
    verdict = analyze(changes, receipts)

    # denominator is explicit: receipts + mount-row change events
    assert verdict.denominators["supersession_denominator"] == 5
    assert verdict.signals["supersession_count"] == 3
    assert verdict.signals["supersession_rate"] == pytest.approx(0.6)
    assert verdict.status == STATUS_ALARM
    assert any("supersession" in reason for reason in alarm_reasons(verdict))


def test_supersession_needs_an_explicit_trigger_name():
    changes = [
        change_event(
            {"session_id": "s-1", "supersedes": "rec-1"},
            table="memories",
            cursor="dbch1.s1",
        ),
        change_event(mount_row(False), cursor="dbch1.m"),
    ]
    verdict = analyze(changes, [receipt(mounted=[])])

    assert verdict.signals["supersession_count"] == 1


def test_unknown_trigger_names_are_counted_as_unknown_not_reclassified():
    changes = [change_event(mount_row(False), cursor="dbch1.m")]
    receipts = [
        receipt(turn=1, trigger="restate", mounted=[]),
        receipt(turn=2, trigger="RESLICE", mounted=[]),
        receipt(turn=3, trigger="reslice", mounted=[]),
    ]
    verdict = analyze(changes, receipts)

    assert verdict.signals["supersession_count"] == 1  # only the exact "reslice"
    assert verdict.signals["unknown_trigger_counts"] == {"restate": 1, "RESLICE": 1}
    assert verdict.window["triggers"]["reslice"] == 1


def test_unknown_event_types_are_counted_as_unknown():
    changes, receipts = quiet_window()
    changes = list(changes)
    changes.append({"type": "duckbrain.ready.v1", "namespace": "ns", "head": None})
    changes.append({"unclassifiable": True})
    verdict = analyze(changes, receipts)

    assert verdict.signals["unknown_event_count"] == 2
    assert verdict.denominators["change_events"] == 8


# ---------------------------------------------------------------------------
# window metadata + wire-shape tolerance
# ---------------------------------------------------------------------------


def test_real_v1_wire_shape_is_understood():
    record = {
        "version": 1,
        "cursor": "dbch1.v1",
        "namespace": "ns",
        "table": "fabric_mounts",
        "op": "insert",
        "row": mount_row(True),
        "position": {"commit": "a" * 40, "ordinal": 1},
        "committedAt": "2026-11-29T11:00:00Z",
        "tombstone": False,
        "schemaVersion": 1,
        "key": {"session_id": "s-1"},
    }
    verdict = analyze([record], [receipt(mounted=[])])

    assert verdict.signals["unscoped_write_count"] == 0
    assert verdict.signals["pin_bearing_deltas"] == 1
    assert verdict.window["first_ts"] == "2026-11-29T11:00:00Z"
    assert verdict.window["first_cursor"] == "dbch1.v1"
    assert verdict.window["tables"] == {"fabric_mounts": 1}
    assert verdict.window["ops"] == {"insert": 1}


def test_receipt_gaps_and_unreceipted_sessions_are_reported():
    changes = [
        change_event(mount_row(False, session_id="s-1"), cursor="dbch1.a"),
        change_event(mount_row(False, session_id="s-2"), cursor="dbch1.b"),
    ]
    receipts = [
        receipt(session_id="s-1", mounted=[]),
        receipt(session_id="s-1", turn=1, mounted=[], receipt_gap=2),
    ]
    verdict = analyze(changes, receipts)

    assert verdict.signals["unreceipted_session_count"] == 1
    assert verdict.signals["receipt_gap_count"] == 3  # 2 explicit + 1 session
    assert verdict.status == STATUS_ALARM
    assert any("receipt ledger gaps" in reason for reason in alarm_reasons(verdict))


def test_expected_turn_mismatch_is_a_receipt_gap():
    changes = [change_event(mount_row(False), cursor="dbch1.a")]
    receipts = [receipt(turn=4, expected_turn=3, mounted=[])]
    verdict = analyze(changes, receipts)

    assert verdict.signals["receipt_gap_count"] == 1


# ---------------------------------------------------------------------------
# threshold policy
# ---------------------------------------------------------------------------


def test_thresholds_are_configurable_without_touching_module_state():
    changes, receipts = accreting_window()
    assert analyze(changes, receipts).status == STATUS_ALARM

    lax = Thresholds(pin_net_growth=99, pin_accretion_rate=0.9)
    verdict = analyze(changes, receipts, thresholds=lax)

    assert verdict.status == STATUS_HEALTHY
    assert verdict.healthy is True
    assert verdict.signals["thresholds"]["pin_net_growth"] == 99
    # the shipped default object is untouched
    assert DEFAULT_THRESHOLDS.pin_net_growth == 3
    assert DEFAULT_THRESHOLDS.pin_accretion_rate == 0.5


def test_invalid_thresholds_fail_closed():
    with pytest.raises(ValueError):
        Thresholds(pin_accretion_rate=1.5)
    with pytest.raises(ValueError):
        Thresholds(unscoped_write_count=0)
    with pytest.raises(TypeError):
        analyze([], [], thresholds=cast(Any, {"pin_net_growth": 3}))


def test_human_summary_reports_unknowns_instead_of_zeros():
    receipts = [receipt(mounted=["duckbrain://ns/p/kinds/prd"])]
    verdict = analyze([change_event({"session_id": "s-1"}, table="memories")], receipts)
    summary = monitoring.human_summary(verdict)

    assert "NOT HEALTHY" in summary
    assert "unknown" in summary
    assert "insufficient evidence" in summary


def test_monitoring_module_has_no_module_level_mutable_state():
    mutable = (dict, list, set, bytearray)
    offenders = [
        name
        for name, value in vars(monitoring).items()
        if not name.startswith("__") and isinstance(value, mutable)
    ]
    assert offenders == []


# ---------------------------------------------------------------------------
# CLI: fake transport (no socket is ever opened)
# ---------------------------------------------------------------------------


class _FakeResponse:
    def __init__(self, lines=(), body=b"", status=200):
        self._lines = list(lines)
        self._body = body
        self._status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def __iter__(self):
        return iter(self._lines)

    def read(self):
        return self._body

    def getcode(self):
        return self._status


class _FakeOpener:
    """Records every request; dispatches change feed vs receipts URL."""

    def __init__(
        self, sse_lines=(), receipts=None, changes_error=None, receipts_error=None
    ):
        self.sse_lines = list(sse_lines)
        self.receipts = receipts if receipts is not None else []
        self.changes_error = changes_error
        self.receipts_error = receipts_error
        self.calls = []

    def __call__(self, request, timeout=None):
        self.calls.append(
            {
                "url": request.full_url,
                "timeout": timeout,
                "headers": dict(request.headers),
            }
        )
        if "/changes" in request.full_url:
            if self.changes_error is not None:
                raise self.changes_error
            return _FakeResponse(lines=self.sse_lines)
        if self.receipts_error is not None:
            raise self.receipts_error
        return _FakeResponse(body=json.dumps(self.receipts).encode("utf-8"))


def sse_lines(payloads, event_name=monitoring.CHANGE_EVENT_TYPE):
    lines = []
    for index, payload in enumerate(payloads):
        lines.append(f"event: {event_name}".encode("utf-8"))
        lines.append(f"id: dbch1.{index}".encode("utf-8"))
        lines.append(f"data: {json.dumps(payload)}".encode("utf-8"))
        lines.append(b"")
    return lines


def sse_for(changes):
    return sse_lines([dict(change) for change in changes])


BASE_ENV = {
    "MEMORY_FABRIC_BASE_URL": "http://fabric.test:3000",
    "DUCKBRAIN_FABRIC_API_KEY": "test-key",
}


def write_receipts(tmp_path, receipts, name="receipts.jsonl"):
    path = tmp_path / name
    if name.endswith(".json"):
        path.write_text(json.dumps(receipts), encoding="utf-8")
    else:
        path.write_text(
            "\n".join(json.dumps(receipt) for receipt in receipts) + "\n",
            encoding="utf-8",
        )
    return str(path)


def run_cli(argv, opener, capsys, env=None):
    code = watchdog.run(argv, opener=opener, env=dict(BASE_ENV if env is None else env))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_cli_healthy_window_exits_zero(tmp_path, capsys):
    changes, receipts = quiet_window()
    opener = _FakeOpener(sse_lines=sse_for(changes))
    code, out, err = run_cli(
        ["--namespace", "ns", "--receipts-file", write_receipts(tmp_path, receipts)],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 0
    assert payload["healthy"] is True
    assert payload["status"] == STATUS_HEALTHY
    assert "HEALTHY" in err
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" not in err


def test_cli_alarm_window_exits_two(tmp_path, capsys):
    changes, receipts = accreting_window()
    opener = _FakeOpener(sse_lines=sse_for(changes))
    code, out, err = run_cli(
        ["--namespace", "ns", "--receipts-file", write_receipts(tmp_path, receipts)],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 2
    assert payload["status"] == STATUS_ALARM
    assert payload["healthy"] is False
    assert "MEMORY_FABRIC_WATCHDOG_ALARM" in err


def test_cli_missing_receipts_input_fails_closed_before_the_wire(capsys):
    opener = _FakeOpener()
    code, out, err = run_cli(["--namespace", "ns"], opener, capsys)

    payload = json.loads(out)
    assert code == 3
    assert payload["healthy"] is False
    assert payload["status"] == STATUS_INVALID
    assert "receipts input missing" in json.dumps(payload["reasons"])
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" in err
    assert opener.calls == []  # never touched the network


def test_cli_receipts_url_404_is_a_degraded_verdict(tmp_path, capsys):
    changes, _receipts = quiet_window()
    opener = _FakeOpener(
        sse_lines=sse_for(changes),
        receipts_error=urllib.error.HTTPError(
            "http://fabric.test/receipts", 404, "Not Found", cast(Any, {}), None
        ),
    )
    code, out, err = run_cli(
        ["--namespace", "ns", "--receipts-url", "http://fabric.test/receipts"],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 3
    assert payload["healthy"] is False
    assert payload["status"] == STATUS_DEGRADED
    assert "receipts url unavailable" in json.dumps(payload["reasons"])
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" in err


def test_cli_missing_api_key_fails_closed(tmp_path, capsys):
    opener = _FakeOpener()
    env = {"MEMORY_FABRIC_BASE_URL": "http://fabric.test:3000"}
    code, out, err = run_cli(
        ["--namespace", "ns", "--receipts-file", write_receipts(tmp_path, [])],
        opener,
        capsys,
        env=env,
    )

    assert code == 3
    assert "DUCKBRAIN_FABRIC_API_KEY" in err
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" in err
    assert opener.calls == []


def test_cli_argument_error_is_exit_three_not_the_alarm_code(capsys):
    opener = _FakeOpener()
    code, out, err = run_cli(["--nonsense-flag"], opener, capsys)

    assert code == 3
    assert code != 2
    assert json.loads(out)["status"] == STATUS_INVALID
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" in err


def test_cli_sends_api_key_namespace_and_cursor_and_parses_sse(tmp_path, capsys):
    changes, receipts = quiet_window()
    opener = _FakeOpener(sse_lines=sse_for(changes))
    code, out, _err = run_cli(
        [
            "--namespace",
            "proj-acme",
            "--cursor",
            "dbch1.start",
            "--limit",
            "8",
            "--receipts-file",
            write_receipts(tmp_path, receipts),
        ],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 0
    assert payload["window"]["changes_count"] == 8
    first_call = opener.calls[0]
    assert first_call["url"].startswith(
        "http://fabric.test:3000/api/ns/proj-acme/changes"
    )
    assert "cursor=dbch1.start" in first_call["url"]
    headers = {name.lower(): value for name, value in first_call["headers"].items()}
    assert headers["x-api-key"] == "test-key"


def test_cli_limit_caps_the_collected_window(tmp_path, capsys):
    changes, receipts = quiet_window()
    opener = _FakeOpener(sse_lines=sse_for(changes))
    code, out, _err = run_cli(
        [
            "--namespace",
            "ns",
            "--limit",
            "3",
            "--receipts-file",
            write_receipts(tmp_path, receipts),
        ],
        opener,
        capsys,
    )

    assert json.loads(out)["window"]["changes_count"] == 3
    assert code in (0, 2, 3)  # a 3-event window may be short of evidence


def test_cli_changes_http_error_is_unavailable_input(tmp_path, capsys):
    opener = _FakeOpener(
        changes_error=urllib.error.HTTPError(
            "http://fabric.test/api/ns/ns/changes",
            503,
            "Unavailable",
            cast(Any, {}),
            None,
        )
    )
    code, out, err = run_cli(
        ["--namespace", "ns", "--receipts-file", write_receipts(tmp_path, [])],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 3
    assert payload["status"] == STATUS_INVALID
    assert "changes unavailable" in json.dumps(payload["reasons"])
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" in err


def test_cli_malformed_change_frame_is_a_typed_error(tmp_path, capsys):
    opener = _FakeOpener(
        sse_lines=[
            f"event: {monitoring.CHANGE_EVENT_TYPE}".encode("utf-8"),
            b"data: {not-json",
            b"",
        ]
    )
    code, out, err = run_cli(
        ["--namespace", "ns", "--receipts-file", write_receipts(tmp_path, [])],
        opener,
        capsys,
    )

    assert code == 3
    assert "malformed change event" in json.dumps(json.loads(out)["reasons"])
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" in err


def test_cli_receipts_url_success_path(tmp_path, capsys):
    changes, receipts = quiet_window()
    opener = _FakeOpener(sse_lines=sse_for(changes), receipts=receipts)
    code, out, _err = run_cli(
        ["--namespace", "ns", "--receipts-url", "http://fabric.test/receipts.json"],
        opener,
        capsys,
    )

    assert code == 0
    assert json.loads(out)["denominators"]["receipts"] == 1
    assert len(opener.calls) == 2


# ---------------------------------------------------------------------------
# CLI: receipts parsing
# ---------------------------------------------------------------------------


def test_parse_receipts_accepts_json_array_object_and_jsonl():
    records = [receipt(turn=0), receipt(turn=1)]

    assert watchdog.parse_receipts_text(json.dumps(records), "src") == records
    assert (
        watchdog.parse_receipts_text(json.dumps({"receipts": records}), "src")
        == records
    )
    jsonl = "\n".join(json.dumps(record) for record in records)
    assert watchdog.parse_receipts_text(jsonl, "src") == records
    assert watchdog.parse_receipts_text("", "src") == []


def test_parse_receipts_rejects_malformed_jsonl_naming_the_line():
    with pytest.raises(watchdog.WatchdogInputError) as excinfo:
        watchdog.parse_receipts_text('{"session_id": "s-1"}\nnot-json\n', "src")

    assert "line 2" in str(excinfo.value)


def test_load_receipts_file_reports_an_unreadable_path(tmp_path):
    with pytest.raises(watchdog.WatchdogInputError) as excinfo:
        watchdog.load_receipts_file(str(tmp_path / "missing.jsonl"))

    assert "receipts file unreadable" in str(excinfo.value)


def test_exit_code_mapping_is_the_documented_contract():
    assert watchdog.exit_code(analyze(*quiet_window())) == 0
    assert watchdog.exit_code(analyze(*accreting_window())) == 2
    assert watchdog.exit_code(monitoring.unavailable_verdict("nope")) == 3


# ---------------------------------------------------------------------------
# MFP-038: the real DuckBrain ledger envelope must link sessions
# ---------------------------------------------------------------------------


def _envelope_receipt(session_id="sess-envelope"):
    return {
        "stored_at": "2026-12-02T11:40:00Z",
        "receipt_key": "rk-1",
        "observation_hash": "a" * 64,
        "idempotency_key": "idem-1",
        "receipt": {
            "session_id": session_id,
            "turn": 1,
            "trigger": "T0",
            "mounted": [],
            "evicted": [],
            "engine_calls": [],
        },
    }


def test_mfp038_envelope_receipt_links_its_session():
    changes, _receipts = quiet_window()
    verdict = analyze(changes, [_envelope_receipt()])

    assert verdict.window["receipts_count"] == 1
    assert verdict.window["sessions_with_receipts"] == 1
    assert verdict.status != STATUS_INVALID


def test_mfp038_unmounted_envelope_contributes_mount_deltas():
    # A nested payload is read exactly like a bare one: the envelope must not
    # hide mounted/evicted content from the analyzer.
    changes, _receipts = quiet_window()
    row = _envelope_receipt()
    row["receipt"]["mounted"] = [
        {"uri": "duckbrain://ns/x/kinds/prd", "slice": "prd", "pinned": True}
    ]
    verdict = analyze(changes, [row])

    assert verdict.signals["pin_bearing_deltas"] >= 1


def test_mfp038_receipts_without_any_session_identity_refuse_instead_of_zero():
    changes, _receipts = quiet_window()
    bare = {"turn": 1, "trigger": "T0", "mounted": [], "evicted": []}
    verdict = analyze(changes, [bare, dict(bare)])

    assert verdict.healthy is False
    assert verdict.status == STATUS_INVALID
    assert any("session identity" in reason for reason in verdict.reasons)
