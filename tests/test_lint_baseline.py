"""The Ruff baseline is a tracked contract: parse it, or the gate silently drifts.

The MVP acceptance gate runs ``python3 -m ruff check .`` with the ambient interpreter's
Ruff, and Ruff's *default* rule set changes between releases — on this tree 0.17.5's
defaults report 273 diagnostics for rules the MVP never gated on, while the baseline the
acceptance battery actually passed under is zero-diagnostic. The gate is only
reproducible if the intended baseline is committed, so these tests parse the repo-root
``ruff.toml`` (stdlib ``tomllib``, path derived from this file so they pass from the repo
root and from pytest's rootdir alike) and fail on removal, narrowing, broadening, or any
ignore/exclude escape hatch.

``ruff.toml`` remains the single Ruff carrier now that MFP-018 deliberately adds
``pyproject.toml``. The newer owner work order supersedes MFP-016's prohibition
on a packaging marker: a declared editable dev install is what makes the full
suite reproducible in a bare Python 3.12 container. The marker also activates
GitReins' ``static_analysis`` lane (previously skipped with "python sources
present but no packaging marker"), so the old MFP-016 absence assertion is
intentionally replaced by a positive packaging contract. The Ruff baseline's
select set and ban on ignore/exclude escape hatches are unchanged.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import tokenize
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
RUFF_CONFIG = REPO_ROOT / "ruff.toml"

# The baseline the MVP acceptance battery actually passed under: pycodestyle imports
# (E4), statements (E7) and runtime/syntax (E9), plus Pyflakes logic errors (F).
EXPECTED_SELECT = ["E4", "E7", "E9", "F"]
EXPECTED_TARGET_VERSION = "py312"

# Keys that would make the gate green by exemption instead of by clean code.
SUPPRESSION_KEYS = ("ignore", "extend-ignore", "per-file-ignores", "exclude")

# A dotted variant would shadow the tracked file; one source of truth only.
SHADOWING_CONFIGS = (".ruff.toml",)

# Registering any of these turns the plugin tree into a Python package and activates
# GitReins' static_analysis lane (see the module docstring).
PACKAGING_MARKERS = ("pyproject.toml", "setup.py", "setup.cfg")

# One unused import: caught by the pinned baseline, and silently let through the moment
# the select set is narrowed or F is ignored — the behavioural half of the contract.
UNUSED_IMPORT_SAMPLE = """\
import json  # intentionally unused: F401 is the diagnostic under test


def ping() -> str:
    return "pong"
