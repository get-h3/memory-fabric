"""Pin the documented, non-chat entry point to a real nonce-producing process."""

import argparse
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys

import pytest

from memory_fabric import cli


ROOT = Path(__file__).resolve().parents[1]
TAGS = {"project": "memory-fabric", "mode": "foreman"}


def _assert_nonce(payload, root):
    assert payload["status"] == "ok"
    assert payload["tags"] == TAGS
    assert payload["nonce"]
    pending = root / "pending-tags" / (payload["nonce"] + ".json")
    assert pending.is_file()
    assert stat.S_IMODE(pending.stat().st_mode) == 0o600
    assert json.loads(pending.read_text())["tags"] == TAGS


@pytest.mark.parametrize("explicit_root", [False, True])
def test_readme_tag_command_executes_without_chat(tmp_path, explicit_root):
    readme = (ROOT / "README.md").read_text()
    if explicit_root:
        command = readme.split("use `", 1)[1].split("`", 1)[0]
        argv = shlex.split(command)
        argv[argv.index("DIR")] = str(tmp_path)
    else:
        lines = [
            line.strip().split("   #", 1)[0]
            for line in readme.splitlines()
            if line.strip().startswith("python -m memory_fabric.cli --memory-tags ")
        ]
        assert len(lines) == 1
        argv = shlex.split(lines[0])
    assert argv[:3] == ["python", "-m", "memory_fabric.cli"]
    argv[0] = sys.executable
    env = os.environ.copy()
    env["MEMORY_FABRIC_CONFIG_ROOT"] = str(tmp_path)
    env["PYTHONPATH"] = str(ROOT)
    proc = subprocess.run(
        argv, cwd=ROOT, env=env, capture_output=True, text=True, timeout=20
    )
    assert proc.returncode == 0, proc.stderr
    assert "Available Tools" not in proc.stdout
    _assert_nonce(json.loads(proc.stdout), tmp_path)


def test_plugin_parser_status_form_keeps_nonce(tmp_path, capsys):
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    cli.register_cli(subparsers.add_parser("memory-fabric"))
    args = parser.parse_args(
        [
            "memory-fabric",
            "--config-root",
            str(tmp_path),
            "--memory-tags",
            "project=memory-fabric,mode=foreman",
            "status",
        ]
    )
    assert args.func(args) == 0
    _assert_nonce(json.loads(capsys.readouterr().out), tmp_path)
