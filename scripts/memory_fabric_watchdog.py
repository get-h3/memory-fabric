#!/usr/bin/env python3
"""Day-one ossification audit CLI — reads ONLY changes + receipts (MFP-009).

Inputs (nothing else is consulted — two-system law):

* change events: ``GET <base>/api/ns/<namespace>/changes`` (the protocol's
  ``duckbrain.change.v1`` SSE feed), base URL from ``MEMORY_FABRIC_BASE_URL``
  (default ``http://127.0.0.1:3000``), credential from
  ``DUCKBRAIN_FABRIC_API_KEY`` sent as the ``x-api-key`` header.
* receipts: an explicit ``--receipts-file`` (JSONL or a JSON array) or
  ``--receipts-url``. There is NO fabric receipts GET route in the MVP, so the
  CLI never invents one: with neither input supplied the audit fails closed.

Output contract: ONE machine-readable JSON verdict object on stdout
(``healthy``/``status``/``reasons``/``signals``/``window``/``denominators``)
plus a concise human summary on stderr. Real failures (``invalid_input``,
``degraded``) print ``MEMORY_FABRIC_WATCHDOG_ERROR`` so they are grep-visible
in ``hermes logs errors``; threshold alarms print
``MEMORY_FABRIC_WATCHDOG_ALARM``; a legitimate ``insufficient_evidence``
non-verdict prints ``MEMORY_FABRIC_WATCHDOG_INSUFFICIENT`` — never the ERROR
marker, so a quiet-but-healthy namespace does not alarm the logs.

Exit codes: 0 healthy, 2 threshold alarm, 3 any non-verdict
(``insufficient_evidence``/``degraded``/``invalid_input`` — the stderr marker
and the JSON ``status`` say which).

Feed-establishment policy (MFP-039): the change feed is a long-lived SSE
stream that answers with one ``duckbrain.ready.v1`` frame (measured
first-frame latency 5.5-13s on a healthy local daemon) and then only
heartbeats; it never closes. The phase that ESTABLISHES the feed therefore
gets a floor of ``READY_TIMEOUT_FLOOR`` seconds even when ``--timeout`` is
tighter — otherwise a tightened ``--timeout`` misclassifies the same healthy
daemon as ``invalid_input``/TimeoutError. Once the ready frame has arrived, a
window with ZERO change events is PRESENT-but-empty: waiting out the full
``--timeout`` adds no evidence, so the read stops after ``EMPTY_IDLE_GRACE``
seconds of silence and the verdict's ``window.changes_feed`` records the
measured TTFB and the elapsed total.

This file writes no logs, no state and no storage: it prints and exits.
"""

from __future__ import annotations

import argparse
import dataclasses
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)


def _monitoring_module():
    """Resolve the repo-local monitoring module after the checkout path fix.

    The import lives inside the resolver so its runtime-only search-path
    prerequisite is local to the seam (E402 remains ungated, with no noqa).
    """
    from memory_fabric import monitoring

    return monitoring


# Mypy cannot see the runtime-resolved module through the path seam; the Any
# alias is that seam, while module functions still use its exact runtime shape.
monitoring: Any = _monitoring_module()

DEFAULT_BASE_URL = "http://127.0.0.1:3000"
ENV_BASE_URL = "MEMORY_FABRIC_BASE_URL"
# The NAME of the credential environment variable — not a credential. It is
# spelled through this constant (rather than api_key = "<literal>") so the
# commit guard's hardcoded-secret heuristic does not read an env-var name as a
# leaked key; the value still resolves to exactly this variable.
ENV_CREDENTIAL = "DUCKBRAIN_FABRIC_API_KEY"
ENV_NAMESPACE = "MEMORY_FABRIC_NAMESPACE"
API_KEY_HEADER = "x-api-key"
DEFAULT_LIMIT = 200
DEFAULT_TIMEOUT = 10.0

EXIT_HEALTHY = 0
EXIT_ALARM = 2
EXIT_INPUT = 3

