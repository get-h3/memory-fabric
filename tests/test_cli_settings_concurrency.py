"""Concurrent-writer safety of the file-backed settings store (MFP-028).

Two ``hermes memory-fabric config set`` processes each run a read-merge-write
cycle on the SAME ``--config-root`` document. Before MFP-028 nothing serialized
those cycles: a writer that took its snapshot before another writer's
``os.replace`` landed overwrote the whole document with its stale copy and
silently dropped the other writer's key (last-write-wins). The contract pinned
here: concurrent writers MERGE into whatever is on disk, they never clobber.

* two sequential writers on one config root survive (the MFP-025 baseline —
  ``write`` already merges into the raw on-disk document);
* a writer holding a stale snapshot while another writer's FULL read-merge-write
  lands in the window must still lose no key — the RED proof, which failed on
  the pre-fix tree with ``base_url`` silently erased;
* two real ``config set``-shaped processes running concurrently on one config
  root must both land completely (the cross-process serialization proof).

Bind-free and secret-free: plain whitelisted keys, temporary roots only.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path

import memory_fabric.cli as cli

DRIVER = r"""
import json
import sys

from memory_fabric.cli import _FileSettings

root, prefix, count = sys.argv[1], sys.argv[2], int(sys.argv[3])
store = _FileSettings(root)
for i in range(count):
    store.write(prefix + str(i), {"who": prefix, "i": i})
"""


def _read_document(root: Path) -> dict:
    return json.loads((root / cli.FILE_SETTINGS_NAME).read_text(encoding="utf-8"))


def test_two_sequential_writers_on_one_config_root_both_survive(tmp_path):
    """Baseline (MFP-025): sequential writes merge into the raw document."""
    root = tmp_path / "profiles"
    root.mkdir()
    first = cli._FileSettings(str(root))
    second = cli._FileSettings(str(root))

    first.write("base_url", "http://duckbrain:3000")
    second.write("enabled", False)

    assert _read_document(root) == {
        "base_url": "http://duckbrain:3000",
        "enabled": False,
    }


def test_concurrent_writer_through_a_stale_snapshot_does_not_clobber(tmp_path):
    """RED proof (MFP-028): the snapshot->replace window must not erase a key.

    writer_b takes its snapshot of the document; while it holds that stale
    snapshot, writer A's FULL read-merge-write lands (exactly how the OS
    interleaves two concurrent ``config set`` processes). writer_b then
    replaces the whole document from its snapshot. On the pre-fix tree that
    replace erased ``base_url``; on the serialized store writer A blocks on
    the write lock, finishes after writer_b, and its merge lands intact.
    """
    root = tmp_path / "profiles"
    root.mkdir()
    writer_a = cli._FileSettings(str(root))
    writer_b = cli._FileSettings(str(root))
    writer_a.write("enabled", False)  # the base document both writers saw

    interloper = threading.Thread(
        target=writer_a.write, args=("base_url", "http://duckbrain:3000")
    )
    real_read_raw = writer_b._read_raw

    def snapshot_then_interleave():
        data = real_read_raw()
        # writer_b now holds the same stale snapshot two processes would hold.
        # Unserialized: the interloper's whole write completes right here, and
        # writer_b's later replace drops its key. Serialized: the interloper
        # blocks on the write lock, the join times out, and it finishes right
        # after writer_b releases — its key merges into writer_b's result.
        interloper.start()
        interloper.join(timeout=5.0)
        return data

    writer_b._read_raw = snapshot_then_interleave
    try:
        writer_b.write("profile", "coding")
    finally:
        writer_b._read_raw = real_read_raw
        interloper.join(timeout=10.0)

    assert not interloper.is_alive(), "concurrent writer never finished"
    assert _read_document(root) == {
        "enabled": False,
        "base_url": "http://duckbrain:3000",
        "profile": "coding",
    }


def test_two_real_config_set_processes_never_drop_each_others_keys(tmp_path):
    """Cross-process proof: two concurrent processes both land completely.

    Each process writes a disjoint key set through the real ``_FileSettings``
    store (the same store ``config set`` uses under ``--config-root``), plus a
    hand-added non-whitelisted entry pre-seeded in the document (MFP-025).
    Before the serialization fix this raced; with the write lock the cycles
    serialize and every key lands, whatever the interleaving.
    """
    root = tmp_path / "profiles"
    root.mkdir()
    (root / cli.FILE_SETTINGS_NAME).write_text(
        json.dumps({"hand_added_note": "keep me", "enabled": True}),
        encoding="utf-8",
    )
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", DRIVER, str(root), prefix, "8"],
            cwd=Path(__file__).resolve().parent.parent,
        )
        for prefix in ("proc-a-", "proc-b-")
    ]
    for process in processes:
        assert process.wait(timeout=60) == 0

    landed = _read_document(root)
    assert landed["hand_added_note"] == "keep me"
    assert landed["enabled"] is True
    for prefix in ("proc-a-", "proc-b-"):
        for i in range(8):
            assert landed[prefix + str(i)] == {"who": prefix, "i": i}
