"""MFP-066: the served-surface probe detects gateway snapshot staleness.

File parity (scripts/sync_plugin_deploy.py) cannot see that an
already-running api_server gateway still serves the plugin tool surface it
snapshotted at process start. These tests bind the probe's contract:

- the advertised set parses from plugin.yaml ``provides_tools`` (the real
  repo manifest, the 10 fabric_* names);
- a served set covering the advertisement exits 0 (fixture arm);
- a served set missing advertised tools exits 1 and stdout NAMES the
  missing tools — never exit 0 (the hard refusal);
- a failed census transport (hermes missing, nonzero exit, timeout, garbage
  or empty output, unreadable fixture) exits 2 "indeterminate" — never 1,
  never 0 (the second hard refusal).

The census is exercised only through stub executables and fixture files: the
suite never spawns a live ``hermes -z`` session and never touches the live
deploy directory (same rule as test_sync_plugin_deploy.py).
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from scripts import check_served_surface as probe

REPO = Path(__file__).resolve().parent.parent
MANIFEST = REPO / "plugin.yaml"

ADVERTISED_10 = (
    "fabric_status",
    "fabric_mount",
    "fabric_unmount",
    "fabric_reslice",
    "fabric_write",
    "fabric_remember",
    "fabric_update",
    "fabric_forget",
    "fabric_recall",
    "fabric_budget",
)

# The stale-gateway shape observed live on 2026-12-08 (gateway pid 2312001,
# started 2026-12-05 09:13:55, predating the deploy refresh): 4 old verbs only.
STALE_SERVED = (
    "fabric_status",
    "fabric_mount",
    "fabric_unmount",
    "fabric_write",
)


def _write_stub(tmp_path: Path, body: str) -> Path:
    """An executable stub standing in for the hermes binary."""
    stub = tmp_path / "hermes-stub.py"
    stub.write_text(textwrap.dedent(body), encoding="utf-8")
    stub.chmod(stub.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return stub


def _write_fixture(tmp_path: Path, tools: tuple[str, ...]) -> Path:
    path = tmp_path / "served.json"
    path.write_text(
        json.dumps({"fabric_tools": list(tools)}, indent=2), encoding="utf-8"
    )
    return path


def _run_probe(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(REPO / "scripts" / "check_served_surface.py"), *args],
        capture_output=True,
        text=True,
        timeout=120,
    )


def _payload(proc: subprocess.CompletedProcess[str]) -> dict[str, object]:
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    assert len(lines) == 1, f"stdout must be exactly one JSON object: {proc.stdout!r}"
    payload = json.loads(lines[0])
    assert isinstance(payload, dict)
    return payload


# --- AC1: the advertised set parses from the real manifest -----------------


def test_provides_tools_parse_from_real_manifest() -> None:
    assert (
        probe.parse_provides_tools(MANIFEST.read_text(encoding="utf-8"))
        == ADVERTISED_10
    )


def test_parse_rejects_missing_or_empty_list() -> None:
    with pytest.raises(ValueError):
        probe.parse_provides_tools("name: memory-fabric\n")
    with pytest.raises(ValueError):
        probe.parse_provides_tools("provides_tools: []\n")


# --- extraction: census output shapes --------------------------------------


def test_extract_served_accepts_bare_and_fenced_json() -> None:
    bare = '{"fabric_tools": ["fabric_status", "fabric_write"]}\n'
    fenced = f"Sure — here is the list:\n```json\n{bare}```\ndone.\n"
    assert probe.extract_served_tools(bare) == ("fabric_status", "fabric_write")
    assert probe.extract_served_tools(fenced) == ("fabric_status", "fabric_write")


def test_extract_served_rejects_garbage_and_wrong_shape() -> None:
    for bad in ("", "model said no", '{"other": []}', '{"fabric_tools": "x"}'):
        with pytest.raises(ValueError):
            probe.extract_served_tools(bad)


def test_extract_served_rejects_empty_list_as_indeterminate() -> None:
    # An empty answer cannot distinguish a plugin-less surface from a census
    # failure — it must land in the indeterminate class, never a shortfall.
    with pytest.raises(ValueError, match="empty"):
        probe.extract_served_tools('{"fabric_tools": []}')


# --- fixture arm: green and red ---------------------------------------------


def test_probe_green_when_fixture_covers_advertised(tmp_path: Path) -> None:
    fixture = _write_fixture(tmp_path, ADVERTISED_10)
    proc = _run_probe("--plugin-yaml", str(MANIFEST), "--served-file", str(fixture))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = _payload(proc)
    assert payload["status"] == "ok"
    assert payload["missing"] == []


def test_probe_red_names_missing_tools_and_never_exits_zero(tmp_path: Path) -> None:
    fixture = _write_fixture(tmp_path, STALE_SERVED)
    proc = _run_probe("--plugin-yaml", str(MANIFEST), "--served-file", str(fixture))
    payload = _payload(proc)
    # Hard refusal: a missing-name shortfall must never be exit 0.
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert payload["status"] == "shortfall"
    missing = payload["missing"]
    assert isinstance(missing, list)
    assert set(missing) == set(ADVERTISED_10) - set(STALE_SERVED)
    # stdout names each missing tool (single JSON object contract).
    for name in missing:
        assert name in proc.stdout


# --- indeterminate class: transport failure is NEVER a shortfall -------------


def _assert_indeterminate(proc: subprocess.CompletedProcess[str]) -> None:
    payload = _payload(proc)
    # Hard refusal: transport failure must be exit 2, never 0 and never 1.
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert payload["status"] == "indeterminate"
    assert payload["missing"] is None


def test_probe_indeterminate_when_hermes_binary_missing(tmp_path: Path) -> None:
    proc = _run_probe(
        "--plugin-yaml",
        str(MANIFEST),
        "--hermes",
        str(tmp_path / "no-such-hermes"),
        "--timeout",
        "5",
    )
    _assert_indeterminate(proc)


def test_probe_indeterminate_when_census_exits_nonzero(tmp_path: Path) -> None:
    stub = _write_stub(tmp_path, "import sys\nsys.exit(3)\n")
    proc = _run_probe(
        "--plugin-yaml", str(MANIFEST), "--hermes", str(stub), "--timeout", "20"
    )
    _assert_indeterminate(proc)


def test_probe_indeterminate_on_garbage_census_stdout(tmp_path: Path) -> None:
    stub = _write_stub(tmp_path, 'print("the session saw no fabric tools at all")\n')
    proc = _run_probe(
        "--plugin-yaml", str(MANIFEST), "--hermes", str(stub), "--timeout", "20"
    )
    _assert_indeterminate(proc)


def test_probe_indeterminate_on_empty_census_list(tmp_path: Path) -> None:
    stub = _write_stub(
        tmp_path, 'import json; print(json.dumps({"fabric_tools": []}))\n'
    )
    proc = _run_probe(
        "--plugin-yaml", str(MANIFEST), "--hermes", str(stub), "--timeout", "20"
    )
    _assert_indeterminate(proc)


def test_probe_indeterminate_on_census_timeout(tmp_path: Path) -> None:
    stub = _write_stub(tmp_path, "import time; time.sleep(30)\n")
    proc = _run_probe(
        "--plugin-yaml", str(MANIFEST), "--hermes", str(stub), "--timeout", "1"
    )
    _assert_indeterminate(proc)


def test_probe_indeterminate_on_unreadable_fixture(tmp_path: Path) -> None:
    proc = _run_probe(
        "--plugin-yaml",
        str(MANIFEST),
        "--served-file",
        str(tmp_path / "absent.json"),
    )
    _assert_indeterminate(proc)


# --- process-age signal (corroboration only, never an exit driver) ----------


def test_age_signal_unknown_pid_is_never_a_verdict(tmp_path: Path) -> None:
    # An unknown gateway pid leaves gateway_stale None: the age signal is
    # corroboration only and can never drive the exit class on its own.
    surface = tmp_path / "plugin.yaml"
    surface.write_text("name: memory-fabric\n", encoding="utf-8")
    payload = probe.age_signal(surface, None)
    assert payload["gateway_stale"] is None
    assert payload["surface_newest_mtime_epoch"] is not None


def test_gateway_start_epoch_for_own_pid_is_recent() -> None:
    import os
    import time

    start = probe.gateway_start_epoch(os.getpid())
    if start is None:  # non-Linux / restricted /proc: nothing to assert here
        pytest.skip("/proc start-time unavailable")
    assert start is not None  # narrow for the type checker past the skip
    now = time.time()
    assert now - 86400 < start <= now + 5


# --- usage class -------------------------------------------------------------


def test_usage_error_on_missing_manifest(tmp_path: Path) -> None:
    proc = _run_probe("--plugin-yaml", str(tmp_path / "absent-plugin.yaml"))
    assert proc.returncode == 3, proc.stdout + proc.stderr
    payload = _payload(proc)
    assert payload["status"] == "usage"


def test_usage_error_on_bad_args() -> None:
    proc = _run_probe("--not-a-flag")
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert _payload(proc)["status"] == "usage"


def test_help_documented_in_repo_wrapper() -> None:
    # AC2: the wrapper must invoke the probe AFTER the file-parity step.
    wrapper = (REPO / "scripts" / "check_deploy_parity.sh").read_text(encoding="utf-8")
    assert "check_served_surface.py" in wrapper
    parity_pos = wrapper.index("DEPLOY-PARITY OK")
    served_pos = wrapper.index("check_served_surface.py", parity_pos)
    assert served_pos > parity_pos, "served-surface leg must run after file parity"


# --- MFP-071: gateway discovery discloses ambiguity, never silent ------------


def test_classify_gateway_cmdline_identities() -> None:
    assert probe.classify_gateway_cmdline("hermes gateway run") == "default api_server"
    assert (
        probe.classify_gateway_cmdline("python hermes --profile voice gateway run")
        == "profile voice"
    )
    assert (
        probe.classify_gateway_cmdline("hermes --profile=voice gateway run")
        == "profile voice"
    )
    assert probe.classify_gateway_cmdline("") == "identity unavailable"


def test_find_gateway_pids_parses_excludes_self_sorted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Proc:
        returncode = 0
        stdout = f"2312001\nnotapid\n{os.getpid()}\n1408255\n"

    monkeypatch.setattr(probe.subprocess, "run", lambda *a, **k: _Proc())
    assert probe.find_gateway_pids() == [1408255, 2312001]


def test_age_signal_single_gateway_populates_as_today(tmp_path: Path) -> None:
    # AC4: with --gateway-pid (or a single discovery match) the age signal
    # populates exactly as before, and the pid is echoed and identified.
    surface = tmp_path / "plugin.yaml"
    surface.write_text("name: memory-fabric\n", encoding="utf-8")
    payload = probe.age_signal(surface, os.getpid())
    assert payload["gateway_pid"] == os.getpid()
    assert payload["gateway_pids"] == [os.getpid()]
    start = payload["gateway_start_epoch"]
    if start is None:  # non-Linux / restricted /proc
        pytest.skip("/proc start-time unavailable")
    assert isinstance(start, int)  # narrow for the type checker past the skip
    newest = payload["surface_newest_mtime_epoch"]
    assert isinstance(newest, int)
    assert payload["gateway_stale"] is (start < newest)
    identity = payload["gateway_identity"]
    assert isinstance(identity, str)
    assert identity.startswith(f"pid {os.getpid()}")


def test_age_signal_multi_gateway_discloses_skip_not_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # AC1/AC2: on a multi-gateway host the age signal is skipped but the skip
    # is DISCLOSED with the pid list, identities, and the --gateway-pid
    # escape hatch — never a wrong pid, never a crash.
    surface = tmp_path / "plugin.yaml"
    surface.write_text("name: memory-fabric\n", encoding="utf-8")
    cmdlines = {
        1408255: "hermes --profile voice gateway run",
        2312001: "hermes gateway run",
    }
    monkeypatch.setattr(probe, "find_gateway_pids", lambda: [1408255, 2312001])
    monkeypatch.setattr(probe, "gateway_cmdline", lambda pid: cmdlines[pid])
    payload = probe.age_signal(surface, None)
    assert payload["gateway_pid"] is None
    assert payload["gateway_stale"] is None
    assert payload["gateway_pids"] == [1408255, 2312001]
    assert payload["gateway_identities"] == [
        "pid 1408255: profile voice",
        "pid 2312001: default api_server",
    ]
    notes = payload["age_notes"]
    assert isinstance(notes, list)
    joined = " ".join(str(n) for n in notes)
    assert "ambiguous" in joined
    assert "--gateway-pid" in joined
    # AC2: the default-profile gateway serving the hermes -z census is named.
    assert payload["census_gateway_pid"] == 2312001
    assert payload["census_gateway_identity"] == "pid 2312001: default api_server"


def test_age_signal_multi_default_gateway_census_ambiguous(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    surface = tmp_path / "plugin.yaml"
    surface.write_text("name: memory-fabric\n", encoding="utf-8")
    cmdlines = {
        111: "hermes gateway run",
        222: "python -m hermes_cli gateway run",
    }
    monkeypatch.setattr(probe, "find_gateway_pids", lambda: [111, 222])
    monkeypatch.setattr(probe, "gateway_cmdline", lambda pid: cmdlines[pid])
    payload = probe.age_signal(surface, None)
    assert "census_gateway_pid" not in payload
    notes = payload["age_notes"]
    assert isinstance(notes, list)
    joined = " ".join(str(n) for n in notes)
    assert "census gateway ambiguous" in joined


def _run_probe_with_pgrep(
    tmp_path: Path, pgrep_pids: tuple[int, ...], *args: str
) -> subprocess.CompletedProcess[str]:
    """Run the probe with a stub pgrep on PATH faking the gateway matches."""
    stub_dir = tmp_path / "pgrep-bin"
    stub_dir.mkdir(exist_ok=True)
    stub = stub_dir / "pgrep"
    stub.write_text(
        "#!/bin/sh\n" + "".join(f"echo {pid}\n" for pid in pgrep_pids),
        encoding="utf-8",
    )
    stub.chmod(stub.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    env = dict(os.environ)
    env["PATH"] = f"{stub_dir}{os.pathsep}{env.get('PATH', '')}"
    return subprocess.run(
        [sys.executable, str(REPO / "scripts" / "check_served_surface.py"), *args],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )


def test_probe_multi_gateway_discloses_skipped_age_signal(tmp_path: Path) -> None:
    # AC1 end-to-end: the default live-run shape (discovery, no flag) on a
    # multi-gateway host must disclose the skip; the exit class is unchanged.
    fixture = _write_fixture(tmp_path, ADVERTISED_10)
    proc = _run_probe_with_pgrep(
        tmp_path,
        (1408255, 2312001),
        "--plugin-yaml",
        str(MANIFEST),
        "--served-file",
        str(fixture),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = _payload(proc)
    assert payload["gateway_pid"] is None
    assert payload["gateway_stale"] is None
    assert payload["gateway_pids"] == [1408255, 2312001]
    notes = payload["age_notes"]
    assert isinstance(notes, list)
    joined = " ".join(str(n) for n in notes)
    assert "ambiguous" in joined
    assert "--gateway-pid" in joined


def test_probe_single_gateway_discovers_and_identifies(tmp_path: Path) -> None:
    fixture = _write_fixture(tmp_path, ADVERTISED_10)
    proc = _run_probe_with_pgrep(
        tmp_path,
        (os.getpid(),),
        "--plugin-yaml",
        str(MANIFEST),
        "--served-file",
        str(fixture),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = _payload(proc)
    assert payload["gateway_pid"] == os.getpid()
    identity = payload["gateway_identity"]
    assert isinstance(identity, str)
    assert identity.startswith(f"pid {os.getpid()}")
    age_notes = payload.get("age_notes", [])
    assert isinstance(age_notes, list)
    assert not any("ambiguous" in str(n) for n in age_notes)


def test_probe_gateway_pid_flag_echoed_in_age_signal(tmp_path: Path) -> None:
    # AC2: with --gateway-pid the pid must still be echoed as today.
    fixture = _write_fixture(tmp_path, ADVERTISED_10)
    proc = _run_probe(
        "--plugin-yaml",
        str(MANIFEST),
        "--served-file",
        str(fixture),
        "--gateway-pid",
        "4242",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = _payload(proc)
    assert payload["gateway_pid"] == 4242
    assert payload["gateway_pids"] == [4242]


def test_probe_shortfall_names_restart_fix_and_candidate(tmp_path: Path) -> None:
    # AC3: a shortfall names the documented fix (gateway restart so it
    # re-snapshots provides_tools) and the candidate gateway to restart.
    fixture = _write_fixture(tmp_path, STALE_SERVED)
    proc = _run_probe(
        "--plugin-yaml",
        str(MANIFEST),
        "--served-file",
        str(fixture),
        "--gateway-pid",
        "2312001",
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    payload = _payload(proc)
    remediation = payload["remediation"]
    assert isinstance(remediation, dict)
    fix = str(remediation["fix"])
    assert "restart" in fix
    assert "provides_tools" in fix
    candidates = remediation["restart_candidates"]
    assert isinstance(candidates, list)
    assert any("2312001" in str(c) for c in candidates)


def test_probe_shortfall_multi_gateway_remediation_names_candidates(
    tmp_path: Path,
) -> None:
    fixture = _write_fixture(tmp_path, STALE_SERVED)
    proc = _run_probe_with_pgrep(
        tmp_path,
        (1408255, 2312001),
        "--plugin-yaml",
        str(MANIFEST),
        "--served-file",
        str(fixture),
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    payload = _payload(proc)
    remediation = payload["remediation"]
    assert isinstance(remediation, dict)
    candidates = remediation["restart_candidates"]
    assert isinstance(candidates, list)
    assert candidates
    joined = " ".join(str(c) for c in candidates)
    assert "1408255" in joined or "2312001" in joined
