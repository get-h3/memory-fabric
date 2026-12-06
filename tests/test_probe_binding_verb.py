"""Offline controls for the binding battery; live evidence is separate."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from scripts import probe_binding_verb as probe


def test_battery_checks_both_arms_and_uses_distinct_identities(monkeypatch):
    calls = []
    stored = {}

    def fake_request(url, token, body=None):
        calls.append((url, token, body))
        if token == "reader":
            return {
                "status": 403,
                "body": {
                    "code": "FORBIDDEN",
                    "reason": "table_grant",
                    "error": "fabric_binding",
                },
            }
        if body is not None:
            stored.update(body)
            return {"status": 201, "body": {"outcome": "inserted"}}
        return {"status": 200, "body": dict(stored)}

    monkeypatch.setattr(probe, "request", fake_request)
    result = probe.run("example", "writer", "reader", "bypass", "http://localhost:3000")
    assert result["pass"] and result["bypass_finding"]["observed"]
    assert all(
        parse_qs(urlsplit(c[0]).query)["project_ns"] == ["example"] for c in calls
    )
    assert calls[0][2] == calls[2][2]
    assert calls[0][2]["chat_id"] != calls[3][2]["chat_id"]
    assert calls[0][2]["session_id"] != calls[3][2]["session_id"]


@pytest.mark.parametrize(
    "failure", ["post", "get", "source", "code", "reason", "table", "bypass"]
)
def test_each_failed_arm_fails_battery(monkeypatch, failure):
    stored = {}

    def fake_request(url, token, body=None):
        if token == "reader":
            response = {
                "status": 403,
                "body": {
                    "code": "FORBIDDEN",
                    "reason": "table_grant",
                    "error": "fabric_binding",
                },
            }
            if failure in {"code", "reason", "table"}:
                response["body"][
                    {"code": "code", "reason": "reason", "table": "error"}[failure]
                ] = "wrong"
            return response
        if token == "bypass":
            return {"status": 403 if failure == "bypass" else 201, "body": {}}
        if body is not None:
            stored.update(body)
            return {"status": 500 if failure == "post" else 201, "body": {}}
        if failure == "source":
            stored["source"] = "wrong"
        return {"status": 404 if failure == "get" else 200, "body": dict(stored)}

    monkeypatch.setattr(probe, "request", fake_request)
    assert not probe.run("example", "writer", "reader", "bypass", "http://localhost")[
        "pass"
    ]


def test_cli_failure_is_one_json_and_never_echoes_secret(tmp_path, monkeypatch, capsys):
    token = tmp_path / "token.json"
    token.write_text(json.dumps({"token": "unit-secret"}))
    monkeypatch.setenv("DUCKBRAIN_FABRIC_TOKEN_FILE", str(token))
    assert probe.main(["example"]) == 1
    assert json.loads(capsys.readouterr().out)["pass"] is False
    assert probe.main(["example", "--read-token-file", str(tmp_path / "missing")]) == 1
    output = capsys.readouterr().out
    assert "unit-secret" not in output
    assert json.loads(output)["pass"] is False