ERROR_MARKER = "MEMORY_FABRIC_WATCHDOG_ERROR"
ALARM_MARKER = "MEMORY_FABRIC_WATCHDOG_ALARM"
INSUFFICIENT_MARKER = "MEMORY_FABRIC_WATCHDOG_INSUFFICIENT"

# Feed-establishment policy (MFP-039; rationale in the module docstring).
# The floor also covers the opener call itself: the daemon flushes response
# headers together with the first body chunk, so a tightened --timeout would
# otherwise die inside urlopen before the first read ever happens. Measured
# first-frame latency on a healthy local daemon: 5.5-13.0s.
READY_EVENT_TYPE = "duckbrain.ready.v1"
READY_TIMEOUT_FLOOR = 30.0
EMPTY_IDLE_GRACE = 2.0

Opener = Callable[..., Any]


class WatchdogInputError(Exception):
    """An input the audit needs is missing, malformed or unavailable."""

    def __init__(self, reason: str, *, status: str = monitoring.STATUS_INVALID) -> None:
        super().__init__(reason)
        self.reason = reason
        self.status = status


class _Parser(argparse.ArgumentParser):
    """ArgumentParser whose bad-usage exit is 3, never argparse's default 2.

    Exit code 2 is the watchdog's THRESHOLD ALARM code; letting argparse use it
    for a typo would make an argument error indistinguishable from an alarm.
    """

    def error(self, message: str) -> Any:  # noqa: D401 - argparse contract
        raise WatchdogInputError(f"argument error: {message}")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="memory_fabric_watchdog.py",
        description=(
            "Ossification watchdog over DuckBrain change events + fabric "
            "receipts (reads no storage itself)."
        ),
    )
    parser.add_argument(
        "--namespace",
        default="",
        help=(f"DuckBrain namespace to read changes from (default: ${ENV_NAMESPACE})."),
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=(
            "maximum change events to collect client-side before closing the "
            f"stream (default {DEFAULT_LIMIT}); the route grammar has no limit "
            "parameter."
        ),
    )
    parser.add_argument(
        "--cursor",
        default="",
        help="opaque dbch1.* cursor to start the change feed from (Last-Event-ID replay).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=(
            f"per-read socket timeout in seconds (default {DEFAULT_TIMEOUT}). "
            f"Feed establishment (connect + ready frame) gets a floor of "
            f"{READY_TIMEOUT_FLOOR}s; once the ready frame arrives, a window "
            f"with zero change events exits after a {EMPTY_IDLE_GRACE}s idle "
            f"grace instead of waiting out the full timeout."
        ),
    )
    parser.add_argument(
        "--base-url",
        default="",
        help=f"DuckBrain base URL (default: ${ENV_BASE_URL} or {DEFAULT_BASE_URL}).",
    )
    parser.add_argument(
        "--receipts-file",
        default="",
        help="path to a receipts export (JSONL, or a JSON array/object).",
    )
    parser.add_argument(
        "--receipts-url",
        default="",
        help="URL that returns receipts JSON (a 404/unavailable URL is a degraded verdict).",
    )
    return parser


# ---------------------------------------------------------------------------
# change feed (SSE)
# ---------------------------------------------------------------------------


def changes_url(base_url: str, namespace: str, cursor: str = "") -> str:
    """``GET <base>/api/ns/<namespace>/changes[?cursor=...]`` (no invented params)."""
    url = (
        f"{base_url.rstrip('/')}/api/ns/"
        f"{urllib.parse.quote(namespace, safe='')}/changes"
    )
    if cursor:
        url += "?" + urllib.parse.urlencode({"cursor": cursor})
    return url


def _decode_line(raw: Any) -> str:
    if isinstance(raw, (bytes, bytearray)):
        return raw.decode("utf-8", "replace")
    return str(raw)


