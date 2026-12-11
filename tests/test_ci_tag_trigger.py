"""The release tag must trigger the same CI workflow as main."""

from fnmatch import fnmatchcase
from pathlib import Path

import yaml


def test_release_tag_triggers_ci():
    workflow = Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml"
    data = yaml.safe_load(workflow.read_text(encoding="utf-8"))
    triggers = data["on"]
    assert triggers["push"]["branches"] == ["main"]
    assert any(fnmatchcase("v0.1.0", pattern) for pattern in triggers["push"]["tags"])
    assert "pull_request" in triggers
    assert "workflow_dispatch" in triggers
