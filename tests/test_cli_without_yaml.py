"""The plain-shell CLI explains how to recover without its optional parser."""

import json
import shutil
import subprocess
import sys
from pathlib import Path


def test_status_without_yaml_names_remediation(tmp_path):
    root = Path(__file__).resolve().parent.parent
    shutil.copy(root / "memory_fabric/defaults/coding.yaml", tmp_path / "coding.yaml")
    # -S excludes site-packages, including PyYAML, even in the developer venv.
    harness = (
        "import importlib.util, runpy, sys; "
        "assert importlib.util.find_spec('yaml') is None; "
        "sys.argv = ['memory_fabric.cli', '--config-root', sys.argv[1], 'status']; "
        "runpy.run_module('memory_fabric.cli', run_name='__main__')"
    )
    result = subprocess.run(
        [sys.executable, "-S", "-c", harness, str(tmp_path)],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    assert payload["available"] is False
    assert "pip install pyyaml" in payload["unavailable_reason"]
