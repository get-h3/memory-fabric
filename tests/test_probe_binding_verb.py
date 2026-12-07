"""Offline controls for the binding battery; live evidence is separate."""

from __future__ import annotations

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


def test_daemon_identity_parses_ss_listener_and_start_time(monkeypatch, tmp_path):
    class Proc:
        stdout = (
            "LISTEN 0 4096 127.0.0.1:3000 0.0.0.0:* "
            'users:(("node",pid=3184570,fd=21))\n'
        )

    monkeypatch.setattr(probe.subprocess, "run", lambda *a, **k: Proc())
    stats = tmp_path / "stat"
    stats.write_text(f"4242 (node) S {'0 ' * 18}500 {'0 ' * 10}", encoding="utf-8")
    real_path = probe.Path

    def fake_path(value):
        if str(value) == "/proc/3184570/stat":
            return stats
        if str(value) == "/proc/stat":
            return _BtimeFile({"btime": "1796540000"})
        return real_path(value)

    monkeypatch.setattr(probe, "Path", fake_path)
    monkeypatch.setattr(probe.os, "sysconf", lambda name: 100)

    identity = probe.daemon_identity("http://127.0.0.1:3000")

    assert identity["pid"] == 3184570
    assert identity["source"] == "ss"
    assert identity["reason"] is None
    assert identity["started_at"].startswith("2026-12-06T")


def test_daemon_identity_degrades_to_null_without_a_listener(monkeypatch):
    class Proc:
        stdout = ""

    monkeypatch.setattr(probe.subprocess, "run", lambda *a, **k: Proc())
    identity = probe.daemon_identity("http://127.0.0.1:3000")
    assert identity["pid"] is None
    assert identity["source"] == "unavailable"
    assert identity["reason"]


def test_daemon_identity_never_raises_when_ss_is_missing(monkeypatch):
    def boom(*args, **kwargs):
        raise FileNotFoundError("ss")

    monkeypatch.setattr(probe.subprocess, "run", boom)
    identity = probe.daemon_identity("http://127.0.0.1:3000")
    assert identity["pid"] is None
    assert "ss unavailable" in identity["reason"]


class _BtimeFile:
    def __init__(self, values):
        self._values = values

    def read_text(self, encoding="utf-8"):
        return "".join(f"{k} {v}\n" for k, v in self._values.items())

    def __str__(self):
        return "/proc/stat"


def test_request_timeout_defaults_and_env_override(monkeypatch):
    monkeypatch.delenv("MFH_BATTERY_TIMEOUT_S", raising=False)
    assert probe.request_timeout() == probe.DEFAULT_TIMEOUT_S
    assert probe.DEFAULT_TIMEOUT_S >= 60
    monkeypatch.setenv("MFH_BATTERY_TIMEOUT_S", "7.5")
    assert probe.request_timeout() == 7.5
    monkeypatch.setenv("MFH_BATTERY_TIMEOUT_S", "not-a-number")
    assert probe.request_timeout() == probe.DEFAULT_TIMEOUT_S
    monkeypatch.setenv("MFH_BATTERY_TIMEOUT_S", "0")
    assert probe.request_timeout() == probe.DEFAULT_TIMEOUT_S


def test_request_reports_the_transport_error_class(monkeypatch):
    def boom(*args, **kwargs):
        raise TimeoutError("read timed out")

    monkeypatch.setattr(probe, "urlopen", boom)
    result = probe.request("http://127.0.0.1:3000/x", "token-value")
    assert result["status"] is None
    assert result["body"]["detail"] == "TimeoutError"


class _FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self._payload = payload

    def read(self):
        return self._payload.encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_run_emits_the_documented_json_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the printed document's shape: a re-measurement must reproduce it."""

    calls = {"post": 0}
    emitted: dict[str, str] = {}

    def fake_urlopen(req, timeout=None):
        if req.get_method() == "POST":
            calls["post"] += 1
            if calls["post"] == 1:
                emitted["session_id"] = json.loads(req.data)["session_id"]
                return _FakeResponse(201, json.dumps({"status": "inserted"}))
            return _FakeResponse(
                403,
                json.dumps(
                    {
                        "error": "denied: table_grant fabric_binding",
                        "code": "FORBIDDEN",
                        "reason": "table_grant",
                    }
                ),
            )
        readback = {
            "session_id": emitted["session_id"],
            "project": "ns-under-test",
            "source": "scheduler-lane-wake",
        }
        return _FakeResponse(200, json.dumps(readback))

    monkeypatch.setattr(probe, "urlopen", fake_urlopen)
    monkeypatch.setattr(probe, "daemon_identity", lambda base: {"pid": 1})
    row_probe = probe.run(
        "ns-under-test",
        "tok-writer-aaa111",
        "tok-reader-bbb222",
        None,
        "http://127.0.0.1:3000",
    )

    assert set(row_probe) == {
        "timestamp_utc",
        "namespace",
        "daemon",
        "session_id",
        "positive",
        "negative",
        "pass",
    }
    assert row_probe["daemon"] == {"pid": 1}
    assert set(row_probe["positive"]) == {"pass", "post", "get"}
    assert set(row_probe["negative"]) == {"pass", "post"}
    assert row_probe["positive"]["pass"] is True
    assert row_probe["negative"]["pass"] is True
    assert row_probe["pass"] is True
