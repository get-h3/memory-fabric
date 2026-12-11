"""Hermetic CLI and JSON tests for the live wire probe (MFH-009).

The provider is replaced by a recording fake: these tests never contact the
live daemon. The separately documented live invocation is the integration arm.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scripts import probe_live_wire as probe


def token_file(tmp_path: Path, token: str = "unit-test-token") -> Path:
    path = tmp_path / "mint.json"
    path.write_text(json.dumps({"token": token}), encoding="utf-8")
    return path


def install_provider(
    monkeypatch: pytest.MonkeyPatch,
    *,
    scoped: bool = True,
    mounted: int = 1,
    prefetch: str = "real prefetched content",
) -> list[Any]:
    created: list[Any] = []

    class FakeProvider:
        def __init__(self, *, profile: str, config_root: str):
            self.profile = profile
            self.config_root = config_root
            self._mounts = [
                SimpleNamespace(
                    uri="duckbrain://ns/example/kinds/*",
                    status="applied" if mounted else "unapplied",
                    served_chars=len(prefetch),
                    content=prefetch,
                    detail="fake wire detail",
                )
            ]
            created.append(self)

        def initialize(self, session_id: str, *, session_tags: dict[str, str]):
            self.session_id = session_id
            self.session_tags = session_tags
            self.api_key_seen = os.environ.get("DUCKBRAIN_FABRIC_API_KEY")

        def prefetch(self, query: str, *, session_id: str) -> str:
            assert query == "probe"
            assert session_id == self.session_id
            return prefetch

        def stats(self) -> dict[str, object]:
            return {
                "scoped": scoped,
                "grade": "declared",
                "mounted": mounted,
                "mounts": mounted,
                "degraded_reason": "",
                "wire_client_reason": "",
            }

    monkeypatch.setattr(probe, "MemoryFabricProvider", FakeProvider)
    return created


def test_parse_args_flag_env_and_default_precedence(tmp_path: Path):
    explicit = tmp_path / "explicit.json"
    namespace, path, boot = probe.parse_args(
        ["--bootstrap", "--token-file", str(explicit), " project-ns "],
        {probe.TOKEN_FILE_ENV: "/from/env.json"},
    )
    assert (namespace, path, boot) == ("project-ns", explicit, True)
    assert probe.parse_args(["ns"], {probe.TOKEN_FILE_ENV: "/from/env.json"})[
        1
    ] == Path("/from/env.json")
    assert (
        probe.parse_args(["ns"], {})[1] == Path(probe.DEFAULT_TOKEN_FILE).expanduser()
    )


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["ns", "other"],
        [""],
        ["--unknown", "ns"],
        ["--token-file"],
        ["--token-file="],
        ["--bootstrap", "--bootstrap", "ns"],
    ],
)
def test_invalid_arguments_emit_typed_usage(args: list[str], capsys):
    code = probe.main(["probe_live_wire.py", *args])
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload == {"status": "usage", "error": probe.USAGE}


def test_invalid_token_file_is_generic_and_does_not_echo_secret(
    tmp_path: Path, monkeypatch, capsys
):
    missing = tmp_path / "absent.json"
    monkeypatch.setenv(probe.TOKEN_FILE_ENV, str(missing))
    code = probe.main(["probe_live_wire.py", "memory-fabric-foreman"])
    text = capsys.readouterr().out
    assert code == 3
    assert json.loads(text) == {
        "status": "unavailable",
        "error": "token file unreadable or invalid",
        "namespace": "memory-fabric-foreman",
    }
    assert str(missing) not in text


def test_success_json_shape_scope_and_environment_restore(
    tmp_path: Path, monkeypatch, capsys, no_network
):
    mint = token_file(tmp_path)
    providers = install_provider(monkeypatch)
    monkeypatch.delenv("DUCKBRAIN_FABRIC_API_KEY", raising=False)
    monkeypatch.setenv(probe.TOKEN_FILE_ENV, str(mint))

    code = probe.main(["probe_live_wire.py", "memory-fabric-foreman"])
    text = capsys.readouterr().out
    assert code == 0
    assert "unit-test-token" not in text
    assert os.environ.get("DUCKBRAIN_FABRIC_API_KEY") is None
    assert len(providers) == 1
    provider = providers[0]
    assert provider.api_key_seen == "unit-test-token"
    assert provider.session_tags["project"] == "memory-fabric-foreman"
    assert provider.session_tags["grade"] == "declared"
    assert provider.profile == "coding"
    assert provider.config_root != str(probe.REPO_ROOT)

    payload = json.loads(text)
    assert set(payload) == {
        "status",
        "namespace",
        "session_id",
        "scoped",
        "grade",
        "mounted",
        "mounts",
        "prefetch_chars",
        "degraded_reason",
        "wire_client_reason",
        "detail",
    }
    assert payload["status"] == "ok"
    assert payload["namespace"] == "memory-fabric-foreman"
    assert payload["scoped"] is True
    assert payload["mounted"] == 1
    assert payload["prefetch_chars"] == len("real prefetched content")
    assert payload["detail"][0]["content_chars"] == payload["prefetch_chars"]
    assert no_network.hits == []


def test_explicit_token_file_flag_beats_environment_and_restores_old_key(
    tmp_path: Path, monkeypatch, capsys
):
    explicit = token_file(tmp_path, "explicit-token")
    install_provider(monkeypatch)
    monkeypatch.setenv(probe.TOKEN_FILE_ENV, str(tmp_path / "wrong.json"))
    monkeypatch.setenv("DUCKBRAIN_FABRIC_API_KEY", "previous-value")

    code = probe.main(
        [
            "probe_live_wire.py",
            f"--token-file={explicit}",
            "memory-fabric-foreman",
        ]
    )
    assert code == 0
    assert os.environ["DUCKBRAIN_FABRIC_API_KEY"] == "previous-value"
    assert "explicit-token" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "scoped,mounted,prefetch",
    [(False, 1, "content"), (True, 0, "content"), (True, 1, "")],
)
def test_non_green_wire_result_exits_one(
    scoped: bool,
    mounted: int,
    prefetch: str,
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    install_provider(monkeypatch, scoped=scoped, mounted=mounted, prefetch=prefetch)
    monkeypatch.setenv(probe.TOKEN_FILE_ENV, str(token_file(tmp_path)))
    code = probe.main(["probe_live_wire.py", "memory-fabric-foreman"])
    assert code == 1
    assert json.loads(capsys.readouterr().out)["status"] == "not_mounted"


def test_bootstrap_uses_supported_raw_note_and_no_secret_in_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, str, str, dict[str, object], str]] = []

    class FakeClient:
        def __init__(self, *, api_key: str):
            assert api_key == "unit-test-token"
            self._urlopen = lambda *args, **kwargs: None

        def _call(
            self,
            verb: str,
            method: str,
            url: str,
            body: dict[str, object],
            idempotency_key: str,
        ) -> dict[str, object]:
            calls.append((verb, method, url, body, idempotency_key))
            return {"record_id": body["id"], "receipt": {"status": "recorded"}}

    monkeypatch.setattr(probe, "FabricHttpClient", FakeClient)
    assert probe.bootstrap("memory-fabric-foreman", "unit-test-token") == {
        "record_id": "mfh009-mint-probe-lesson",
        "action": "created",
    }
    assert len(calls) == 1
    verb, method, url, body, idempotency_key = calls[0]
    assert (verb, method) == ("bootstrap", "POST")
    assert url == "http://127.0.0.1:3000/api/fabric/v1/records"
    assert body["project_ns"] == "memory-fabric-foreman"
    assert body["project"] == "memory-fabric-foreman"
    assert body["kind"] == "raw_note"
    assert body["source"] == "MFH-009"
    assert idempotency_key == body["id"] == "mfh009-mint-probe-lesson"
    assert "unit-test-token" not in json.dumps(body)


def test_bootstrap_option_receives_loaded_token(tmp_path: Path, monkeypatch, capsys):
    install_provider(monkeypatch)
    monkeypatch.setenv(probe.TOKEN_FILE_ENV, str(token_file(tmp_path)))
    calls: list[tuple[str, str]] = []

    def fake_bootstrap(namespace, token):
        calls.append((namespace, token))
        return {"record_id": "example", "action": "unchanged"}

    monkeypatch.setattr(probe, "bootstrap", fake_bootstrap)
    code = probe.main(["probe_live_wire.py", "--bootstrap", "memory-fabric-foreman"])
    assert code == 0
    assert calls == [("memory-fabric-foreman", "unit-test-token")]
    captured = capsys.readouterr()
    assert "unit-test-token" not in captured.out + captured.err
    assert json.loads(captured.out)["bootstrap"] == {
        "record_id": "example",
        "action": "unchanged",
    }


@pytest.mark.parametrize(
    "replayed,receipt_status,action",
    [
        (False, "recorded", "created"),
        (True, "recorded", "unchanged"),
        (True, "duplicate", "unchanged"),
    ],
)
def test_bootstrap_reports_wire_replay_header(
    monkeypatch, no_network, replayed, receipt_status, action
):
    import memory_fabric.client as client

    class Response:
        headers = {"Idempotent-Replayed": "true"} if replayed else {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def getcode(self):
            return 201

        def read(self):
            return json.dumps(
                {
                    "record_id": "mfh009-mint-probe-lesson",
                    "receipt": {"status": receipt_status},
                }
            ).encode()

    monkeypatch.setattr(client, "_wire_urlopen", lambda request, timeout: Response())
    result = probe.bootstrap("example", "unit-test-token")
    assert result == {"record_id": "mfh009-mint-probe-lesson", "action": action}
    assert no_network.hits == []


def test_bootstrap_rejects_ambiguous_duplicate(monkeypatch):
    class FakeClient:
        def __init__(self, *, api_key):
            self._urlopen = lambda *args, **kwargs: None

        def _call(self, *args):
            return {
                "record_id": "mfh009-mint-probe-lesson",
                "receipt": {"status": "duplicate"},
            }

    monkeypatch.setattr(probe, "FabricHttpClient", FakeClient)
    with pytest.raises(ValueError, match="write action unknown"):
        probe.bootstrap("example", "unit-test-token")


def test_bootstrap_result_survives_empty_mount(tmp_path, monkeypatch, capsys):
    install_provider(monkeypatch, mounted=0, prefetch="")
    monkeypatch.setenv(probe.TOKEN_FILE_ENV, str(token_file(tmp_path)))
    monkeypatch.setattr(
        probe,
        "bootstrap",
        lambda *_: {"record_id": "mfh009-mint-probe-lesson", "action": "created"},
    )
    assert probe.main(["probe", "--bootstrap", "example"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "not_mounted"
    assert payload["bootstrap"]["action"] == "created"
