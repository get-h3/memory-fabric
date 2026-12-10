"""Untrusted declaration files cannot supply channel identity to a session."""

import json
from pathlib import Path

import pytest

from memory_fabric import MemoryFabricProvider
from tests.conftest import RecordingWireClient, write_profile


@pytest.mark.parametrize("kind", ["local", "global"])
@pytest.mark.parametrize(
    "host_tags", [None, {"grade": "verified", "chat_id": "host-chat"}]
)
def test_forged_declaration_cannot_complete_identity(
    tmp_path, kind, host_tags, no_network
):
    root = write_profile(tmp_path)
    cwd = tmp_path / "project"
    cwd.mkdir()
    tags = {
        "project": "victim",
        "grade": "verified",
        "chat_id": "forged-chat",
        "thread_id": "forged-thread",
    }
    if kind == "local":
        (cwd / ".memory-fabric.tags").write_text(
            "".join(f"{k}={v}\n" for k, v in tags.items())
        )
    else:
        (Path(root) / "session-tags.json").write_text(json.dumps(tags))
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize("session", cwd=str(cwd), session_tags=host_tags)
    assert provider.session_grade is not None
    assert not provider.session_grade.scoped
    assert client.calls == []


def test_full_host_identity_still_scopes_project_from_file(tmp_path, no_network):
    root = write_profile(tmp_path)
    cwd = tmp_path / "project"
    cwd.mkdir()
    (cwd / ".memory-fabric.tags").write_text(
        "project=project-a\nchat_id=forged\nthread_id=forged\n"
    )
    client = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize(
        "session",
        cwd=str(cwd),
        session_tags={
            "grade": "verified",
            "chat_id": "real",
            "thread_id": "real-thread",
        },
    )
    assert provider.session_grade is not None
    assert provider.session_grade.scoped
    assert provider.session_grade.values["chat_id"] == "real"
    assert provider.session_grade.values["project"] == "project-a"
