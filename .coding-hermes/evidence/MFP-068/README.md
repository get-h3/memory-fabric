# MFP-068 evidence — rebuilt artifact inventory

## Option chosen: (b) docs-only

README.md, docs/deploy-parity.md and docs/monitoring.md now mark every
documented verify/operate command that lives in `scripts/`
(`probe_live_wire.py`, `sync_plugin_deploy.py`, `check_deploy_parity.sh`,
`memory_fabric_watchdog.py`) as **checkout-only**, with the exact prerequisite
stated right where the command is presented: a git clone of
https://github.com/get-h3/memory-fabric. The scripts ship in neither the wheel
nor the sdist, and an artifact-only install cannot run them.

Why not (a): the scripts are repo-layout-bound by design —
`scripts/probe_live_wire.py` resolves `REPO_ROOT =
Path(__file__).resolve().parent.parent` and sys.path-bootstraps the repo-local
`memory_fabric` package, and `sync_plugin_deploy.py` maps source checkout
paths onto the `~/.hermes/plugins/memory-fabric/` deploy directory. Shipping
them inside the wheel would present repo-relative contracts as
artifact-supported behavior, which would be less honest than labeling them
checkout-only.

## Commands used

    cd /home/kara/worktrees/memory-fabric-plugin-MFP-068
    uv venv && UV_LINK_MODE=copy uv pip install -e '.[dev]'
    .venv/bin/python -m build          # builds dist/ from THIS worktree
    unzip -Z1 dist/memory_fabric-0.1.0-py3-none-any.whl | sort
    tar -tzf dist/memory_fabric-0.1.0.tar.gz | sort

## Result

- artifact-inventory.txt below lists every member of the rebuilt wheel and
  sdist (26 wheel entries + sdist tree), rebuilt from this worktree
  (wt/MFP-068).
- `grep -c 'scripts/' artifact-inventory.txt` -> **0** in both artifacts,
  exactly matching the docs' checkout-only claim.
- `importlib.metadata` entry_points for `memory-fabric` remain empty (unchanged
  by this row; packaging config untouched).

## Gates at commit time

- `.venv/bin/python -m pytest -q` -> 894 passed
- `.venv/bin/python -m ruff check .` -> All checks passed (docs-only change)
