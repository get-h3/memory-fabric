"""MFP-005 foreman integration seam: source=file layers are loaded by location
and served from their character window through prefetch.

The worker-owned module (``memory_fabric/file_slices.py``) proves the loader;
this suite proves the CONTROLLER calls it for a configured FILE layer, keeps
only the resolved location + window in memory, and never writes anywhere.
"""

from __future__ import annotations

import json

from memory_fabric import MemoryFabricProvider
from memory_fabric.controller import MountEntry

from tests.conftest import (
    DEFAULT_CODING_YAML,
    RecordingWireClient,
    SCOPED_TAGS,
    write_profile,
)


def _t0_file_profile() -> str:
    """The shipped template with the FILE layer firing at T0 (project_load)."""
    return DEFAULT_CODING_YAML.replace(
        "on-mention: {on: path_or_mention_hit, take: whole}",
        "on-mention: {on: project_load, take: whole}",
    )


def _provider(tmp_path, client=None):
    root = write_profile(tmp_path, _t0_file_profile())
    client = client if client is not None else RecordingWireClient()
    provider = MemoryFabricProvider(config_root=root, client=client)
    provider.initialize(
        "sess-file", session_tags={**SCOPED_TAGS, "workspace": str(tmp_path)}
    )
    return provider, client


def test_t0_file_layer_is_loaded_by_location_and_served_with_its_window(tmp_path):
    memory = tmp_path / "MEMORY.md"
    memory.write_text("line-1\nline-2\nline-3\n", encoding="utf-8")
    provider, _client = _provider(tmp_path)

    entry = next(m for m in provider.mount_entries if m.layer_id == "L-file")
    assert entry.status == "applied"
    assert entry.content == "line-1\nline-2\nline-3\n"
    assert entry.location == str(memory.resolve())
    assert entry.window == (0, len(entry.content))
    assert isinstance(entry, MountEntry)

    view = entry.view()
    assert view["location"] == str(memory.resolve())
    assert view["window"] == [0, len(entry.content)]

    pack = provider.prefetch("q")
    assert "file://{workspace}/MEMORY.md" not in pack  # uri resolved, never guessed
    assert str(memory.resolve()) in pack
    assert "(window 0:" in pack
    assert "line-1" in pack


def test_missing_file_is_surfaced_and_leaves_the_turn_deterministic(tmp_path):
    provider, _client = _provider(tmp_path)  # MEMORY.md was never written

    entry = next(m for m in provider.mount_entries if m.layer_id == "L-file")
    assert entry.status == "applied"  # the mount row exists server-side
    assert entry.content == ""
    assert "file slice unavailable" in entry.detail
    # no user-visible error and nothing invented into the pack
    assert provider.prefetch("q") == ""
    status = json.loads(provider.handle_tool_call("fabric_status"))
    assert status["ok"] is True


def test_manual_file_mount_loads_through_the_same_seam(tmp_path):
    notes = tmp_path / "NOTES.md"
    notes.write_text("manual note", encoding="utf-8")
    provider, _client = _provider(tmp_path)

    result = json.loads(
        provider.handle_tool_call(
            "fabric_mount",
            {"uri": f"file://{notes}", "layer_id": "L-file"},
        )
    )

    assert result["status"] == "ok"
    assert result["mount"]["location"] == str(notes.resolve())
    assert result["mount"]["window"] == [0, len("manual note")]
    entry = next(m for m in provider.mount_entries if m.uri == f"file://{notes}")
    assert entry.content == "manual note"


def test_reslice_of_a_file_layer_reloads_and_serves_the_new_window(tmp_path):
    memory = tmp_path / "MEMORY.md"
    memory.write_text("head-content\n" + "tail-content\n", encoding="utf-8")
    provider, _client = _provider(tmp_path)
    entry = next(m for m in provider.mount_entries if m.layer_id == "L-file")
    assert entry.content  # T0 loaded it

    result = provider.reslice(entry.uri, "tail")

    assert result["status"] == "ok"
    assert result["mount"]["location"] == str(memory.resolve())
    assert result["mount"]["window"] == [0, len(memory.read_text(encoding="utf-8"))]
    live = next(
        m
        for m in provider.mount_entries
        if m.uri == entry.uri and m.status == "applied"
    )
    assert live.slice_name == "tail"
    assert live.content == memory.read_text(encoding="utf-8")
    assert live.location == str(memory.resolve())
    assert live.window == (0, len(live.content))
    pack = provider.prefetch("q")
    assert str(memory.resolve()) in pack
    assert "tail-content" in pack
