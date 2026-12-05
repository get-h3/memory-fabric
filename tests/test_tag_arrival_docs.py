"""MFP-050: the documented Layer D example must produce a SCOPED session.

The docs are the setup surface for users. `docs/tag-arrival.md` Layer D showed
`session_tags={"project": ..., "grade": "declared"}` with no chat identity, which
`grade_session_tags` grades UNSCOPED (fail-closed) — zero mounts, every write
quarantined. This test derives the required key set from the code behaviour
rather than a literal list, so requirement drift fails the suite.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from memory_fabric.controller import grade_session_tags

DOCS = Path(__file__).resolve().parent.parent / "docs"
TAG_ARRIVAL = DOCS / "tag-arrival.md"
PROFILES = DOCS / "profiles.md"


def _layer_d_tag_block() -> str:
    """Return the python fenced block of the Layer D section."""
    text = TAG_ARRIVAL.read_text(encoding="utf-8")
    match = re.search(r"^## Layer D\b.*?(?=^## )", text, re.S | re.M)
    assert match, "docs/tag-arrival.md no longer has a Layer D section"
    section = match.group(0)
    fence = re.search(r"```python\n(.*?)```", section, re.S)
    assert fence, "Layer D section no longer carries a python example"
    return fence.group(1)


def _documented_tags() -> dict[str, str]:
    """Parse the session_tags mapping out of the Layer D example."""
    block = _layer_d_tag_block()
    mapping = re.search(r"session_tags\s*=\s*\{(.*?)\}", block, re.S)
    assert mapping, "Layer D example no longer passes a session_tags mapping"
    pairs = re.findall(r'"([A-Za-z_][A-Za-z0-9_]*)"\s*:\s*"([^"]*)"', mapping.group(1))
    assert pairs, "Layer D session_tags mapping has no literal key/value pairs"
    return {key: value for key, value in pairs}


def test_layer_d_example_keys_are_the_full_scoped_set() -> None:
    tags = _documented_tags()
    for key in ("project", "grade", "chat_id", "thread_id"):
        assert key in tags, f"Layer D example omits the required tag {key!r}"
    assert tags["grade"] in ("declared", "verified")


def test_layer_d_example_grades_scoped_through_the_real_grader() -> None:
    """Behavioural RED/GREEN arm: the doc's own tags must grade scoped."""
    grade = grade_session_tags(_documented_tags())
    assert grade.scoped is True, (
        "following docs/tag-arrival.md Layer D verbatim grades the session "
        f"UNSCOPED ({grade.reason}); the example must carry the full scoped tag set"
    )
    for key in ("project", "grade", "chat_id", "thread_id"):
        assert grade.values.get(key), f"graded tag set lost {key!r}"


def test_profiles_live_smoke_step_names_the_identity_pair() -> None:
    text = PROFILES.read_text(encoding="utf-8")
    match = re.search(r"^## Live smoke\b.*", text, re.S | re.M)
    assert match, "docs/profiles.md no longer has a Live smoke section"
    section = match.group(0)
    assert "chat_id" in section and "thread_id" in section, (
        "docs/profiles.md Live smoke must name chat_id and thread_id so the "
        "documented run grades scoped=true"
    )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
