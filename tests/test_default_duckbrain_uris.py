"""Bundled DuckBrain URIs must be consumable by the real read client."""

from pathlib import Path

import pytest
import yaml

from memory_fabric.client import parse_duckbrain_read_uri

DEFAULTS = Path(__file__).resolve().parents[1] / "memory_fabric" / "defaults"


@pytest.mark.parametrize("path", sorted(DEFAULTS.glob("*.yaml")), ids=lambda p: p.stem)
def test_default_duckbrain_uris_are_accepted(path):
    profile = yaml.safe_load(path.read_text(encoding="utf-8"))
    uris = [
        layer["uri"]
        for layer in profile["layers"]
        if layer.get("uri", "").startswith("duckbrain://")
    ]
    assert uris, f"{path.name} has no DuckBrain URI"
    for uri in uris:
        assert parse_duckbrain_read_uri(uri.replace("{project}", "fabric-pilot")) == (
            "fabric-pilot",
            "*",
        )