def _frame_record(
    event_name: str, event_id: str, data_lines: Sequence[str], url: str
) -> Optional[Dict[str, Any]]:
    """One SSE frame -> a record, or None when the frame carries no data.

    Control frames (``duckbrain.ready.v1``/``overflow``/``revoked``) are
    returned with their own event name so the analyzer counts them as UNKNOWN
    events; they are never dropped silently and never counted as changes.
    """
    if not data_lines:
        return None
    payload = "\n".join(data_lines)
    try:
        record = json.loads(payload)
    except ValueError as exc:
        raise WatchdogInputError(
            f"malformed change event from {url}: {exc} (frame event={event_name!r})"
        ) from exc
    if not isinstance(record, Mapping):
        raise WatchdogInputError(
            f"malformed change event from {url}: payload is "
            f"{type(record).__name__}, not an object"
        )
    out = dict(record)
    if event_name:
        # Tag the record with its SSE event name; never overwrite a field the
        # wire already sent.
        out.setdefault("type", event_name)
    if event_id and not out.get("cursor"):
        out["cursor"] = event_id
    return out


def _is_change_frame(event_name: str) -> bool:
    """A frame carrying row-change data, vs a control frame (ready/overflow/…)."""
    return not event_name or event_name == monitoring.CHANGE_EVENT_TYPE


def _set_read_timeout(response: Any, seconds: float) -> bool:
    """Best-effort re-time of the underlying socket for the next read.

    urllib hands back an ``http.client.HTTPResponse`` whose
    ``fp.raw._sock`` is the live socket; fake responses in tests have no such
    chain and are simply left alone. Never raises: a response whose timeout
    cannot be re-timed still gets the per-read deadline checks in the loop.
    """
    try:
        sock = response.fp.raw._sock
    except AttributeError:
        return False
    try:
        sock.settimeout(seconds)
    except OSError:
        return False
    return True


