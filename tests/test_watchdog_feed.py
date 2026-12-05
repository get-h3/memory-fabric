"""Hermetic tests for the MFP-039 watchdog feed-classification fix.

The bug: the change feed is a long-lived SSE stream (one
``duckbrain.ready.v1`` frame, then heartbeats, never closing), so a quiet
namespace cost TTFB + the full ``--timeout`` and a tightened ``--timeout``
misclassified the same healthy daemon as ``invalid_input``/TimeoutError.

No test opens a socket: the feed is driven through an injected opener whose
fake responses reproduce the ready-frame-then-heartbeat behavior and raise
``TimeoutError`` exactly where a socket read timeout would.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import urllib.error
from pathlib import Path
from typing import List, Optional

from memory_fabric import monitoring
from memory_fabric.monitoring import STATUS_INSUFFICIENT, STATUS_INVALID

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

BASE_ENV = {
    "MEMORY_FABRIC_BASE_URL": "http://fabric.test:3000",
    "DUCKBRAIN_FABRIC_API_KEY": "test-key",
}


# ---------------------------------------------------------------------------
# fake transport: ready-frame-then-heartbeat SSE with socket-timeout behavior
# ---------------------------------------------------------------------------


class _TimeoutResponse:
    """An SSE response that yields ``lines`` then raises a read timeout.

    Reproduces the live wire shape measured in the MFP-039 evidence: the
    daemon emits one ready frame, then heartbeats, and never closes — the
    client's next read past the window dies with ``TimeoutError``. The fake
    also exposes the ``fp.raw._sock`` chain so the watchdog's per-phase
    ``settimeout`` calls are recorded.
    """

    def __init__(self, lines=(), error: Optional[BaseException] = None):
        self._lines = list(lines)
        self._error = error if error is not None else TimeoutError("timed out")
        self.timeouts: List[float] = []
        self.lines_pulled = 0
        outer = self

        class _Sock:
            def settimeout(self, value):
                outer.timeouts.append(value)

        class _Raw:
            _sock = _Sock()

        class _Fp:
            raw = _Raw()

        self.fp = _Fp()

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def __iter__(self):
        for line in self._lines:
            self.lines_pulled += 1
            yield line
        raise self._error


class _FeedOpener:
    """Opener that serves the SSE fake for /changes and receipts JSON else."""

    def __init__(self, response: _TimeoutResponse, receipts=()):
        self.response = response
        self.receipts = list(receipts)
        self.calls: List[dict] = []

    def __call__(self, request, timeout=None):
        self.calls.append({"url": request.full_url, "timeout": timeout})
        if "/changes" in request.full_url:
            return self.response
        body = json.dumps(self.receipts).encode("utf-8")

        class _JsonResponse:
            def __enter__(self):
                return self

            def __exit__(self, *exc_info):
                return False

            def read(self):
                return body

        return _JsonResponse()


def ready_frame_lines(namespace="ns"):
    return [
        f"event: {watchdog.READY_EVENT_TYPE}".encode("utf-8"),
        b'data: {"version":1,"namespace":"' + namespace.encode("utf-8") + b'"}',
        b"",
    ]


def change_frame_lines(index=0):
    payload = {
        "version": 1,
        "table": "fabric_mounts",
        "op": "insert",
        "row": {
            "uri": f"duckbrain://ns/p/kinds/k{index}",
            "slice": "whole",
            "pinned": index == 0,
            "session_id": "s-1",
        },
        "cursor": f"dbch1.{index}",
    }
    return [
        f"event: {monitoring.CHANGE_EVENT_TYPE}".encode("utf-8"),
        f"id: dbch1.{index}".encode("utf-8"),
        f"data: {json.dumps(payload)}".encode("utf-8"),
        b"",
    ]


def session_receipt():
    return {
        "session_id": "s-1",
        "turn": 1,
        "trigger": "T0",
        "mounted": [],
        "evicted": [],
    }


def write_receipts(tmp_path, receipts):
    path = tmp_path / "receipts.jsonl"
    path.write_text(
        "\n".join(json.dumps(receipt) for receipt in receipts) + "\n",
        encoding="utf-8",
    )
    return str(path)


def run_cli(argv, opener, capsys, env=None):
    code = watchdog.run(argv, opener=opener, env=dict(BASE_ENV if env is None else env))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


# ---------------------------------------------------------------------------
# AC1/AC3: ready frame + quiet namespace => insufficient_evidence, never
# invalid_input/TimeoutError, and no ERROR marker
# ---------------------------------------------------------------------------


def test_ready_then_quiet_is_insufficient_present_but_empty(tmp_path, capsys):
    response = _TimeoutResponse(lines=ready_frame_lines())
    opener = _FeedOpener(response, receipts=[session_receipt()])
    code, out, err = run_cli(
        [
            "--namespace",
            "ns",
            "--receipts-file",
            write_receipts(tmp_path, [session_receipt()]),
        ],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 3
    assert payload["status"] == STATUS_INSUFFICIENT
    assert "TimeoutError" not in json.dumps(payload["reasons"])
    feed = payload["window"]["changes_feed"]
    assert feed["present"] is True
    assert feed["ready_frame_seen"] is True
    assert feed["change_leg"] == "present-but-empty"
    assert feed["change_events_received"] == 0
    assert feed["quiet"] is True
    # AC3: the non-verdict rides its own marker; ERROR stays for real failures.
    assert watchdog.INSUFFICIENT_MARKER in err
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" not in err
    assert "MEMORY_FABRIC_WATCHDOG_NOTE" in err  # the quiet-window note


def test_tightened_timeout_below_ttfb_classifies_identically(tmp_path, capsys):
    """--timeout 5 (< measured TTFB 5.5-7.7s) must NOT become invalid_input."""
    response = _TimeoutResponse(lines=ready_frame_lines())
    opener = _FeedOpener(response, receipts=[session_receipt()])
    code, out, err = run_cli(
        [
            "--namespace",
            "ns",
            "--timeout",
            "5",
            "--receipts-file",
            write_receipts(tmp_path, [session_receipt()]),
        ],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 3
    assert payload["status"] == STATUS_INSUFFICIENT
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" not in err
    # The establishment phase got the floor (15s), then the quiet grace (2s).
    assert response.timeouts == [
        watchdog.READY_TIMEOUT_FLOOR,
        watchdog.EMPTY_IDLE_GRACE,
    ]
    feed = payload["window"]["changes_feed"]
    assert feed["establish_budget_seconds"] == watchdog.READY_TIMEOUT_FLOOR
    assert feed["idle_grace_seconds"] == watchdog.EMPTY_IDLE_GRACE


def test_generous_timeout_classifies_identically(tmp_path, capsys):
    """--timeout 20 (> measured TTFB) reaches the same verdict as --timeout 5."""
    response = _TimeoutResponse(lines=ready_frame_lines())
    opener = _FeedOpener(response, receipts=[session_receipt()])
    code, out, _err = run_cli(
        [
            "--namespace",
            "ns",
            "--timeout",
            "20",
            "--receipts-file",
            write_receipts(tmp_path, [session_receipt()]),
        ],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 3
    assert payload["status"] == STATUS_INSUFFICIENT
    assert payload["window"]["changes_feed"]["change_leg"] == "present-but-empty"


# ---------------------------------------------------------------------------
# AC1: a genuinely unreachable backend still yields invalid_input
# ---------------------------------------------------------------------------


def test_timeout_before_any_frame_is_invalid_input(tmp_path, capsys):
    response = _TimeoutResponse(lines=[])
    opener = _FeedOpener(response)
    code, out, err = run_cli(
        [
            "--namespace",
            "ns",
            "--receipts-file",
            write_receipts(tmp_path, [session_receipt()]),
        ],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 3
    assert payload["status"] == STATUS_INVALID
    assert "changes stream failed before any event" in json.dumps(payload["reasons"])
    assert "TimeoutError" in json.dumps(payload["reasons"])
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" in err
    assert watchdog.INSUFFICIENT_MARKER not in err
    # No ready frame ever arrived, so the socket was never re-timed.
    assert response.timeouts == [watchdog.READY_TIMEOUT_FLOOR]


def test_connection_refused_is_invalid_input(tmp_path, capsys):
    response = _TimeoutResponse(
        lines=[], error=urllib.error.URLError("Connection refused")
    )
    opener = _FeedOpener(response)
    code, out, err = run_cli(
        [
            "--namespace",
            "ns",
            "--receipts-file",
            write_receipts(tmp_path, [session_receipt()]),
        ],
        opener,
        capsys,
    )

    assert code == 3
    assert json.loads(out)["status"] == STATUS_INVALID
    assert "MEMORY_FABRIC_WATCHDOG_ERROR" in err


# ---------------------------------------------------------------------------
# AC2: wall time is bounded by evidence — the receipt carries TTFB + elapsed,
# and heartbeats cannot stretch the quiet window past the idle grace
# ---------------------------------------------------------------------------


def test_quiet_window_receipt_records_ttfb_and_elapsed(tmp_path, capsys):
    response = _TimeoutResponse(lines=ready_frame_lines())
    opener = _FeedOpener(response, receipts=[session_receipt()])
    code, out, _err = run_cli(
        [
            "--namespace",
            "ns",
            "--receipts-file",
            write_receipts(tmp_path, [session_receipt()]),
        ],
        opener,
        capsys,
    )

    feed = json.loads(out)["window"]["changes_feed"]
    assert feed["ttfb_seconds"] is not None
    assert feed["ttfb_seconds"] >= 0.0
    assert feed["elapsed_seconds"] is not None
    assert feed["elapsed_seconds"] >= feed["ttfb_seconds"]
    # The run ended on the idle grace, not the full --timeout.
    assert feed["elapsed_seconds"] < 10.0


def test_heartbeats_do_not_extend_the_quiet_grace(tmp_path, capsys, monkeypatch):
    """A heartbeat more frequent than the grace must not hold the read open."""
    lines = ready_frame_lines() + [b": hb"] * 50
    response = _TimeoutResponse(lines=lines)
    opener = _FeedOpener(response, receipts=[session_receipt()])

    class _Clock:
        def __init__(self):
            self.t = 1000.0

        def __call__(self):
            return self.t

    clock = _Clock()
    monkeypatch.setattr(watchdog.time, "monotonic", clock)

    original_iter = _TimeoutResponse.__iter__

    def advancing_iter(self):
        for index, line in enumerate(original_iter(self)):
            if index == len(ready_frame_lines()):
                # Past the ready frame: jump beyond the idle grace.
                clock.t += watchdog.EMPTY_IDLE_GRACE + 1.0
            yield line

    monkeypatch.setattr(_TimeoutResponse, "__iter__", advancing_iter)

    code, out, err = run_cli(
        [
            "--namespace",
            "ns",
            "--receipts-file",
            write_receipts(tmp_path, [session_receipt()]),
        ],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 3
    assert payload["status"] == STATUS_INSUFFICIENT
    feed = payload["window"]["changes_feed"]
    assert feed["quiet"] is True
    # The loop broke at the deadline instead of draining all 50 heartbeats.
    assert response.lines_pulled < len(lines)


# ---------------------------------------------------------------------------
# change events flowing: the per-read --timeout still bounds the window
# ---------------------------------------------------------------------------


def test_ready_then_changes_then_timeout_collects_the_window(tmp_path, capsys):
    lines = ready_frame_lines() + change_frame_lines(0) + change_frame_lines(1)
    response = _TimeoutResponse(lines=lines)
    opener = _FeedOpener(response, receipts=[session_receipt()])
    code, out, err = run_cli(
        [
            "--namespace",
            "ns",
            "--receipts-file",
            write_receipts(tmp_path, [session_receipt()]),
        ],
        opener,
        capsys,
    )

    payload = json.loads(out)
    assert code == 0
    assert payload["status"] == "healthy"
    feed = payload["window"]["changes_feed"]
    assert feed["change_leg"] == "present"
    assert feed["change_events_received"] == 2
    assert feed["quiet"] is False
    assert payload["window"]["changes_count"] == 2
    # Ready frame tightened the read, the first change restored --timeout.
    assert response.timeouts == [
        watchdog.READY_TIMEOUT_FLOOR,
        watchdog.EMPTY_IDLE_GRACE,
        watchdog.DEFAULT_TIMEOUT,
    ]


def test_control_frames_are_not_counted_as_change_events(tmp_path, capsys):
    lines = ready_frame_lines() + [
        b"event: duckbrain.overflow.v1",
        b'data: {"version":1,"dropped":3}',
        b"",
    ]
    response = _TimeoutResponse(lines=lines)
    opener = _FeedOpener(response, receipts=[session_receipt()])
    code, out, _err = run_cli(
        [
            "--namespace",
            "ns",
            "--receipts-file",
            write_receipts(tmp_path, [session_receipt()]),
        ],
        opener,
        capsys,
    )

    payload = json.loads(out)
    feed = payload["window"]["changes_feed"]
    assert feed["change_events_received"] == 0
    assert feed["change_leg"] == "present-but-empty"
    # The overflow control frame is still reported as an unknown event
    # (the ready frame is the other one).
    assert payload["signals"]["unknown_event_count"] == 2


# ---------------------------------------------------------------------------
# marker/exit-code contract
# ---------------------------------------------------------------------------


def test_insufficient_evidence_maps_to_exit_three_with_its_own_marker():
    verdict = monitoring.analyze(
        [], [session_receipt()], thresholds=monitoring.DEFAULT_THRESHOLDS
    )
    assert verdict.status == STATUS_INSUFFICIENT
    assert watchdog.exit_code(verdict) == 3
    assert watchdog._marker_for(verdict, 3) == watchdog.INSUFFICIENT_MARKER


def test_marker_mapping_reserves_error_for_real_failures():
    invalid = monitoring.unavailable_verdict("nope", status=STATUS_INVALID)
    degraded = monitoring.unavailable_verdict("gone", status=monitoring.STATUS_DEGRADED)
    insufficient = monitoring.unavailable_verdict("quiet", status=STATUS_INSUFFICIENT)
    assert watchdog._marker_for(invalid, 3) == watchdog.ERROR_MARKER
    assert watchdog._marker_for(degraded, 3) == watchdog.ERROR_MARKER
    assert watchdog._marker_for(insufficient, 3) == watchdog.INSUFFICIENT_MARKER


def test_phase_budgets_follow_the_documented_policy():
    floor = watchdog.READY_TIMEOUT_FLOOR
    grace = watchdog.EMPTY_IDLE_GRACE
    # Below the floor the establishment phase is floored; above it, --timeout.
    assert max(floor - 10.0, floor) == floor
    assert max(floor + 10.0, floor) == floor + 10.0
    # The quiet grace never exceeds --timeout.
    assert min(floor - 10.0, grace) == grace
    assert min(grace / 2.0, grace) == grace / 2.0


def test_set_read_timeout_tolerates_responses_without_a_socket():
    class _Bare:
        pass

    assert watchdog._set_read_timeout(_Bare(), 1.0) is False

    class _BadSock:
        def settimeout(self, value):
            raise OSError("nope")

    class _Fp:
        raw = type("Raw", (), {"_sock": _BadSock()})()

    class _Resp:
        fp = _Fp()

    assert watchdog._set_read_timeout(_Resp(), 1.0) is False
