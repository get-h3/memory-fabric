"""Pin the current scheduler-to-provider boundary without inventing identity."""

from memory_fabric import MemoryFabricProvider
from tests.conftest import RecordingWireClient, write_profile


def test_scheduler_wire_shape_is_not_a_trusted_lane_identity(tmp_path, no_network):
    root = write_profile(tmp_path)
    workdir = tmp_path / "lane"
    workdir.mkdir()
    # Exact output of scheduler laneDeclarationContent(project, tickID).
    (workdir / ".memory-fabric.tags").write_text(
        "project=lane-a\nmode=lane\ngrade=declared\nnonce=tick-123\n"
    )
    wire = RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=wire)
    provider.initialize("scheduler-session", cwd=str(workdir))
    assert provider.session_grade is not None
    assert not provider.session_grade.scoped
    assert "chat_id" in provider.session_grade.reason
    assert "thread_id" in provider.session_grade.reason
    assert wire.calls == []