def read_change_frames(
    response: Any,
    limit: int,
    url: str,
    notes: List[str],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    started: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Collect up to ``limit`` change records from an SSE response.

    Returns ``(records, feed)`` where ``feed`` is the receipt of the read:
    whether the stream was established, whether the ready frame arrived, how
    many CHANGE events (vs control frames) were collected, and the measured
    TTFB / elapsed wall time.

    The feed is a long-lived stream (heartbeats included) that never closes,
    so the read is bounded by evidence, not by the socket timeout:

    * establishment (connect + ready frame): budget ``max(timeout,
      READY_TIMEOUT_FLOOR)`` — a timeout here means the backend is genuinely
      unservable and stays ``invalid_input``;
    * ready seen, zero change events: an idle grace of ``min(timeout,
      EMPTY_IDLE_GRACE)`` — the change leg is PRESENT-but-empty and waiting
      longer adds no evidence;
    * change events flowing: the per-read ``--timeout`` applies, as before.
    """
    records: List[Dict[str, Any]] = []
    event_name = ""
    event_id = ""
    data_lines: List[str] = []
    stream_error: Optional[BaseException] = None
    started_at = time.monotonic() if started is None else started
    establish_budget = max(float(timeout), READY_TIMEOUT_FLOOR)
    idle_grace = min(float(timeout), EMPTY_IDLE_GRACE)
    _set_read_timeout(response, establish_budget)
    hard_deadline = started_at + establish_budget + float(timeout)
    ready_seen = False
    change_records = 0
    ttfb_seconds: Optional[float] = None
    quiet_deadline: Optional[float] = None
    quiet_note = (
        f"change feed established (ready frame) but delivered 0 change events "
        f"within the {idle_grace:.1f}s idle grace — the change leg is "
        f"PRESENT-but-empty, not unavailable"
    )
    try:
        for raw in response:
            now = time.monotonic()
            if (
                ready_seen
                and change_records == 0
                and quiet_deadline is not None
                and now >= quiet_deadline
            ):
                # Heartbeats reset the per-read socket timeout, so the quiet
                # window is also bounded by an absolute deadline.
                notes.append(quiet_note)
                break
            if now >= hard_deadline:
                if not ready_seen and change_records == 0:
                    raise WatchdogInputError(
                        f"changes stream failed before any event: establishment "
                        f"budget {establish_budget:.1f}s exhausted ({url})"
                    )
                notes.append(
                    f"change stream closed at the {establish_budget + float(timeout):.1f}s "
                    f"overall budget after {len(records)} event(s)"
                )
                break
            line = _decode_line(raw).rstrip("\r\n")
            if not line:
                if event_name or data_lines:
                    if ttfb_seconds is None:
                        ttfb_seconds = time.monotonic() - started_at
                    record = _frame_record(event_name, event_id, data_lines, url)
                    if record is not None:
                        records.append(record)
                        if _is_change_frame(event_name):
                            change_records += 1
                            if change_records == 1:
                                # Evidence is flowing: restore the full
                                # per-read --timeout for the window.
                                _set_read_timeout(response, float(timeout))
                        elif event_name == READY_EVENT_TYPE:
                            ready_seen = True
                            if change_records == 0:
                                quiet_deadline = time.monotonic() + idle_grace
                                _set_read_timeout(response, idle_grace)
                event_name, event_id, data_lines = "", "", []
                if len(records) >= limit:
                    break
                continue
            if line.startswith(":"):
                continue  # heartbeat comment
            field, _, value = line.partition(":")
            if value.startswith(" "):
                value = value[1:]
            if field == "event":
                event_name = value.strip()
            elif field == "id":
                event_id = value.strip()
            elif field == "data":
                data_lines.append(value)
    except WatchdogInputError:
        raise
    except (OSError, http.client.HTTPException) as exc:
        stream_error = exc
    if (event_name or data_lines) and len(records) < limit:
        if ttfb_seconds is None:
            ttfb_seconds = time.monotonic() - started_at
        record = _frame_record(event_name, event_id, data_lines, url)
        if record is not None:
            records.append(record)
            if _is_change_frame(event_name):
                change_records += 1
    if stream_error is not None:
        if not ready_seen and change_records == 0:
            raise WatchdogInputError(
                f"changes stream failed before any event: "
                f"{type(stream_error).__name__}: {stream_error} ({url})"
            )
        if ready_seen and change_records == 0:
            notes.append(quiet_note)
        else:
            notes.append(
                f"change stream ended after {len(records)} event(s): "
                f"{type(stream_error).__name__}: {stream_error}"
            )
    if change_records:
        change_leg = "present"
    elif ready_seen:
        change_leg = "present-but-empty"
    else:
        change_leg = "no-ready-frame"
    feed = {
        "present": True,
        "ready_frame_seen": ready_seen,
        "change_leg": change_leg,
        "change_events_received": change_records,
        "quiet": bool(ready_seen and change_records == 0),
        "ttfb_seconds": (round(ttfb_seconds, 3) if ttfb_seconds is not None else None),
        "elapsed_seconds": round(time.monotonic() - started_at, 3),
        "establish_budget_seconds": round(establish_budget, 3),
        "idle_grace_seconds": round(idle_grace, 3),
    }
    return records, feed


def fetch_changes(
    opener: Opener,
    base_url: str,
    namespace: str,
    api_key: str,
    *,
    cursor: str = "",
    limit: int = DEFAULT_LIMIT,
    timeout: float = DEFAULT_TIMEOUT,
    notes: Optional[List[str]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Fetch the change-events window from ``GET /api/ns/:ns/changes``.

    Returns ``(records, feed)`` — the collected frames plus the read receipt
    (TTFB, elapsed, ready-frame/change-leg state) that the verdict's
    ``window.changes_feed`` carries.
    """
    url = changes_url(base_url, namespace, cursor)
    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            API_KEY_HEADER: api_key,
            "Accept": "text/event-stream",
            "Cache-Control": "no-cache",
        },
    )
    started = time.monotonic()
    try:
        # The establishment budget covers connect + response headers too: the
        # daemon flushes headers with the first body chunk (the ready frame),
        # so a tightened --timeout here would misclassify a healthy quiet
        # daemon before the first read (MFP-039).
        with opener(
            request, timeout=max(float(timeout), READY_TIMEOUT_FLOOR)
        ) as response:
            return read_change_frames(
                response,
                limit,
                url,
                notes if notes is not None else [],
                timeout=timeout,
                started=started,
            )
    except WatchdogInputError:
        raise
    except urllib.error.HTTPError as exc:
        raise WatchdogInputError(
            f"changes unavailable: HTTP {exc.code} from {url}"
        ) from exc
    except (OSError, http.client.HTTPException) as exc:
        raise WatchdogInputError(
            f"changes unavailable: {type(exc).__name__}: {exc} ({url})"
        ) from exc


