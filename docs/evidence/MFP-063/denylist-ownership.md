# MFP-063 — the temp-root exemption is ownership, not a name

Row: **MFP-063**. Date: 2026-12-06. Worktree `/home/kara/worktrees/memory-fabric-MFP-063`
(branch `wt/MFP-063`, base `cb6e85e`). Files changed: `scripts/preload_projects.py`
(the denylist rule), `tests/test_preload_projects.py` (fixtures + regressions),
`docs/preload-taxonomy.md` (§5 states the ownership rule instead of leaving the
temp-only rule implicit), this evidence file. No daemon restart, no token mint, no live
namespace read or written, no change to the secret-content rule or to the
run-fails-on-denylist exit path.

Judge input this row answers — verdict `21f006b8`, uncovered failure path 0:

> "Any directory with a component merely NAMED `pytest-of-*` under a temp root is
> exempt from the temp-root denial by prefix match, with no check that the test
> runner owns it — a real scratch checkout parked at `/tmp/pytest-of-evil/repo`
> would be discoverable and seedable."

## 1. The rule as it was (defect)

`scripts/preload_projects.py::denied_path`, at base `cb6e85e`:

```python
    parts = [part.lower() for part in Path(path).parts if part not in ("/", "\\")]
    if (
        parts
        and parts[0] in TEMP_ROOTS
        and not any(part.startswith("pytest-of-") for part in parts)
    ):
        return True
    return any(part in DENIED_PATH_PARTS for part in parts)
```

The exemption existed for a real need (INT-CI-001): pytest's managed tree lives under
the system temp root and its fixtures are real repositories, so denying the temp root
outright made the discovery tests environment-dependent. But it was granted on the
NAME, so it was free for anyone who created a directory called `pytest-of-*`: no
ownership evidence was required, and the exemption could not distinguish the runner's
own basetemp from a scratch checkout parked next to it.

## 2. The rule now (ownership)

Temp-root detection first (unchanged shape, widened to the OS truth): a path is under
a temp root when its first component is `tmp`/`temp` **or** it resolves inside
`tempfile.gettempdir()` — resolved at call time, so `TMPDIR=/mnt/ssd/tmp` (dev host)
and `/tmp` (CI container) behave identically.

```python
def _system_temp_roots() -> tuple[Path, ...]:
    return (Path(tempfile.gettempdir()).resolve(),)


def _inside(path: str | Path, roots: Iterable[str | Path]) -> bool:
    """True when ``path`` IS one of ``roots`` or lives below it."""
    target = Path(path).resolve()
    for root in roots:
        anchor = Path(root).resolve()
        if anchor == anchor.parent:  # "/" (or a drive root): not ownership evidence
            continue
        if target == anchor or anchor in target.parents:
            return True
    return False


def denied_path(path: str | Path, *, allowed_roots: Iterable[str | Path] = ()) -> bool:
    parts = _path_parts(path)
    in_temp_root = (bool(parts) and parts[0] in TEMP_ROOTS) or _inside(
        path, _system_temp_roots()
    )
    if in_temp_root and not _inside(path, allowed_roots):
        return True
    return any(part in DENIED_PATH_PARTS for part in parts)
```

Properties that make this ownership rather than naming:

- The exemption is a **caller declaration** (`allowed_roots`), not a string match. The
  run that created a tree is the run that knows it owns it.
- The declaration is **containment**, resolved on both sides: `_inside` compares the
  resolved path against resolved anchors, so a claim on `/tmp/pytest-of-runner/pytest-0`
  does not leak to the sibling `/tmp/pytest-of-runner/pytest-1`.
- `Path.resolve()` is non-strict, so a basetemp that does not exist yet can still be
  declared (pytest may hand out a path before the first fixture creates it).
- A filesystem root is rejected as ownership evidence (`anchor == anchor.parent`), so
  `allowed_roots=("/",)` cannot silence the rule with one word.
- Everything else still applies inside an owned root: `DENIED_PATH_PARTS` and the
  name/content rules are untouched.
- **Production passes nothing.** `main()` → `discover_projects(...)` → `denied_path(...)`
  with the default empty tuple, so a temp-root path is denied there whatever its
  components are called.

`project_documents(workdir, *, allowed_roots=())` threads the same declaration into
the document scan (a doc under an owned basetemp is indexable; under a bare temp root
it is not), so the two surfaces cannot disagree about one tree.

## 3. Red-proof — the new tests fail on the pre-fix rule

Method: the fixed module was saved, the `denied_path` body was replaced with the
pre-fix rule verbatim (signature kept, `allowed_roots` accepted and ignored — exactly
the pre-fix semantics, so the failures are assertion failures and not `TypeError`s),
the tests were run, then the file was restored and verified byte-identical:

