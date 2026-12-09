#!/usr/bin/env python3
"""MFP-066: detect served-session plugin-tool staleness that file parity cannot see.

The Hermes api_server gateway snapshots the plugin tool surface at PROCESS
START. A byte-equal deploy copy (scripts/check_deploy_parity.sh,
scripts/sync_plugin_deploy.py) cannot see that a long-running gateway still
serves the OLD surface: new ``provides_tools`` verbs stay unreachable from
every session until the gateway restarts. This probe compares what the
manifest ADVERTISES against what a fresh throwaway ``hermes -z`` census
session actually has BOUND, and adds a gateway-process-age signal (pid
start-time vs the deploy copy's surface-defining file mtimes).

Exit classes (fail closed — never infer):

  0  served surface covers every advertised tool
  1  shortfall: the census session is missing advertised tools (stdout JSON
     names each MISSING tool)
  2  indeterminate: the census transport failed (hermes missing, nonzero
     exit, timeout, or unparseable/empty output). NEVER reported as a
     shortfall — an empty or unreadable answer is not evidence of absence.
  3  usage error (bad arguments, unreadable manifest)

stdout is exactly one JSON object (the repo probe convention); it never
carries credentials. The process-age signal is corroboration only: file
mtimes alone cannot name missing tools, so age never produces exit 1.

Usage:
    python3 scripts/check_served_surface.py
    python3 scripts/check_served_surface.py --plugin-yaml PATH
    python3 scripts/check_served_surface.py --served-file FIXTURE.json
    python3 scripts/check_served_surface.py --gateway-pid PID
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import TypedDict

DEFAULT_PLUGIN_YAML = Path("~/.hermes/plugins/memory-fabric/plugin.yaml")
DEFAULT_HERMES = "hermes"
DEFAULT_TIMEOUT_S = 300.0

# The tool-surface-defining files in the deploy copy: the manifest that
# declares provides_tools and the module that registers the tools.
SURFACE_FILES = ("plugin.yaml", "tools.py")

CENSUS_PROMPT = (
    "Introspection task: list EVERY tool whose name contains the substring "
    '"fabric" that is DIRECTLY bound in your tool context for this session '
    "(tools you could call right now by name — NOT anything discoverable via "
    "tool_search or deferred catalogs). Reply with ONLY a JSON object of the "
    'exact shape {"fabric_tools": ["name1", ...]} and nothing else.'
)

USAGE = (
    "usage: check_served_surface.py [--plugin-yaml PATH] [--served-file FILE] "
    "[--gateway-pid PID] [--hermes BIN] [--timeout SECONDS] [--help]"
)

# The manifest declares the tools as a single-line YAML flow list; the repo is
# stdlib-first, so parse that line rather than requiring a YAML parser.
_PROVIDES_RE = re.compile(r"^provides_tools:\s*\[(.*)\]\s*$", re.MULTILINE)
_JSON_OBJECT_RE = re.compile(r"\{[^{}]*\}", re.DOTALL)


def parse_provides_tools(manifest_text: str) -> tuple[str, ...]:
    """Parse the advertised tool names from plugin.yaml ``provides_tools``.

    Raises ValueError when the key is absent or the flow list is malformed —
    the caller treats that as a usage error, never as an empty advertisement.
    """
    match = _PROVIDES_RE.search(manifest_text)
    if match is None:
        raise ValueError("plugin.yaml has no parseable single-line provides_tools list")
    names = tuple(
        name.strip().strip("'\"")
        for name in match.group(1).split(",")
        if name.strip().strip("'\"")
    )
    if not names:
        raise ValueError("provides_tools list is empty")
    return names


def extract_served_tools(raw: str) -> tuple[str, ...]:
    """Extract the census session's bound fabric tool names from its output.

    Accepts the JSON object bare or inside markdown fences, with surrounding
    transport chatter. Raises ValueError when no object carrying a
    ``fabric_tools`` list of strings can be parsed — the caller maps that to
    the indeterminate class, never to a shortfall.
    """
    for match in _JSON_OBJECT_RE.finditer(raw):
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue
        tools = payload.get("fabric_tools")
        if not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
            continue
        names = tuple(dict.fromkeys(t.strip() for t in tools if t.strip()))
        if not names:
            raise ValueError(
                "census session reported an empty fabric tool list; cannot "
                "distinguish a plugin-less surface from a census failure"
            )
        return names
    raise ValueError("census output carried no parseable fabric_tools JSON object")


def census_raw_output(
    hermes_bin: str, prompt: str, timeout_s: float
) -> tuple[str | None, str]:
    """Run the throwaway ``hermes -z`` census; return (stdout, error)."""
    try:
        proc = subprocess.run(
            [hermes_bin, "-z", prompt],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    except OSError as exc:
        return None, f"census transport failed to launch ({hermes_bin!r}): {exc}"
    except subprocess.TimeoutExpired:
        return None, f"census transport timed out after {timeout_s:g}s"
    if proc.returncode != 0:
        return None, f"census transport exited {proc.returncode}"
    if not proc.stdout.strip():
        return None, "census transport produced no stdout"
    return proc.stdout, ""


def gateway_start_epoch(pid: int) -> int | None:
    """Process start time as a unix epoch second, from /proc (None if unknown)."""
    try:
        clk_tck = os.sysconf("SC_CLK_TCK")
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        btime_line = next(
            line
            for line in Path("/proc/stat").read_text(encoding="utf-8").splitlines()
            if line.startswith("btime ")
        )
    except (OSError, StopIteration, ValueError):
        return None
    # comm may contain spaces/parens; everything after the LAST ')' is fixed-order.
    fields = stat.rpartition(")")[2].split()
    try:
        # fields[19] is field 22 (starttime) after pid/comm consume indexes -2/-1.
        starttime_ticks = int(fields[19])
        btime = int(btime_line.split()[1])
    except (IndexError, ValueError):
        return None
    return btime + starttime_ticks // clk_tck


def find_gateway_pids() -> list[int]:
    """All live gateway pids via pgrep, self excluded; empty when pgrep fails."""
    try:
        proc = subprocess.run(
            ["pgrep", "-f", "gateway run"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    pids = [int(line) for line in proc.stdout.split() if line.strip().isdigit()]
    return sorted(pid for pid in set(pids) if pid != os.getpid())


def gateway_cmdline(pid: int) -> str:
    """The process cmdline as one space-joined string ('' when unreadable)."""
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return ""
    return raw.replace(b"\x00", b" ").decode("utf-8", "replace").strip()


def classify_gateway_cmdline(cmdline: str) -> str:
    """Profile/args identity of a gateway process from its cmdline."""
    match = re.search(r"--profile[ =](\S+)", cmdline)
    if match is not None:
        return f"profile {match.group(1)}"
    if cmdline:
        return "default api_server"
    return "identity unavailable"


def gateway_identity(pid: int) -> str:
    """Human-identifiable gateway name: pid plus profile/args identity."""
    return f"pid {pid}: {classify_gateway_cmdline(gateway_cmdline(pid))}"


class GatewayDiscovery(TypedDict):
    """Result of live gateway discovery: see discover_gateways()."""

    age_pid: int | None
    pids: list[int]
    identities: list[str]
    census_pid: int | None
    notes: list[str]


def discover_gateways() -> GatewayDiscovery:
    """Live gateway discovery with disclosed ambiguity (never a silent null).

    Returns ``{"age_pid", "pids", "identities", "census_pid", "notes"}``:
    ``age_pid`` is the single unambiguous gateway for the age signal (None
    when zero or several processes match); ``census_pid`` names the
    default-profile gateway a fresh ``hermes -z`` census would be served by
    when exactly one such candidate exists.
    """
    pids = find_gateway_pids()
    identities = [gateway_identity(pid) for pid in pids]
    profiles = [classify_gateway_cmdline(gateway_cmdline(pid)) for pid in pids]
    notes: list[str] = []
    if len(pids) > 1:
        notes.append(
            f"gateway discovery ambiguous: {len(pids)} processes match "
            f"'gateway run' (pids {', '.join(map(str, pids))}); gateway-age "
            "signal skipped — pass --gateway-pid PID to disambiguate"
        )
    elif not pids:
        notes.append("no process matched 'gateway run'; gateway-age signal unavailable")
    census_pid: int | None = None
    default_pids = [
        pid for pid, profile in zip(pids, profiles) if profile == "default api_server"
    ]
    if len(default_pids) == 1:
        census_pid = default_pids[0]
    elif len(default_pids) > 1:
        notes.append(
            "census gateway ambiguous: multiple default-profile gateways "
            f"(pids {', '.join(map(str, default_pids))}) could serve the "
            "hermes -z census session"
        )
    return {
        "age_pid": pids[0] if len(pids) == 1 else None,
        "pids": pids,
        "identities": identities,
        "census_pid": census_pid,
        "notes": notes,
    }


def surface_mtime_epoch(plugin_yaml: Path) -> tuple[int | None, list[str]]:
    """Newest mtime among the surface-defining files in the deploy copy.

    Returns (epoch_or_None, note_list) — a missing surface file is a note, not
    a probe failure: the census remains the authoritative arm.
    """
    deploy_dir = plugin_yaml.resolve().parent
    notes: list[str] = []
    newest: int | None = None
    for name in SURFACE_FILES:
        path = deploy_dir / name
        try:
            mtime = int(path.stat().st_mtime)
        except OSError:
            notes.append(f"surface file absent: {path}")
            continue
        if newest is None or mtime > newest:
            newest = mtime
    return newest, notes


def age_signal(plugin_yaml: Path, gateway_pid: int | None) -> dict[str, object]:
    """Gateway-process-age signal: pid/start-time vs deploy surface mtimes.

    Discovery ambiguity is disclosed, never silent (MFP-071): when the
    ``gateway run`` pgrep matches more than one process the age signal stays
    null but ``gateway_pids``, ``gateway_identities`` and an ``age_notes``
    entry explain the skip and name the ``--gateway-pid`` escape hatch;
    ``census_gateway_pid`` names the default-profile gateway serving the
    census when exactly one exists.
    """
    payload: dict[str, object] = {
        "gateway_pid": gateway_pid,
        "gateway_start_epoch": None,
        "surface_newest_mtime_epoch": None,
        "gateway_stale": None,
    }
    newest, notes = surface_mtime_epoch(plugin_yaml)
    payload["surface_newest_mtime_epoch"] = newest
    if gateway_pid is not None:
        payload["gateway_pids"] = [gateway_pid]
        payload["gateway_identity"] = gateway_identity(gateway_pid)
    else:
        discovery = discover_gateways()
        payload["gateway_pids"] = discovery["pids"]
        identities = discovery["identities"]
        if identities:
            payload["gateway_identities"] = identities
        census_pid = discovery["census_pid"]
        if census_pid is not None:
            payload["census_gateway_pid"] = census_pid
            payload["census_gateway_identity"] = gateway_identity(census_pid)
        gateway_pid = discovery["age_pid"]
        payload["gateway_pid"] = gateway_pid
        if gateway_pid is not None:
            payload["gateway_identity"] = gateway_identity(gateway_pid)
        notes.extend(discovery["notes"])
    if notes:
        payload["age_notes"] = notes
    if gateway_pid is None or newest is None:
        return payload
    start = gateway_start_epoch(gateway_pid)
    payload["gateway_start_epoch"] = start
    if start is not None:
        # Stale = the gateway predates a surface-defining deploy refresh.
        payload["gateway_stale"] = start < newest
    return payload


def shortfall_remediation(payload: dict[str, object]) -> dict[str, object]:
    """Name the documented fix (docs/deploy-parity.md §8) and who to restart."""
    candidates: list[str] = []
    preferred = payload.get("census_gateway_identity") or payload.get(
        "gateway_identity"
    )
    if preferred:
        candidates.append(str(preferred))
    identities = payload.get("gateway_identities")
    if isinstance(identities, list):
        for ident in identities:
            text = str(ident)
            if text not in candidates:
                candidates.append(text)
    if not candidates:
        candidates.append("undetermined — pass --gateway-pid PID to identify")
    return {
        "fix": (
            "restart the gateway so it re-snapshots provides_tools "
            "(docs/deploy-parity.md §8 restart requirement)"
        ),
        "restart_candidates": candidates,
    }


def parse_args(argv: list[str]) -> dict[str, object]:
    """Small explicit CLI parser (nonzero usage errors stay a distinct class)."""
    opts: dict[str, object] = {
        "plugin_yaml": None,
        "served_file": None,
        "gateway_pid": None,
        "hermes": DEFAULT_HERMES,
        "timeout_s": str(DEFAULT_TIMEOUT_S),
    }
    index = 0
    while index < len(argv):
        arg = argv[index]
        flag, inline = (arg.split("=", 1) + [""])[:2] if "=" in arg else (arg, None)
        if flag in ("--help", "-h"):
            opts["help"] = True
            return opts
        if flag in (
            "--plugin-yaml",
            "--served-file",
            "--gateway-pid",
            "--hermes",
            "--timeout",
        ):
            value = inline
            if value is None:
                index += 1
                if index >= len(argv):
                    raise ValueError(f"{flag} needs a value")
                value = argv[index]
            if not value.strip():
                raise ValueError(f"{flag} needs a value")
            if flag == "--gateway-pid" and not value.strip().isdigit():
                raise ValueError("--gateway-pid needs an integer pid")
            key = flag.lstrip("-").replace("-", "_")
            opts[key] = value.strip()
        elif arg.startswith("--"):
            raise ValueError(f"unknown argument: {arg}")
        else:
            raise ValueError(f"unexpected positional argument: {arg}")
        index += 1
    return opts


def emit(payload: dict[str, object]) -> None:
    """The entire stdout contract: exactly one JSON object, never a credential."""
    print(json.dumps(payload, sort_keys=True))


def main(argv: list[str]) -> int:
    try:
        opts = parse_args(argv[1:])
    except ValueError as exc:
        emit({"status": "usage", "error": str(exc), "usage": USAGE})
        return 3
    if opts.get("help"):
        emit(
            {
                "status": "usage",
                "usage": USAGE,
                "exit_classes": {
                    "0": "ok",
                    "1": "shortfall",
                    "2": "indeterminate",
                    "3": "usage",
                },
            }
        )
        # --help is a successful usage request: CLI convention (and the graded
        # MFP-066 criterion) require exit 0; exit classes 1-3 stay reserved for
        # evaluation outcomes only.
        return 0

    plugin_yaml = Path(str(opts["plugin_yaml"] or DEFAULT_PLUGIN_YAML)).expanduser()
    try:
        advertised = parse_provides_tools(plugin_yaml.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        emit(
            {
                "status": "usage",
                "error": f"manifest unreadable or invalid: {exc}",
                "plugin_yaml": str(plugin_yaml),
            }
        )
        return 3

    served_file = opts.get("served_file")
    # Explicit --gateway-pid wins; otherwise age_signal discovers the gateway
    # (with disclosed ambiguity) so discovery happens exactly once.
    gateway_pid: int | None = None
    if opts.get("gateway_pid") is not None:
        gateway_pid = int(str(opts["gateway_pid"]))
    raw: str | None
    census_error: str
    if served_file is not None:
        try:
            raw = Path(str(served_file)).expanduser().read_text(encoding="utf-8")
        except OSError as exc:
            emit(
                {
                    "status": "indeterminate",
                    "error": f"served fixture unreadable: {exc}",
                    "advertised": list(advertised),
                    "missing": None,
                }
            )
            return 2
        census_error = ""
        source = f"fixture:{served_file}"
    else:
        raw, census_error = census_raw_output(
            str(opts["hermes"]), CENSUS_PROMPT, float(str(opts["timeout_s"]))
        )
        source = "census:hermes -z"

    payload: dict[str, object] = {
        "status": "indeterminate",
        "source": source,
        "advertised": list(advertised),
        "served": None,
        "missing": None,
    }
    payload.update(age_signal(plugin_yaml, gateway_pid))
    if raw is not None:
        try:
            served = extract_served_tools(raw)
        except ValueError as exc:
            payload["error"] = str(exc)
            emit(payload)
            return 2
        payload["served"] = list(served)
        missing = [name for name in advertised if name not in set(served)]
        payload["missing"] = missing
        payload["status"] = "shortfall" if missing else "ok"
        if missing:
            # AC3: the failure output a CI/consumer sees must name the
            # documented fix and the candidate gateway process to restart.
            payload["remediation"] = shortfall_remediation(payload)
        emit(payload)
        return 1 if missing else 0

    payload["error"] = census_error
    emit(payload)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
