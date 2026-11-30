"""The Ruff baseline is a tracked contract: parse it, or the gate silently drifts.

The MVP acceptance gate runs ``python3 -m ruff check .`` with the ambient interpreter's
Ruff, and Ruff's *default* rule set changes between releases — on this tree 0.17.5's
defaults report 273 diagnostics for rules the MVP never gated on, while the baseline the
acceptance battery actually passed under is zero-diagnostic. The gate is only
reproducible if the intended baseline is committed, so these tests parse the repo-root
``pyproject.toml`` (stdlib ``tomllib``, path derived from this file so they pass from the
repo root and from pytest's rootdir alike) and fail on removal, narrowing, broadening, or
any ignore/exclude escape hatch.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"

# The baseline the MVP acceptance battery actually passed under: pycodestyle imports
# (E4), statements (E7) and runtime/syntax (E9), plus Pyflakes logic errors (F).
EXPECTED_SELECT = ["E4", "E7", "E9", "F"]

# Highest target whose Ruff formatter leaves the shipped source canonical — at py314 the
# formatter starts applying PEP 758 to `except (A, B):`. Rationale is in pyproject.toml.
EXPECTED_TARGET_VERSION = "py313"

# Keys that would make the gate green by exemption instead of by clean code.
SUPPRESSION_KEYS = ("ignore", "extend-ignore", "per-file-ignores", "exclude")

# A ruff.toml/.ruff.toml in the same directory takes precedence over pyproject.toml.
SHADOWING_CONFIGS = ("ruff.toml", ".ruff.toml")


def _load_pyproject() -> dict:
    with PYPROJECT.open("rb") as handle:
        return tomllib.load(handle)


def _ruff_table() -> dict:
    data = _load_pyproject()
    ruff = data.get("tool", {}).get("ruff")
    assert ruff is not None, (
        "pyproject.toml has no [tool.ruff] table: the lint baseline must be tracked, "
        "otherwise `ruff check .` follows whatever defaults the installed version ships"
    )
    return ruff


def _lint_table() -> dict:
    lint = _ruff_table().get("lint")
    assert lint is not None, (
        "pyproject.toml has no [tool.ruff.lint] table: the select baseline is gone and "
        "`ruff check .` falls back to Ruff's version-dependent defaults"
    )
    return lint


def test_pyproject_is_tracked_at_the_repo_root():
    assert PYPROJECT.is_file(), (
        f"{PYPROJECT} is missing: the Ruff baseline must be committed, not ambient"
    )
    assert _load_pyproject() != {}, "pyproject.toml parsed to an empty document"


def test_no_shadowing_ruff_config():
    shadowing = [name for name in SHADOWING_CONFIGS if (REPO_ROOT / name).exists()]
    assert shadowing == [], (
        f"{shadowing!r} would take precedence over pyproject.toml — keep the single "
        "tracked config in pyproject.toml so the gate has one source of truth"
    )


def test_lint_select_is_exactly_the_agreed_baseline():
    select = _lint_table().get("select")
    assert select == EXPECTED_SELECT, (
        f"Ruff lint baseline drifted: expected exactly {EXPECTED_SELECT}, found "
        f"{select!r}. Narrowing it hides real errors; broadening it re-flags code the "
        "MVP never gated on and makes the verdict follow the installed Ruff version."
    )


def test_lint_baseline_has_no_suppression_escape_hatch():
    for table_name, table in (
        ("[tool.ruff.lint]", _lint_table()),
        ("[tool.ruff]", _ruff_table()),
    ):
        present = [key for key in SUPPRESSION_KEYS if key in table]
        assert present == [], (
            f"{present!r} in {table_name} weakens the acceptance gate by exemption; fix "
            "the diagnostic or change the baseline deliberately instead"
        )


def test_target_version_is_pinned_to_a_concrete_python():
    target = _ruff_table().get("target-version")
    assert target == EXPECTED_TARGET_VERSION, (
        f"expected target-version {EXPECTED_TARGET_VERSION!r}, found {target!r}. The "
        "target must stay explicit: an unpinned target is inferred per environment, so "
        "`ruff check .` and `ruff format --check .` would drift the same way the default "
        "rule set did. Bump it in the commit that adopts the newer floor — at py314 the "
        "formatter rewrites the existing `except (A, B):` sites to 3.14-only syntax."
    )
    assert isinstance(target, str) and re.fullmatch(r"py3\d+", target), (
        f"target-version {target!r} is not a concrete py3XX target"
    )