```
$ cp scripts/preload_projects.py <scratch>/mfp063-fixed-1796578024.py
# ...patch denied_path to the pre-fix body...
$ .venv/bin/python -m pytest -q tests/test_preload_projects.py \
    -k "denies_a_pytest_named_tree_that_nobody_owns or production_entry_denies \
        or discovery_ownership_decides or allows_only_the_owned_subtree"
FFFFFFF                                                                  [100%]
...
E       AssertionError: assert False is True
E        +  where False = denied_path(PosixPath('/tmp/pytest-of-evil/repo'))
tests/test_preload_projects.py:354: AssertionError
...
E       AssertionError: assert False is True
E        +  where False = denied_path(PosixPath('/mnt/ssd/tmp/pytest-of-evil/repo'))
tests/test_preload_projects.py:354: AssertionError
...
# and through the production entry point, the judge's exact scenario:
>           assert manifest["totals"]["projects"] == 0
E           assert 1 == 0
----------------------------- Captured stdout call -----------------------------
{"created": 0, "denylist_findings": 0, "duplicates": null, "excluded": 0,
 "mode": "dry-run", "planned_writes": 1, "projects": 1, "recall_found": 0,
 "refusals": 0, "revised": 0, "status": "ok"}
=========================== short test summary info ============================
FAILED tests/test_preload_projects.py::test_denied_path_denies_a_pytest_named_tree_that_nobody_owns[/tmp]
FAILED tests/test_preload_projects.py::test_denied_path_denies_a_pytest_named_tree_that_nobody_owns[/mnt/ssd/tmp]
FAILED tests/test_preload_projects.py::test_denied_path_allows_only_the_owned_subtree_of_a_temp_root[/tmp]
FAILED tests/test_preload_projects.py::test_denied_path_allows_only_the_owned_subtree_of_a_temp_root[/mnt/ssd/tmp]
FAILED tests/test_preload_projects.py::test_discovery_ownership_decides_the_temp_root_exemption
FAILED tests/test_preload_projects.py::test_production_entry_denies_a_pytest_named_repo_in_a_temp_root[/tmp]
FAILED tests/test_preload_projects.py::test_production_entry_denies_a_pytest_named_repo_in_a_temp_root[/mnt/ssd/tmp]
7 failed, 40 deselected in 0.27s
$ cp <scratch>/mfp063-fixed-1796578024.py scripts/preload_projects.py
$ diff <scratch>/mfp063-fixed-1796578024.py scripts/preload_projects.py
RESTORED_BYTE_IDENTICAL
```

The `main()` line is the defect stated numerically: pre-fix, a repository parked at
`<temp root>/pytest-of-evil-<pid>/repo` was counted as a project (`projects: 1`,
`planned_writes: 1`, `excluded: 0`). Post-fix the same run reports `projects: 0`,
`planned_writes: 0`, and one excluded row. (Line numbers in the quoted output predate
`ruff format`, which later joined the `denied_path` signature onto one line.)

## 4. Green runs (post-fix, same tests)

```
$ .venv/bin/python -m pytest -q tests/test_preload_projects.py
47 passed in 0.11s

$ .venv/bin/python -m pytest -q                     # TMPDIR=/mnt/ssd/tmp (dev host)
871 passed in 61.33s (0:01:01)

$ TMPDIR=/tmp .venv/bin/python -m pytest -q          # CI shape: temp root IS /tmp
867 passed in 68.98s (0:01:08)
```

The second and third runs are the environment-independence claim measured both ways:
when `TMPDIR` is the dev host's `/mnt/ssd/tmp`, pytest's basetemp is
`/mnt/ssd/tmp/pytest-of-<user>/...` (temp in the SECOND component); when `TMPDIR=/tmp`
it is `/tmp/pytest-of-<user>/...` (temp FIRST) — the INT-CI-001 shape. Both pass, and
the four-test difference is exactly the `_temp_root_candidates()` parameterization
collapsing `/tmp` and `/mnt/ssd/tmp` to one case when they are the same directory.

Quality gate: `ruff check` → `All checks passed!`; `ruff format --check` → clean (the
fix applies `ruff format` to both changed files, so the tracked baseline holds).

## 5. Call sites — who declares an owned root

| Site | `allowed_roots` | Why |
|---|---|---|
| `scripts/preload_projects.py::main` (production entry, line ~1171) | **none** | The fix: production never claims ownership, so every temp-root path is denied regardless of its component names. |
| `discover_projects(...)` default | **none** (`()`) | Fail-closed default for every future caller. |
| `project_documents(...)` default | **none** (`()`) | Same rule for the document scan. |
| `discover_projects` → `denied_path(resolved, allowed_roots=roots)` | forwards | Discovery and the doc scan share one declaration. |
| `tests/...::owned_basetemp` fixture | `tmp_path_factory.getbasetemp()` | The running session's own tree, discovered from pytest — never guessed from a directory name. Passed by `test_discovery_excludes_non_repositories_standins_and_empty_boards`, `..._dedupes_lanes_sharing_one_workdir...`, `..._excludes_a_namespace_collision`, `test_manifest_lists_empty_projects_with_a_reason`. |
| `tests/...::_projects_with` helper | `(tmp_path,)` | The test created this tree, so it is exactly the root it may declare. |
| `tests/...::test_doc_index_records_path_hash_and_size_but_never_prose` | `(tmp_path,)` for the index, **none** for the assertion `project_documents(workdir) == []` | Pins that production-shape scanning of a temp tree indexes NOTHING. |
| `tests/...::test_discovery_ownership_decides_the_temp_root_exemption` | arm 1 none, arm 2 `(base,)` | Same directory, both arms: only the declaration differs. |
| `tests/...::test_production_entry_denies_a_pytest_named_repo_in_a_temp_root` | **none** (goes through `main`) | The judge's scenario end to end. |
| `tests/...::production_workspace` fixture | n/a — builds OUTSIDE temp | `main()` tests need a workdir the production rule allows; the tree lives under `$XDG_CACHE_HOME/mfp063-preload`, so the production path is exercised without a declaration. |

## 6. What this does NOT claim

- The denylist is still a **heuristic** denylist, not a security boundary: a scratch
  checkout parked in a non-temp, non-denied-named directory is still discoverable if
  it has `.git` and a completed board row. MFP-063 removes the *name* bypass; it does
  not turn `denied_path` into an ownership audit of arbitrary paths.
- `allowed_roots` is a caller assertion, not a credential. A caller that lies about
  what it owns can still exempt a tree — but only a caller that is already running in
  this process, and the production entry point never makes that claim.
- The INT-CI-001 late-bound `exists`/`commit_seam` seam (git-free discovery) is
  unchanged by this row.
