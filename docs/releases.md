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
# 1. clean tree is required (tracked and untracked)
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

The script exits `2` for a dirty tree or an existing tag, builds with
`uv build` (fallback `python3 -m build`), and runs
`scripts/container_gate.sh` with its log redirected outside the tree so a
second dry run stays clean.

## Distribution posture

The current supported install is the **source/plugin-directory** form in the
README (`~/.hermes/plugins/memory-fabric` via
`scripts/sync_plugin_deploy.py --apply`). The wheel/sdist are built for
verification and for a future channel; they are not yet a documented install
surface. Artifact contents (plugin.yaml, LICENSE) are tracked by
RELEASE-008, and the PyPI name `memory-fabric` belongs to an unrelated
project, so a PyPI publication would need a different distribution name.

## Authorization

A release is cut only when the owner records an authorized version + SHA on
the board (RELEASE-001). The script does not check that record.
