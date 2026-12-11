# Releases

The release contract is owned by this repository: `scripts/release.sh`,
`CHANGELOG.md`, and this page. Nothing here tags or publishes on its own; the
script is safe by default and the dry run is the ordinary path.

## Version surfaces

Three tracked files carry the version and MUST agree before a release:

| Surface | Field |
|---|---|
| `pyproject.toml` | `project.version` |
| `plugin.yaml` | `version` (Hermes plugin manifest) |
| `memory_fabric/__init__.py` | `__version__` |

## Cutting a release (dry run first)

```bash
# 1. clean tree is required, except untracked transient evidence
git status --porcelain

# 2. dry run: builds artifacts + runs the bare-container gate, creates no tag
RELEASE_DRY_RUN=1 bash scripts/release.sh

# 3. real cut: only when the dry run printed DRY-RUN OK and the gate status 0
RELEASE_DRY_RUN=0 bash scripts/release.sh
git push origin main --follow-tags
```

Environment:

| variable | default | meaning |
|---|---|---|
| `RELEASE_DRY_RUN` | `1` | `0` creates the annotated tag; `1` never mutates git |
| `RELEASE_TAG` | `v<version>` | tag name; an existing tag is refused with exit 2 |
| `RELEASE_OUT_DIR` | fresh `mktemp -d` | artifacts land here, never in the tree |
| `RELEASE_SKIP_CONTAINER_GATE` | `0` | `1` skips the container gate and prints `CONTAINER_GATE_EXIT_STATUS=skipped` |

The dirty-tree gate excludes untracked transient evidence beneath
`.coding-hermes/evidence/` and untracked JSON wave manifests beneath
`.coding-hermes/waves/`. These paths remain visible in `git status --porcelain`.
Modified tracked files, including evidence and wave manifests, and other
untracked files still cause exit `2`; the script prints the blocking paths.
Existing tags also cause exit `2`. It builds with
`uv build` (fallback `python3 -m build`), and runs
`scripts/container_gate.sh` with its log redirected outside the tree so a
second dry run stays clean.

### Container gate posture

The `python:3.12-slim` gate image does not include git. Release driver tests
explicitly skip when the git executable cannot be resolved; on hosts with git,
those tests exercise the driver normally. The gate retains its read-only source
mount and uses the stock image without a custom image or installing git.

## Verify the candidate and tag-triggered CI

Before an authorized release, check the ending SHA and counts recorded in
`CHANGELOG.md` against `git log --no-merges 942722b..<ending-sha>` and verify
that `git merge-base --is-ancestor <ending-sha> HEAD` succeeds. The endpoint
is the pre-refresh commit, so refresh the range again if the candidate moves.

Run `python -m pytest -x -q tests/test_ci_tag_trigger.py` to check that the
workflow retains its existing triggers and matches the candidate version tag.
The `push` filter matches tags beginning with `v`; after an authorized tag is
pushed, inspect the GitHub Actions run for that exact tag and require all CI
jobs to pass. The local test checks configuration only; it does not create a
tag or prove that hosted CI ran.

## Artifact inventory (enforced)

The supported v0.1.0 artifacts are the wheel and the sdist built by
`scripts/release.sh`:

| artifact | install command | Hermes plugin manifest path inside | LICENSE path inside |
|---|---|---|---|
| `memory_fabric-0.1.0-py3-none-any.whl` | `uv pip install memory_fabric-0.1.0-py3-none-any.whl` (or `pip install …`) | `memory_fabric-0.1.0.data/data/plugin.yaml` | `memory_fabric-0.1.0.dist-info/licenses/LICENSE` |
| `memory_fabric-0.1.0.tar.gz` | `pip install memory_fabric-0.1.0.tar.gz` | `memory_fabric-0.1.0/plugin.yaml` | `memory_fabric-0.1.0/LICENSE` |

Both artifacts MUST contain `plugin.yaml` — the manifest is what surfaces an
install on the plugin list (`hermes plugins list` / the setup catalog): without
it the install shows no entry there, while core discovery is by directory and
an already-selected `memory.provider` still loads. Both artifacts MUST also
contain the MIT `LICENSE` (RELEASE-003). `scripts/release.sh` exits non-zero when either
artifact omits either file, and prints each artifact filename with its
manifest and license paths on success. `tests/test_packaging.py` asserts the
same inventory by opening the built wheel with `zipfile` and the sdist with
`tarfile`.

The project is licensed under the MIT License: the canonical text lives at
the repository root as `LICENSE` (copyright Alexis Okuwa), `pyproject.toml`
declares `license = "MIT"` with `license-files = ["LICENSE"]` (PEP 639,
setuptools>=77), and the wheel carries it under `dist-info/licenses/` while
the sdist carries it at its root.

The manifest inside the artifact is the same `plugin.yaml` a plugin directory
carries (it is what lists the install in `hermes plugins list` — see above for
what it does not gate): to activate a wheel/sdist install, lay the installed
`memory_fabric` package plus that manifest down as
`~/.hermes/plugins/memory-fabric/` (the directory shape the README documents).

**LICENSE (RELEASE-003, landed):** the MIT `LICENSE` file exists at the
repository root and is a required member of the artifact inventory above;
both artifacts carry it at the paths shown.

## Distribution posture

The PyPI name `memory-fabric` belongs to an unrelated project, so a PyPI
publication would need a different distribution name. Until then the wheel
and sdist above are built and inventory-checked locally (or in CI) and
installed from the file path shown; the source/plugin-directory form in the
README remains the activation shape Hermes discovers.

## Authorization

A release is cut only when the owner records an authorized version + SHA on
the board (RELEASE-001). The script does not check that record.
