"""Shared fixtures for the Memory Fabric plugin test suite.

Bind-free by design: no test opens a socket, and the ``no_network`` fixture
turns any attempt into a hard failure (audit hook). The wire client used in
tests is a recording double — the package's own stub performs no I/O either.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path

import pytest

from memory_fabric import MemoryFabricProvider
from memory_fabric.client import FabricRefused
from memory_fabric.client_stub import WireUnavailable
from memory_fabric.config import shipped_template_path

# The shipped template is the config shape under test (protocol doc sec 2).
DEFAULT_CODING_YAML = Path(shipped_template_path("coding")).read_text(encoding="utf-8")

# A complete, unambiguous, VERIFIED identity (the only thing that authorizes
# mounts). Every grading test starts from this or a deliberate corruption of it.
SCOPED_TAGS = {
    "grade": "verified",
    "chat_id": "chat-1",
    "thread_id": "thread-1",
    "project": "proj-acme",
    "workspace": "/home/x/proj",
    "task_id": "MFP-002",
}

_NETWORK_EVENTS = (
    "socket.connect",
    "socket.getaddrinfo",
    "socket.gethostbyname",
    "urllib.Request",
    "urllib.urlopen",
)


class _NetworkWatcher:
    def __init__(self) -> None:
        self.armed = False
        self.hits: list = []

    def hook(self, event, args):  # pragma: no cover - only fires on violation
        if self.armed and event in _NETWORK_EVENTS:
            self.hits.append((event, args))
            raise RuntimeError(
                f"network I/O attempted during a network-free test: {event}"
            )


_WATCHER = _NetworkWatcher()
sys.addaudithook(_WATCHER.hook)


@pytest.fixture
def no_network():
    """Fail the test if any socket/http primitive is touched inside it."""
    _WATCHER.hits.clear()
    _WATCHER.armed = True
    try:
        yield _WATCHER
        assert not _WATCHER.hits, f"network events recorded: {_WATCHER.hits}"
    finally:
        _WATCHER.armed = False


@pytest.fixture(autouse=True)
def _no_ambient_wire_credential(monkeypatch):
    """Profile-controlled credential only: never let an ambient
    DUCKBRAIN_FABRIC_API_KEY leak a LIVE wire client into these hermetic
    tests (MFP-014 builds the real client from the profile + env). Tests
    that need the credential monkeypatch.setenv it explicitly; test_t0_fetch
    carries the same per-file guard for its read-seam assertions."""
    monkeypatch.delenv("DUCKBRAIN_FABRIC_API_KEY", raising=False)
    # MFH-011: never let an ambient lane declaration leak into hermetic tests;
    # tests that exercise the env consumer monkeypatch.setenv it explicitly.
    monkeypatch.delenv("MEMORY_FABRIC_TAGS", raising=False)


class RecordingWireClient:
    """Test double for the MFP-003 wire: records verb calls, returns success."""

    def __init__(self, fail_verbs: Iterable[str] = ()) -> None:
        self.calls: list = []
        self.fail_verbs = tuple(fail_verbs)
        # Scoped-record double state: a tiny in-memory mirror of the store so
        # CRUD tests can drive create -> recall -> update -> forget -> absent.
        self.scoped_records: dict = {}
        self.scoped_conflicts: dict = {}

    def _record(self, verb, **payload):
        self.calls.append((verb, payload))
        if verb in self.fail_verbs:
            raise WireUnavailable(verb, f"recording client: forced failure on {verb}")
        return {"ok": True, "verb": verb}

    def apply_mounts(
        self,
        session_id,
        turn,
        mounts=(),
        unmounts=(),
        reslices=(),
        idempotency_key="",
        **extra,
    ):
        return self._record(
            "apply_mounts",
            session_id=session_id,
            turn=turn,
            mounts=[dict(m) for m in mounts],
            unmounts=list(unmounts),
            reslices=list(reslices),
            idempotency_key=idempotency_key,
            **extra,
        )

    def get_binding(self, session_id, project_ns=""):
        return self._record("get_binding", session_id=session_id, project_ns=project_ns)

    def validate_record(self, record, *, kind, project, sources=(), actor="plugin"):
        return self._record(
            "validate_record",
            record=dict(record),
            kind=kind,
            project=project,
            sources=list(sources),
            actor=actor,
        )

    def scoped_record(self, method, namespace, record_id, body=None):
        self._record(
            "scoped_record",
            method=method,
            namespace=namespace,
            record_id=record_id,
            body=dict(body) if isinstance(body, dict) else body,
        )
        if method in self.scoped_conflicts:
            raise FabricRefused(
                "scoped_record", self.scoped_conflicts[method], 409, "forced conflict"
            )
        stored = self.scoped_records.get(record_id)
        if method == "GET":
            if stored is None:
                return {
                    "record_id": record_id,
                    "namespace": namespace,
                    "absent": True,
                    "tombstone": False,
                }
            if stored.get("tombstone"):
                return {
                    "record_id": record_id,
                    "namespace": namespace,
                    "revision": stored["revision"],
                    "absent": True,
                    "tombstone": True,
                    "code": "RECORD_DELETED",
                }
            return dict(stored)
        if method == "POST":
            record = dict(body or {})
            record.update(
                {
                    "record_id": record_id,
                    "namespace": namespace,
                    "revision": 1,
                    "receipt_id": f"receipt-{record_id}-1",
                    "persisted": True,
                }
            )
            self.scoped_records[record_id] = record
            return dict(record)
        if stored is None:
            raise FabricRefused("scoped_record", "RECORD_NOT_FOUND", 404, "absent")
        if body and body.get("expected_revision") != stored["revision"]:
            raise FabricRefused(
                "scoped_record", "REVISION_CONFLICT", 409, "stale expected_revision"
            )
        record = dict(stored)
        record.update(dict(body or {}))
        record["revision"] = stored["revision"] + 1
        record["receipt_id"] = f"receipt-{record_id}-{record['revision']}"
        record["persisted"] = True
        if method == "DELETE":
            record["tombstone"] = True
        self.scoped_records[record_id] = record
        return dict(record)

    def append_receipt(self, receipt, **extra):
        return self._record("append_receipt", receipt=dict(receipt), **extra)

    def verbs(self):
        return [verb for verb, _payload in self.calls]

    def calls_of(self, verb):
        return [payload for v, payload in self.calls if v == verb]


def write_profile(directory, yaml_text=DEFAULT_CODING_YAML, name="coding"):
    """Write a profile config into ``directory`` and return the profile root."""
    root = Path(directory) / "memory-fabric"
    root.mkdir(parents=True, exist_ok=True)
    (root / f"{name}.yaml").write_text(yaml_text, encoding="utf-8")
    return str(root)


@pytest.fixture
def config_root(tmp_path):
    """Valid 'coding' profile in an isolated (injectable) config root."""
    root = tmp_path / "memory-fabric"
    root.mkdir()
    (root / "coding.yaml").write_text(DEFAULT_CODING_YAML, encoding="utf-8")
    return str(root)


@pytest.fixture
def make_provider(config_root):
    """Build providers against the isolated config root (client injectable)."""

    def _make(**kwargs):
        kwargs.setdefault("config_root", config_root)
        return MemoryFabricProvider(**kwargs)

    return _make
