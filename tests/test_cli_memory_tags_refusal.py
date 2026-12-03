"""MFP-036 — a malformed ``--memory-tags`` entry must be ONE JSON refusal, never a traceback.

The regression this pins: ``_dispatch`` short-circuited into ``_cmd_tag_arrival`` BEFORE the
``try/except CliRefusal`` handler, so a USAGE refusal escaped ``main`` as a raw Python
traceback with exit 1 (and printed an internal module path). The four forms below are the
ones a user actually types, through both the subcommand and the bare launcher shape.
"""

import io
import json

import pytest

from memory_fabric import cli
from memory_fabric.tag_arrival import PENDING_SUBDIR


def _run(argv):
    out = io.StringIO()
    code = cli.main(argv, out)
    return code, out.getvalue()


def _pending_files(config_root):
    pending = config_root / PENDING_SUBDIR
    if not pending.is_dir():
        return []
    return sorted(p.name for p in pending.iterdir())


@pytest.mark.parametrize("bad", ["project", "=x"])
@pytest.mark.parametrize("tail", [["status"], []])
def test_malformed_tag_is_exactly_one_json_usage_refusal(tmp_path, bad, tail):
    """AC1/AC2/AC4: one JSON object, code USAGE, exit 2, no traceback, no pending file."""
    code, text = _run(["--config-root", str(tmp_path), "--memory-tags", bad, *tail])

    assert code == 2
    assert "Traceback" not in text
    assert "memory_fabric/cli.py" not in text and '.py", line' not in text

    payload = json.loads(text)  # a traceback or a second object would break this
    assert payload["status"] == "error"
    assert payload["ok"] is False
    assert payload["code"] == "USAGE"
    assert payload["reason"].startswith("bad tag entry")

    # AC1: a refused entry must not leave declaration material behind.
    assert _pending_files(tmp_path) == []


def test_happy_path_still_prints_nonce_json(tmp_path):
    """AC3: valid entries keep the nonce JSON and exit 0."""
    code, text = _run(
        [
            "--config-root",
            str(tmp_path),
            "--memory-tags",
            "project=memory-fabric,mode=foreman,grade=declared",
            "status",
        ]
    )

    assert code == 0
    payload = json.loads(text)
    assert payload["status"] == "ok"
    assert payload["ok"] is True
    assert len(payload["nonce"]) == 32
    assert payload["tags"] == {
        "project": "memory-fabric",
        "mode": "foreman",
        "grade": "declared",
    }
    assert _pending_files(tmp_path) == [f"{payload['nonce']}.json"]


def test_bare_launcher_form_matches_the_subcommand_form(tmp_path):
    """AC2/AC4: ``hermes memory-fabric --memory-tags K=V`` must behave like the subcommand form."""
    bare_code, bare_text = _run(
        [
            "--config-root",
            str(tmp_path),
            "--memory-tags",
            "project=memory-fabric,mode=foreman",
        ]
    )
    sub_code, sub_text = _run(
        [
            "--config-root",
            str(tmp_path),
            "--memory-tags",
            "project=memory-fabric,mode=foreman",
            "status",
        ]
    )

    assert bare_code == sub_code == 0
    bare, sub = json.loads(bare_text), json.loads(sub_text)
    assert bare["tags"] == sub["tags"]
    assert bare["status"] == sub["status"] == "ok"
    # both forms materialise a nonce, so both are consumable declarations
    assert bare["nonce"] and sub["nonce"]
    assert bare["nonce"] != sub["nonce"]


def test_malformed_bare_form_refuses_without_writing_pending_material(tmp_path):
    """AC4: the bare form refuses too — it must never fall through to a gateway call."""
    code, text = _run(["--config-root", str(tmp_path), "--memory-tags", "=x"])

    assert code == 2
    payload = json.loads(text)
    assert payload["code"] == "USAGE"
    assert "session.create" not in text
    assert _pending_files(tmp_path) == []
