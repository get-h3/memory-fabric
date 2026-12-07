"""MFP-055 — the pilot battery must PROVE the size refusal, not report caps.

The battery used to set ``enforced`` (later renamed ``visible``) merely because
a ``fabric_budget`` call answered with a dict: a green check that no over-cap
write had ever tested. Independent audit MFP-048 finding 2 is exactly that gap.

These tests cover the replacement: an ATTEMPTED over-cap write recorded at both
layers — the plugin's pre-wire check and the server's own refusal — with the
wire scripted, so the suite never opens a socket (``tests/conftest.py`` arms a
network audit hook for that).

The refusal arms are driven through the real provider for the plugin layer and
a fake provider only where the point IS the fake's answer (nothing enforces).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from memory_fabric import record_contract as rc
from tests.conftest import RecordingWireClient, SCOPED_TAGS

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "pilot_rollout.py"
CAP = rc.RECORD_MAX_CANONICAL_BYTES


@pytest.fixture(scope="module")
def pilot():
    """Load scripts/pilot_rollout.py by path (scripts/ is not a package)."""
    spec = importlib.util.spec_from_file_location("mfp055_pilot_rollout", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _scoped(make_provider, client=None):
    client = client if client is not None else RecordingWireClient()
    provider = make_provider(client=client)
    provider.initialize("mfp055-session", session_tags=dict(SCOPED_TAGS))
    return provider, client


class _FakeProvider:
    """Answers tool calls from a script without any wire client at all."""

    def __init__(self, tool_bodies: dict[str, object] | None = None) -> None:
        self._client = None
        self.tool_bodies = tool_bodies or {}
        self.tool_calls: list[tuple[str, dict]] = []

    def handle_tool_call(self, name, args):
        self.tool_calls.append((name, dict(args)))
        return json.dumps(self.tool_bodies.get(name, {"status": "ok", "ok": True}))


def _budget_report(cap=CAP):
    return {
        "status": "ok",
        "ok": True,
        "tool": "fabric_budget",
        "budget": {
            "project": "proj-acme",
            "usage_source": "none",
            "usage_source_detail": "no usage counter is available",
            "measured": False,
            "per_record": {
                "cap_bytes": cap,
                "used_bytes": None,
                "remaining_bytes": None,
            },
            "per_kind": {
                "lesson": {
                    "cap_bytes": None,
                    "used_bytes": None,
                    "remaining_bytes": None,
                }
            },
            "per_project": {
                "soft_bytes": 1048576,
                "hard_bytes": 4194304,
                "used_bytes": None,
                "remaining_soft_bytes": None,
                "remaining_hard_bytes": None,
            },
            "max_revisions_per_key": 5,
            "classes": {
                "ephemeral": {"ttl_days": 1, "storage_cost": "low"},
                "working": {"ttl_days": 30, "storage_cost": "medium"},
                "durable": {"ttl_days": None, "storage_cost": "high"},
            },
        },
    }


# ---------------------------------------------------------------------------
# the two layers, driven through the shipped helpers
# ---------------------------------------------------------------------------


def test_over_cap_write_is_refused_pre_wire_and_by_the_server(
    pilot, make_provider, monkeypatch
):
    provider, client = _scoped(make_provider)
    before = len(client.calls)

    wire_calls = []

    def fake_wire(method, path, token, body=None):
        wire_calls.append({"method": method, "path": path, "body": body})
        return 400, {
            "error": f"record is {CAP + 4096} canonical bytes (cap {CAP})",
            "code": "SIZE_OVER_CAP",
        }

    monkeypatch.setattr(pilot, "wire", fake_wire)
    refusal = pilot.prove_cap_refusal(provider, "proj-acme", "tok", CAP)

    # The required observation: attempted, layer, status, code, record id.
    assert refusal["attempted"] is True
    assert refusal["layer"] == "server"
    assert refusal["status"] == 400
    assert refusal["code"] == "SIZE_OVER_CAP"
    assert refusal["record_id"] == refusal["server"]["record_id"]
    assert refusal["cap_bytes"] == CAP
    assert refusal["oversized_chars"] == CAP + 4096

    # Plugin layer: refused with the typed code, persisted nothing, no wire I/O.
    plugin_arm = refusal["plugin"]
    assert plugin_arm["refused"] is True
    assert plugin_arm["status"] == "refused"
    assert plugin_arm["code"] == "SIZE_OVER_CAP"
    assert plugin_arm["persisted"] is False
    assert plugin_arm["wire_calls"] == 0
    assert len(client.calls) == before
    # The id named for the plugin arm is the id that write WOULD have targeted.
    assert plugin_arm["record_id"] == rc.derive_record_id(
        "proj-acme", "mfp-055-overcap-proof", "x" * (CAP + 4096)
    )

    # Server layer: a real POST of the oversized body to the scoped route.
    server_arm = refusal["server"]
    assert server_arm["refused"] is True
    assert server_arm["http_status"] == 400
    assert server_arm["code"] == "SIZE_OVER_CAP"
    assert server_arm["request_body_bytes"] > CAP
    assert wire_calls and wire_calls[0]["method"] == "POST"
    assert wire_calls[0]["path"] == "/scoped-records"
    assert wire_calls[0]["body"]["content"] == "x" * (CAP + 4096)


def test_server_acceptance_is_not_reported_as_server_enforcement(
    pilot, make_provider, monkeypatch
):
    """If the store took an over-cap record, the evidence must say so loudly."""
    provider, _client = _scoped(make_provider)
    monkeypatch.setattr(
        pilot,
        "wire",
        lambda method, path, token, body=None: (
            201,
            {"persisted": True, "revision": 1},
        ),
    )
    refusal = pilot.prove_cap_refusal(provider, "proj-acme", "tok", CAP)
    assert refusal["server"]["refused"] is False
    assert refusal["layer"] == "plugin-pre-wire"  # the plugin still shielded
    assert refusal["code"] == "SIZE_OVER_CAP"

    block = pilot.budget_evidence(
        _FakeProvider({"fabric_budget": _budget_report()}), "proj-acme", "tok"
    )
    assert "NOT enforced server-side" in block["proof"]


def test_nothing_enforcing_is_reported_as_such(pilot, monkeypatch):
    """Neither layer refusing must surface as layer='none', not as a pass."""
    monkeypatch.setattr(
        pilot, "wire", lambda method, path, token, body=None: (201, {"persisted": True})
    )
    provider = _FakeProvider(
        {"fabric_remember": {"status": "ok", "ok": True, "persisted": True}}
    )
    refusal = pilot.prove_cap_refusal(provider, "proj-acme", "tok", CAP)
    assert refusal["attempted"] is True
    assert refusal["layer"] == "none"
    assert refusal["status"] is None
    assert refusal["code"] is None
    assert refusal["plugin"]["refused"] is False
    assert refusal["server"]["refused"] is False


# ---------------------------------------------------------------------------
# the budget block reports observations, not a tool-success boolean
# ---------------------------------------------------------------------------


def test_budget_evidence_reports_observed_facts(pilot, monkeypatch):
    monkeypatch.setattr(
        pilot,
        "wire",
        lambda method, path, token, body=None: (400, {"code": "SIZE_OVER_CAP"}),
    )
    provider = _FakeProvider(
        {
            "fabric_budget": _budget_report(),
            "fabric_remember": {
                "status": "refused",
                "ok": False,
                "persisted": False,
                "code": "SIZE_OVER_CAP",
                "cap": CAP,
            },
        }
    )
    block = pilot.budget_evidence(provider, "proj-acme", "tok")

    assert block["cap_bytes"] == CAP
    assert block["project"] == "proj-acme"
    assert block["usage_source"] == "none"
    assert block["usage_measured"] is False
    assert "no usage counter" in block["usage_source_detail"]
    assert block["refusal"]["attempted"] is True
    assert block["refusal"]["layer"] == "server"
    assert block["refusal"]["status"] == 400
    assert block["refusal"]["code"] == "SIZE_OVER_CAP"
    assert block["refusal"]["record_id"]
    # The proof string names the size, the cap and the layer that refused.
    proof = block["proof"]
    assert str(CAP + 4096) in proof and str(CAP) in proof
    assert "layer=server" in proof and "SIZE_OVER_CAP" in proof
    # The defect this row exists for: no success-derived enforcement flag.
    assert "enforced" not in block
    assert "visible" not in block


# ---------------------------------------------------------------------------
# the call counter itself
# ---------------------------------------------------------------------------


def test_counting_client_calls_counts_then_restores(pilot):
    client = RecordingWireClient()
    original = client.scoped_record
    with pilot.counting_client_calls(client) as counts:
        client.scoped_record("GET", "ns", "rec_a")
        client.scoped_record("GET", "ns", "rec_b")
        assert counts == {"scoped_record": 2}
    assert client.scoped_record == original
    client.scoped_record("GET", "ns", "rec_c")  # no longer counted
    assert counts == {"scoped_record": 2}
