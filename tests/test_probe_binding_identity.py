"""Hermetic contract tests for the MFH-006 live battery."""

import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/probe_binding_identity.py"


@pytest.mark.parametrize(
    ("broken", "expected"),
    [
        (None, 0),
        ("prepare", 1),
        ("fabric_refusal", 1),
        ("table_refusal", 1),
        ("table_positive", 1),
        ("fabric_wrong_code", 1),
        ("table_missing_code", 1),
    ],
)
def test_cli_contract(tmp_path, broken, expected):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            """Silence the server's stderr logging in the test."""

        def do_GET(self):
            requests.append(
                ("GET", self.path, None, self.headers.get("X-Fabric-Version"))
            )
            self.respond(200, {"project": "test-ns", "grade": "unknown"})

        def do_POST(self):
            self.handle_write()

        def do_PUT(self):
            self.handle_write()

        def handle_write(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert self.headers["x-api-key"] == "fixture-token"
            requests.append(
                (self.command, self.path, body, self.headers.get("X-Fabric-Version"))
            )
            if self.command == "POST":
                arm = "prepare" if "project" in body else "fabric_refusal"
            else:
                arm = "table_positive" if "project" in body else "table_refusal"
            if arm == "fabric_refusal" and broken == "fabric_wrong_code":
                status, payload = 422, {"code": "WRONG"}
            elif arm == "table_refusal" and broken == "table_missing_code":
                status, payload = 422, {}
            elif arm == broken:
                status, payload = (
                    (201, {}) if "refusal" in arm else (403, {"code": "FORBIDDEN"})
                )
            elif "refusal" in arm:
                status, payload = 422, {"code": "BINDING_IDENTITY_REQUIRED"}
            else:
                status, payload = 201, {"outcome": "inserted"}
            self.respond(status, payload)

        def respond(self, status, body):
            raw = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    token_file = tmp_path / "token.json"
    token_file.write_text(json.dumps({"token": "fixture-token"}))
    try:
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "test-ns",
                "--token-file",
                str(token_file),
                "--base-url",
                f"http://127.0.0.1:{server.server_port}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    assert proc.returncode == expected, proc.stderr
    result = json.loads(proc.stdout)
    assert result["passed"] is (expected == 0)
    assert "fixture-token" not in proc.stdout
    assert len(requests) == 5
    assert requests[0][1] == "/api/fabric/v1/binding?project_ns=test-ns"
    assert requests[0][3] == requests[1][3] == "1"
    assert requests[2][3] is None
    assert requests[2][2] == {"chat_id": "mfh006-lane", "session_id": "mfh006-untagged"}
    assert requests[3][1].endswith("/" + requests[3][2]["session_id"])
    assert requests[3][2]["grade"] == "unknown"
    assert result["arms"]["fabric_refusal"]["raw_body"]


def test_invalid_token_file_fails_without_secret(tmp_path):
    token = tmp_path / "token.json"
    token.write_text('{"not_token":"fixture-secret"}')
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "ns", "--token-file", str(token)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert json.loads(proc.stdout) == {"error": "invalid namespace or token file"}
    assert "fixture-secret" not in proc.stdout + proc.stderr