"""


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _load(path: Path = RUFF_CONFIG) -> dict:
    with path.open("rb") as handle:
        return tomllib.load(handle)


def _packaging_markers(root: Path) -> list[str]:
    return [name for name in PACKAGING_MARKERS if (root / name).exists()]


#: Directory names the no-git fallback scan must prune, mirroring the trees
#: ``git ls-files`` never returns. A host checkout with an in-repo virtualenv
#: is the exact case: ``scripts/container_gate.sh`` copies the whole tree into
#: a bare python:3.12-slim container (no git binary, so the recursive fallback
#: runs) and vendored site-packages carry upstream ``noqa`` suppressions that
#: this repo never wrote. Pruning keeps the fallback equal to the tracked
#: contract instead of turning the acceptance gate red for vendor code.
PRUNED_DIR_NAMES = frozenset(
    {".git", ".venv", "__pycache__", "node_modules", ".tox", ".eggs", "build", "dist"}
)


def _in_pruned_tree(relative: Path) -> bool:
    for part in relative.parts[:-1]:
        if part in PRUNED_DIR_NAMES or part.endswith(".egg-info"):
            return True
    return False


def _tracked_python_files(repo_root: Path = REPO_ROOT) -> list[Path]:
    try:
        listing = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "*.py"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        # A bare python:3.12-slim container has no git; the recursive scan is
        # the same tracked contract for an install-time checkout. It must not
        # raise when the VCS binary is merely absent.
        print(
            f"git ls-files unavailable; scanning the checkout: {exc}",
            file=sys.stderr,
        )
        listing = None
    if listing is not None and listing.returncode == 0:
        return [repo_root / name for name in listing.stdout.splitlines()]
    return [
        path
        for path in repo_root.rglob("*.py")
        if not _in_pruned_tree(path.relative_to(repo_root))
    ]


def _gated_noqa(comment: str) -> bool:
    directive = re.match(r"#\s*noqa\b(?P<tail>.*)", comment, re.IGNORECASE)
    if directive is None:
        return False
    tail = directive.group("tail")
    codes = re.match(r":\s*([A-Z]+\d*(?:\s*,\s*[A-Z]+\d*)*)", tail, re.IGNORECASE)
    if codes is None:
        return True  # A blanket directive has no code list.
    return any(
        re.fullmatch(r"(?:F|E4|E7|E9)\d*", code.strip(), re.IGNORECASE)
        for code in codes.group(1).split(",")
    )


def _lint_table(path: Path = RUFF_CONFIG) -> dict:
    lint = _load(path).get("lint")
    assert lint is not None, (
        f"{path.name} has no [lint] table: the select baseline is gone and "
        "`ruff check .` falls back to Ruff's version-dependent defaults"
    )
    return lint


def _select_problem(lint: dict) -> str | None:
    select = lint.get("select")
    if select == EXPECTED_SELECT:
        return None
    return (
        f"Ruff lint baseline drifted: expected exactly {EXPECTED_SELECT}, found "
        f"{select!r}. Narrowing it hides real errors; broadening it re-flags code the "
        "MVP never gated on and makes the verdict follow the installed Ruff version."
    )


def _suppression_problem(*tables: tuple[str, dict]) -> str | None:
    for table_name, table in tables:
        present = [key for key in SUPPRESSION_KEYS if key in table]
        if present:
            return (
                f"{present!r} in {table_name} weakens the acceptance gate by exemption; "
                "fix the diagnostic or change the baseline deliberately instead"
            )
    return None


def _target_problem(config: dict) -> str | None:
    target = config.get("target-version")
    if target != EXPECTED_TARGET_VERSION:
        return (
            f"expected target-version {EXPECTED_TARGET_VERSION!r}, found {target!r}. "
            "The target must match pyproject.toml's Python 3.12 support line and "
            "stay explicit: an unpinned target is inferred per environment, so "
            "`ruff check .` and `ruff format --check .` would drift the same way "
            "the default rule set did. A future floor bump must update both configs "
            "deliberately; py314 also rewrites the existing `except (A, B):` sites "
            "to 3.14-only syntax."
        )
    if not isinstance(target, str) or not re.fullmatch(r"py3\d+", target):
        return f"target-version {target!r} is not a concrete py3XX target"
    return None


def _mutated_config(tmp_path: Path, name: str, *replacements: tuple[str, str]) -> Path:
    """Copy the tracked config with literal substitutions; used to prove bite."""
    text = RUFF_CONFIG.read_text(encoding="utf-8")
    for old, new in replacements:
        assert old in text, f"mutation anchor {old!r} is no longer in ruff.toml"
        text = text.replace(old, new)
    mutated = tmp_path / name
    mutated.write_text(text, encoding="utf-8")
    return mutated


def _ruff_check(config: Path, target: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--no-cache",
            "--config",
            str(config),
            str(target),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


# ---------------------------------------------------------------------------
# the tracked config
# ---------------------------------------------------------------------------


def test_ruff_toml_is_tracked_at_the_repo_root():
    assert RUFF_CONFIG.is_file(), (
        f"{RUFF_CONFIG} is missing: the Ruff baseline must be committed, not ambient"
    )
    assert _load() != {}, "ruff.toml parsed to an empty document"


def test_no_shadowing_dot_ruff_config():
    shadowing = [name for name in SHADOWING_CONFIGS if (REPO_ROOT / name).exists()]
    assert shadowing == [], (
        f"{shadowing!r} would take precedence over ruff.toml — keep the single tracked "
        "config in ruff.toml so the gate has one source of truth"
    )


def test_pyproject_is_the_only_packaging_marker_in_the_plugin_tree():
    present = _packaging_markers(REPO_ROOT)
    assert present == ["pyproject.toml"], (
        "MFP-018 deliberately requires pyproject.toml for the clean-container "
        "editable dev install; setup.py/setup.cfg would create competing "
        f"packaging contracts. Found {present!r}."
    )


def test_packaging_marker_detector_recognizes_each_marker(tmp_path: Path):
    for index, marker in enumerate(PACKAGING_MARKERS):
        root = tmp_path / str(index)
        root.mkdir()
        (root / marker).write_text("", encoding="utf-8")
        assert _packaging_markers(root) == [marker], (
            f"the detector must recognize {marker}, proving the repo-root packaging "
            "assertion exercises the same packaging markers GitReins detects"
        )


def test_no_git_fallback_prunes_vendor_trees_like_git_ls_files(
    tmp_path: Path, monkeypatch
) -> None:
    """The no-git fallback must never report vendored sources as violations.

    The container gate copies the host checkout verbatim into a bare
    python:3.12-slim image. With no git binary the walker falls back to a
    recursive scan; an in-repo virtualenv (``pip install -e .`` on a host)
    rides along and its vendored site-packages carry upstream ``# noqa``
    comments. Scanning them turns the acceptance gate red for code this repo
    never wrote (observed at 3f9d183: .venv/lib/.../hermes_logging.py flagged).
    """
    root = tmp_path / "checkout"
    (root / "memory_fabric").mkdir(parents=True)
    tracked = root / "memory_fabric" / "mod.py"
    tracked.write_text("VALUE = 1\n", encoding="utf-8")
    vendored = (
        root / ".venv" / "lib" / "python3.12" / "site-packages" / "hermes_logging.py"
    )
    vendored.parent.mkdir(parents=True)
    vendored.write_text("import os  # noqa: E402\n", encoding="utf-8")

    def no_git(*args, **kwargs):
        raise OSError("git binary absent (bare python:3.12-slim container)")

    monkeypatch.setattr(subprocess, "run", no_git)
    found = _tracked_python_files(root)
    assert tracked in found, "the fallback scan must still see plain checkout sources"
    assert vendored not in found, (
        "the no-git fallback must prune vendor trees (.venv and friends); "
        "otherwise a copied virtualenv's upstream # noqa comments fail the "
        "acceptance gate that is meant to police THIS repo's sources"
    )


# MFP-065 RED probe: one-line python edit staged while pre-existing untyped-def notices remain.
def test_no_line_level_suppression_of_gated_diagnostics() -> None:
    violations: list[str] = []
    paths = _tracked_python_files()
    assert paths, "the comment scan must not be vacuous"
    for path in paths:
        with path.open("rb") as handle:
            for token in tokenize.tokenize(handle.readline):
                if token.type == tokenize.COMMENT and _gated_noqa(token.string):
                    violations.append(
                        f"{path.relative_to(REPO_ROOT)}:{token.start[0]}: {token.string}"
                    )
    assert violations == [], (
        "A gated diagnostic cannot be suppressed line-by-line; remove the diagnostic "
        "or change the E4/E7/E9/F baseline itself deliberately. Blanket directives "
        "and codes beginning with F, E4, E7, or E9 are forbidden. Violations:\n"
        + "\n".join(violations)
    )


def test_lint_select_is_exactly_the_agreed_baseline():
    problem = _select_problem(_lint_table())
    assert problem is None, problem


def test_lint_baseline_has_no_suppression_escape_hatch():
    problem = _suppression_problem(("[lint]", _lint_table()), ("ruff.toml", _load()))
    assert problem is None, problem


def test_target_version_is_pinned_to_a_concrete_python():
    problem = _target_problem(_load())
    assert problem is None, problem


# ---------------------------------------------------------------------------
# bite: the checks above must reject a mutated copy, and the config must actually
# change what `ruff check` reports
# ---------------------------------------------------------------------------


def test_drift_checks_reject_mutated_configs(tmp_path: Path):
    narrowed = _mutated_config(
        tmp_path,
        "narrowed.toml",
        ('select = ["E4", "E7", "E9", "F"]', 'select = ["E9"]'),
    )
    assert _select_problem(_lint_table(narrowed)) is not None, (
        "a narrowed select set must be rejected, otherwise the parse test is vacuous"
    )

    suppressing = _mutated_config(
        tmp_path,
        "suppressed.toml",
        (
            'select = ["E4", "E7", "E9", "F"]',
            'select = ["E4", "E7", "E9", "F"]\nignore = ["F"]',
        ),
    )
    assert _suppression_problem(("[lint]", _lint_table(suppressing))) is not None, (
        "an ignore escape hatch must be rejected, otherwise the parse test is vacuous"
    )

    retargeted = _mutated_config(
        tmp_path,
        "retargeted.toml",
        ('target-version = "py312"', 'target-version = "py314"'),
    )
    assert _target_problem(_load(retargeted)) is not None, (
        "an unpinned/bumped target must be reported, otherwise the parse test is vacuous"
    )


def test_tracked_config_is_load_bearing_for_the_ruff_verdict(tmp_path: Path):
    """The committed select must be the reason `ruff check` is clean on this sample.

    Proves the contract behaviourally, not just by parsing: the same file is clean under
    the tracked baseline, and the identical file is caught once the select is narrowed or
    an ignore is added. The diagnostic used (F401) is in both the pinned baseline and
    Ruff's defaults, so this arm does not depend on which release set the defaults.
    """
    if importlib.util.find_spec("ruff") is None:
        pytest.skip("Ruff is not installed in this interpreter; the acceptance gate is")

    sample = tmp_path / "sample.py"
    sample.write_text(UNUSED_IMPORT_SAMPLE, encoding="utf-8")

    baseline = _ruff_check(RUFF_CONFIG, sample)
    assert baseline.returncode != 0 and "F401" in baseline.stdout + baseline.stderr, (
        "the tracked baseline must still flag a genuinely unused import; got "
        f"rc={baseline.returncode} output={baseline.stdout}{baseline.stderr}"
    )

    narrowed = _mutated_config(
        tmp_path,
        "narrowed.toml",
        ('select = ["E4", "E7", "E9", "F"]', 'select = ["E9"]'),
    )
    assert _ruff_check(narrowed, sample).returncode == 0, (
        "narrowing the select to E9 silently hides F401 — the exact drift the baseline "
        "exists to prevent"
    )

    suppressing = _mutated_config(
        tmp_path,
        "suppressed.toml",
        (
            'select = ["E4", "E7", "E9", "F"]',
            'select = ["E4", "E7", "E9", "F"]\nignore = ["F"]',
        ),
    )
    assert _ruff_check(suppressing, sample).returncode == 0, (
        "ignoring F makes the gate green by exemption instead of by clean code"
    )
