"""MFP-059 — the pilot battery must delete the control rows it creates.

The MFP-048 audit grepped 54 pilot-labelled lines out of one namespace
(`GET /api/memories?namespace=chd-foreman&limit=200`): every battery run left
one append-only memory ROW per CRUD revision behind, because the fabric
`DELETE /scoped-records/<id>` only tombstones the RECORD (the AC5 leg already
did that) and never removes the rows the grep sees.

These tests pin the cleanup helper against a fake row client — no socket, no
daemon (``tests/conftest.py`` arms a network audit hook for that):

  * it deletes EXACTLY the rows of the record ids it is handed,
  * it reports a record it was NOT told about as residual instead of eating it,
  * a failed delete and a still-readable row are both reported, and never
    rounded up into a green result,
  * non-pilot scoped rows are never residuals and never targeted.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Iterable
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "pilot_rollout.py"
NS = "chd-foreman"


@pytest.fixture(scope="module")
def pilot():
    """Load scripts/pilot_rollout.py by path (scripts/ is not a package)."""
    spec = importlib.util.spec_from_file_location("mfp059_pilot_rollout", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class FakeRowClient:
    """In-memory mirror of the ``/api/memories`` row surface.

    Rows carry the two fields the helper reads: the row ``id`` (uuid) it
    deletes by, and the ``key`` the prefix filter matches. A delete removes the
    row, exactly like duckbrain's tombstone makes the newest row per id a
    tombstone that listings drop.
    """

    def __init__(
        self,
        rows: Iterable[dict],
        fail_delete: Iterable[str] = (),
        stick_read: Iterable[str] = (),
    ) -> None:
        self.rows = [dict(r) for r in rows]
        self.fail_delete = set(fail_delete)
        self.stick_read = set(stick_read)
        self.list_calls: list[tuple[str, str]] = []
        self.deleted: list[str] = []
        self.reads: list[str] = []

    def list_rows(self, namespace, prefix, limit=1000):
        self.list_calls.append((namespace, prefix))
        return [dict(r) for r in self.rows if str(r["key"]).startswith(prefix)]

    def delete_row(self, namespace, row_id):
        self.deleted.append(row_id)
        if row_id in self.fail_delete:
            return 500
        before = len(self.rows)
        self.rows = [r for r in self.rows if r["id"] != row_id]
        return 204 if len(self.rows) < before else 404

    def read_row(self, namespace, row_id):
        self.reads.append(row_id)
        if row_id in self.stick_read:
            return 200
        return 200 if any(r["id"] == row_id for r in self.rows) else 404


def _row(row_id: str, record_id: str) -> dict:
    return {"id": row_id, "key": f"/fabric/scoped/{record_id}", "action": "add"}


# ---------------------------------------------------------------------------
# exactly what was handed in, and nothing else
# ---------------------------------------------------------------------------


def test_deletes_exactly_the_given_ids_and_reports_the_rest_as_residual(pilot):
    client = FakeRowClient(
        [
            _row("a1", "mfp047-crud-chd-1"),
            _row("a2", "mfp047-crud-chd-1"),
            _row("a3", "mfp047-crud-chd-1"),
            _row("b1", "mfp047-crud-chd-2"),
            {"id": "c1", "key": "/projects/chd/board", "action": "add"},
        ]
    )

    block = pilot.cleanup_created_rows(client, NS, ["mfp047-crud-chd-1"])

    # Exactly the three rows of the record we were told we created.
    assert client.deleted == ["a1", "a2", "a3"]
    assert block["records"] == ["mfp047-crud-chd-1"]
    assert block["rows_seen"] == 3
    assert block["attempted"] == 3
    assert block["deleted"] == 3
    assert block["absent_after"] == 3
    assert block["failed"] == []

    # The OTHER pilot record was never targeted, is still there, and is
    # reported — a cleanup that silently ate it would be the same defect.
    assert any(r["id"] == "b1" for r in client.rows)
    assert block["residual_ids"] == ["mfp047-crud-chd-2"]
    assert block["ok"] is False

    # The product row is neither targeted nor a residual.
    assert "c1" in {r["id"] for r in client.rows}
    assert "/projects/chd/board" not in str(block["residual_ids"])


def test_a_second_pass_over_the_remaining_id_clears_the_namespace(pilot):
    client = FakeRowClient(
        [
            _row("a1", "mfp047-crud-chd-1"),
            _row("b1", "mfp047-crud-chd-2"),
            _row("b2", "mfp047-crud-chd-2"),
        ]
    )
    first = pilot.cleanup_created_rows(client, NS, ["mfp047-crud-chd-1"])
    assert first["residual_ids"] == ["mfp047-crud-chd-2"]

    second = pilot.cleanup_created_rows(client, NS, ["mfp047-crud-chd-2"])
    assert second["attempted"] == 2 and second["deleted"] == 2
    assert second["residual_ids"] == []
    assert second["ok"] is True


# ---------------------------------------------------------------------------
# a cleanup that did not work is never reported as working
# ---------------------------------------------------------------------------


def test_failed_delete_is_reported_and_stays_residual(pilot):
    client = FakeRowClient(
        [_row("a1", "mfp047-crud-chd-1"), _row("a2", "mfp047-crud-chd-1")],
        fail_delete={"a2"},
    )
    block = pilot.cleanup_created_rows(client, NS, ["mfp047-crud-chd-1"])

    assert block["attempted"] == 2
    assert block["deleted"] == 1
    # One row refused the delete AND is still readable: both facts are reported.
    assert [(f["kind"], f.get("row_id")) for f in block["failed"]] == [
        ("delete", "a2"),
        ("read-after", "a2"),
    ]
    assert block["failed"][0]["status"] == 500
    # The row that survived is still listed, so it is honestly a residual.
    assert block["residual_ids"] == ["mfp047-crud-chd-1"]
    assert block["ok"] is False


def test_still_readable_row_fails_absence_proof(pilot):
    """204 on delete is not absence: the row itself must read 404 afterwards."""
    client = FakeRowClient([_row("a1", "mfp047-crud-chd-1")], stick_read={"a1"})
    block = pilot.cleanup_created_rows(client, NS, ["mfp047-crud-chd-1"])

    assert block["deleted"] == 1
    assert block["absent_after"] == 0
    assert [f["kind"] for f in block["failed"]] == ["read-after"]
    assert block["ok"] is False


# ---------------------------------------------------------------------------
# the selection rule and the residue definition
# ---------------------------------------------------------------------------


def test_residue_scan_only_counts_pilot_prefixed_records(pilot):
    client = FakeRowClient(
        [
            _row("x1", "release-007-control"),
            _row("x2", "mfp055-overcap-wire-20261206t120000z"),
            {"id": "x3", "key": "/projects/acme/prd", "action": "add"},
        ]
    )
    block = pilot.cleanup_created_rows(client, NS, [])

    assert block["attempted"] == 0 and block["deleted"] == 0
    assert block["residual_ids"] == ["mfp055-overcap-wire-20261206t120000z"]
    assert block["ok"] is False


def test_clean_record_with_no_rows_does_not_fail(pilot):
    """A refused write leaves no row; cleaning its id must not invent a failure."""
    client = FakeRowClient([{"id": "p1", "key": "/projects/acme/prd", "action": "add"}])
    block = pilot.cleanup_created_rows(client, NS, ["mfp047-crud-chd-1"])

    assert block["attempted"] == 0
    assert block["deleted"] == 0
    assert block["failed"] == []
    assert block["residual_ids"] == []
    assert block["ok"] is True


def test_scoped_record_id_strips_only_the_scoped_prefix(pilot):
    assert (
        pilot.scoped_record_id("/fabric/scoped/mfp047-crud-chd-1")
        == "mfp047-crud-chd-1"
    )
    assert pilot.scoped_record_id("/projects/acme/prd") == ""
    assert pilot.scoped_record_id("/fabric/scoped/") == ""


def test_target_ids_include_only_arms_that_persisted(pilot):
    refused = {
        "refusal": {
            "server": {"record_id": "mfp055-a", "persisted": False, "refused": True},
            "plugin": {"record_id": "derived-b", "persisted": False, "refused": True},
        }
    }
    assert pilot.cleanup_target_ids("mfp047-crud-chd-1", refused) == [
        "mfp047-crud-chd-1"
    ]

    persisted = {
        "refusal": {
            "server": {"record_id": "mfp055-a", "persisted": True, "refused": False},
            "plugin": {"record_id": "derived-b", "persisted": True, "refused": False},
        }
    }
    # Every id a leg actually wrote is cleaned, in a stable order, once each.
    assert pilot.cleanup_target_ids("mfp047-crud-chd-1", persisted) == [
        "mfp047-crud-chd-1",
        "mfp055-a",
        "derived-b",
    ]
    assert pilot.cleanup_target_ids(
        "same", {"refusal": {"server": {"record_id": "same", "persisted": True}}}
    ) == ["same"]
    assert pilot.cleanup_target_ids("mfp047-crud-chd-1", None) == ["mfp047-crud-chd-1"]
