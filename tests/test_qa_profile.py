import json
import os
import shutil
import subprocess
from pathlib import Path


def test_profile_passes_environment_and_records_candidate_on_failure(tmp_path):
    root = tmp_path / "checkout"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    shutil.copy(
        Path(__file__).parents[1] / "scripts/qa_profile_memory_fabric.sh", scripts
    )
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "--allow-empty",
            "-qm",
            "candidate",
        ],
        check=True,
    )
    sha = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    home = tmp_path / "home"
    harness = home / ".hermes/scripts/bunker-qa.sh"
    harness.parent.mkdir(parents=True)
    harness.write_text(
        'printf "%s\\n" "$*" "$BUNKER_QA_SERVER" "$BUNKER_QA_INSTALL_CMD" "$BUNKER_QA_NATIVE_CMD" > "$HOME/args"\n'
        'printf \'{"cell":"run_battery","status":"FAIL"}\\n\' > "$BUNKER_QA_EVIDENCE"\n'
        "exit 7\n"
    )
    result = subprocess.run(
        ["bash", str(scripts / "qa_profile_memory_fabric.sh")],
        env={**os.environ, "HOME": str(home)},
        check=False,
    )
    assert result.returncode == 7
    args = (home / "args").read_text().splitlines()
    assert args[0] == f"run {root}"
    assert args[1] == "bunker-mvp"
    assert "python install 3.12" in args[2]
    assert 'pip install -e ".[dev]"' in args[2]
    assert args[3] == ".venv/bin/python -m pytest -q"
    rows = [
        json.loads(line)
        for line in (root / ".coding-hermes/evidence/release-qa-2026-12-02.jsonl")
        .read_text()
        .splitlines()
    ]
    assert rows[-1]["candidate_sha"] == sha
    assert rows[-1]["battery_exit"] == 7