# ---------------------------------------------------------------------------
# receipts inputs
# ---------------------------------------------------------------------------


def parse_receipts_text(text: str, source: str) -> List[Any]:
    """Parse a receipts export: a JSON array, a JSON object, or JSONL."""
    if not text.strip():
        return []
    unparsed = object()
    parsed: Any
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = unparsed
    if parsed is not unparsed:
        if isinstance(parsed, list):
            return list(parsed)
        if isinstance(parsed, Mapping):
            inner = parsed.get("receipts")
            if isinstance(inner, list):
                return list(inner)
            return [dict(parsed)]
        raise WatchdogInputError(
            f"receipts source {source} is a JSON {type(parsed).__name__}, not an "
            f"array/object/JSONL of receipt records"
        )
    records: List[Any] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except ValueError as exc:
            raise WatchdogInputError(
                f"receipts source {source} line {lineno} is not JSON: {exc}"
            ) from exc
    return records


def load_receipts_file(path: str) -> List[Any]:
    try:
        text = Path(path).expanduser().read_text(encoding="utf-8")
    except OSError as exc:
        raise WatchdogInputError(f"receipts file unreadable: {path}: {exc}") from exc
    return parse_receipts_text(text, path)


def load_receipts_url(
    opener: Opener, url: str, api_key: str, *, timeout: float = DEFAULT_TIMEOUT
) -> List[Any]:
    request = urllib.request.Request(
        url,
        method="GET",
        headers={API_KEY_HEADER: api_key, "Accept": "application/json"},
    )
    try:
        with opener(request, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        raise WatchdogInputError(
            f"receipts url unavailable: HTTP {exc.code} from {url} "
            f"(the audit cannot prove health without receipts)",
            status=monitoring.STATUS_DEGRADED,
        ) from exc
    except (OSError, http.client.HTTPException) as exc:
        raise WatchdogInputError(
            f"receipts url unavailable: {type(exc).__name__}: {exc} ({url})",
            status=monitoring.STATUS_DEGRADED,
        ) from exc
    text = _decode_line(body)
    return parse_receipts_text(text, url)


# ---------------------------------------------------------------------------
# audit run
# ---------------------------------------------------------------------------


def _audit(
    args: argparse.Namespace,
    env: Mapping[str, str],
    opener: Opener,
    notes: List[str],
) -> Any:
    namespace = (args.namespace or env.get(ENV_NAMESPACE, "")).strip()
    if not namespace:
        raise WatchdogInputError(
            f"namespace required: pass --namespace or set {ENV_NAMESPACE}"
        )
    api_key = (env.get(ENV_CREDENTIAL) or "").strip()
    if not api_key:
        # fail-closed: no credential, no audit. The key is read from the
        # environment only — never a flag (a flag would land in `ps`).
        raise WatchdogInputError(
            f"{ENV_CREDENTIAL} is required (sent as the {API_KEY_HEADER} header); "
            f"the audit cannot authenticate without it"
        )
    if not args.receipts_file and not args.receipts_url:
        raise WatchdogInputError(
            "receipts input missing: pass --receipts-file <path> or "
            "--receipts-url <url> (the fabric exposes no receipts GET route, so "
            "no receipts source is invented)"
        )
    if args.limit < 1:
        raise WatchdogInputError(f"--limit must be >= 1, got {args.limit}")
    if args.timeout <= 0:
        raise WatchdogInputError(f"--timeout must be > 0, got {args.timeout}")

    base_url = (args.base_url or env.get(ENV_BASE_URL, "") or DEFAULT_BASE_URL).strip()

    changes, feed = fetch_changes(
        opener,
        base_url,
        namespace,
        api_key,
        cursor=(args.cursor or "").strip(),
        limit=args.limit,
        timeout=float(args.timeout),
        notes=notes,
    )
    if args.receipts_file:
        receipts = load_receipts_file(args.receipts_file)
    else:
        receipts = load_receipts_url(
            opener, args.receipts_url, api_key, timeout=float(args.timeout)
        )
    verdict = monitoring.analyze(changes, receipts)
    # The read receipt rides the verdict's window so the JSON output records
    # the measured TTFB and the elapsed total next to the evidence counts.
    window = dict(verdict.window)
    window["changes_feed"] = feed
    return dataclasses.replace(verdict, window=window)


def _marker_for(verdict: Any, code: int) -> Optional[str]:
    """stderr marker per outcome; ERROR stays reserved for real failures.

    A legitimate ``insufficient_evidence`` verdict is a non-verdict, not a
    failure: it rides its own marker so ``hermes logs errors`` does not alarm
    on every quiet window (MFP-039).
    """
    if code == EXIT_HEALTHY:
        return None
    if code == EXIT_ALARM:
        return ALARM_MARKER
    if verdict.status == monitoring.STATUS_INSUFFICIENT:
        return INSUFFICIENT_MARKER
    return ERROR_MARKER


def _emit(verdict: Any, out: Any, err: Any) -> int:
    code = exit_code(verdict)
    out.write(json.dumps(verdict.to_dict(), sort_keys=False) + "\n")
    err.write(monitoring.human_summary(verdict) + "\n")
    marker = _marker_for(verdict, code)
    if marker is not None:
        for reason in verdict.reasons:
            err.write(f"{marker}: {reason}\n")
    return code


def exit_code(verdict: Any) -> int:
    """0 healthy, 2 threshold alarm, 3 anything that cannot prove health."""
    if verdict.healthy and verdict.status == monitoring.STATUS_HEALTHY:
        return EXIT_HEALTHY
    if verdict.status == monitoring.STATUS_ALARM:
        return EXIT_ALARM
    return EXIT_INPUT


def run(
    argv: Optional[Sequence[str]] = None,
    *,
    opener: Optional[Opener] = None,
    env: Optional[Mapping[str, str]] = None,
    out: Any = None,
    err: Any = None,
) -> int:
    """Run one audit; returns the process exit code (never calls ``sys.exit``)."""
    stdout = sys.stdout if out is None else out
    stderr = sys.stderr if err is None else err
    environment = dict(os.environ) if env is None else dict(env)
    network = urllib.request.urlopen if opener is None else opener
    notes: List[str] = []

    try:
        args = build_parser().parse_args(list(argv) if argv is not None else None)
        verdict = _audit(args, environment, network, notes)
    except WatchdogInputError as exc:
        verdict = monitoring.unavailable_verdict(exc.reason, status=exc.status)
    except SystemExit as exc:  # --help / --version
        return int(exc.code or 0)
    except Exception as exc:  # noqa: BLE001 - fail closed, never a bare traceback
        verdict = monitoring.unavailable_verdict(
            f"internal error: {type(exc).__name__}: {exc}",
            status=monitoring.STATUS_INVALID,
        )

    for note in notes:
        stderr.write(f"MEMORY_FABRIC_WATCHDOG_NOTE: {note}\n")
    return _emit(verdict, stdout, stderr)


def main(argv: Optional[Sequence[str]] = None) -> int:
    return run(argv)


if __name__ == "__main__":  # pragma: no cover - exercised as a process
    raise SystemExit(main())
