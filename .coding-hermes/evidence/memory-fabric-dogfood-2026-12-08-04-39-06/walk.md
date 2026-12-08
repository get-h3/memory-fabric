# Dogfood walk — tick memory-fabric-dogfood-2026-12-08-04-39-06 (fire 1)

Surface walked (fresh: no prior fire in dogfood-log.md mentions `wheel`, `sdist`,
`release.sh`, `acceptance-battery`, `memory setup` — all zero hits):
**the documented artifact install path** — `scripts/release.sh` build → the two
shipped artifacts → `uv pip install` → activation as a plugin dir → the
documented verification commands.

Product tree unchanged since the 2026-12-07 walk at `2faf230`
(`git diff --name-only 2faf230..7e8813f` over product paths is empty), so the
walk is against an unchanged HEAD `7e8813f` from a fresh `git clone` of the
canonical checkout into scratch (clone has 0 dirty paths).

Scratch root: `/home/kara/.hermes/cache/scratch/mf-df-2026-12-08-04-39-06/`

## 1. Release dry run (first dogfood walk of this contract)

    cd <scratch>/repo && RELEASE_OUT_DIR=<scratch>/rel-out bash scripts/release.sh

- rc 0, wall **2:21.74** (`/usr/bin/time -v`), DRY-RUN OK, no tag created.
- Artifact inventory OK for both artifacts:
  - wheel `memory_fabric-0.1.0-py3-none-any.whl` manifest `memory_fabric-0.1.0.data/data/plugin.yaml`, license `…dist-info/licenses/LICENSE`
  - sdist `memory_fabric-0.1.0.tar.gz` manifest `memory_fabric-0.1.0/plugin.yaml`, license `memory_fabric-0.1.0/LICENSE`
- Bare-container gate green: `python:3.12-slim`, full suite **872 passed in 77.96s**,
  acceptance battery **8 passed in 7.28s**, `DOCKER_EXIT_STATUS=0`.
- Full log: `release-dry-run.log` (this directory).

Negative arm, disclosed: running the same script in a plain `git archive` tree (no
`.git`) dies at the dirty-tree check with git's raw
`fatal: not a git repository … rc=128` instead of the script's typed refusal.
Minor robustness nit, not filed as a row.

## 2. Artifact install (the headline install path)

    uv venv venv                                   # 0.01 s
    uv pip install <rel-out>/memory_fabric-0.1.0-py3-none-any.whl   # 0.06 s
    uv pip install <rel-out>/memory_fabric-0.1.0.tar.gz             # 0.82 s (build from sdist)

Both installs succeed and both place the manifest at **`<venv>/plugin.yaml`**
(wheel data scheme `memory_fabric-0.1.0.data/data/plugin.yaml`;
sdist root `memory_fabric-0.1.0/plugin.yaml`), package under
`<venv>/lib/python3.12/site-packages/memory_fabric/`.

    cp -a <venv>/lib/python3.12/site-packages/memory_fabric/. $HERMES_HOME/plugins/memory-fabric/
    cp <venv>/plugin.yaml                                     $HERMES_HOME/plugins/memory-fabric/plugin.yaml
    HERMES_HOME=… hermes config set memory.provider memory-fabric      # 1.63 s, rc 0
    HERMES_HOME=… hermes memory-fabric --config-root … --fabric-profile coding status

- `status` rc 0, `"status":"ok"`, `"profile":"coding"`, `enabled true`, and the
  profile copied from the wheel's `memory_fabric/defaults/coding.yaml` parses
  through the Hermes launcher. This does not establish which YAML parser the
  launcher used; the separate no-PyYAML path was not verified.
- Launcher timings: 2.03 s cold, 1.91/2.02/1.94 s warm; bare
  `venv/bin/python -m memory_fabric.cli … status` is **0.08 s**. The ~1.9 s is
  Hermes launcher bootstrap, not product CPU.
- `config show` prints the live path + layers + non-secret settings.

**Gap 1 — no activation instructions for the installed layout.** README's
activation block is source-checkout shaped (`git clone … /tmp/memory-fabric;
cp -a /tmp/memory-fabric/memory_fabric/. …`); nothing tells an artifact user that
the manifest landed in `<venv>/plugin.yaml`, i.e. *outside* the package dir.

**Gap 2 — the documented verification commands do not exist in either artifact.**

    wheel entries: 26; `/scripts/` members: 0   sdist `/scripts/` members: 0
    importlib.metadata entry_points for memory-fabric: []

    $ venv/bin/python scripts/probe_live_wire.py memory-fabric-foreman
    can't open file '/tmp/scripts/probe_live_wire.py': [Errno 2] No such file or directory
    $ venv/bin/python scripts/sync_plugin_deploy.py           → same
    $ venv/bin/python scripts/memory_fabric_watchdog.py --help → same

README §"Per-project token mint and live wire proof", docs/deploy-parity.md and
docs/monitoring.md all present these three commands as the way to verify/operate
the product; they only exist in a git checkout.

## 3. What plugin.yaml is actually load-bearing for (A/B probe)

Same flat plugin dir, toggling only the manifest, `HERMES_HOME` scratch:

| state | `hermes plugins list` fabric hits | `hermes memory-fabric status` |
|---|---|---|
| package only, **no** plugin.yaml | 0 | rc 0, provider constructed, `"status":"ok"` |
| package + plugin.yaml | 2 | rc 0, same payload |

Core discovery is by directory, not manifest (`hermes-agent/plugins/memory/__init__.py`:
`discover_plugin_cli_commands` needs `cli.py` in the dir; `find_provider_dir`
needs the dir + `__init__.py`; `_load_provider_from_dir` falls back to a
top-level subclass scan). So docs/releases.md's "a wheel/sdist install without
the manifest **cannot be discovered as a Hermes plugin**" is false in its stated
form; the measured failure mode is absence from `hermes plugins list` / the
setup catalog while an already-selected `memory.provider` still loads.

## 4. acceptance-battery.md run block

The shipped doc says:

    cd /home/kara/worktrees/memory-fabric-plugin-MFP-013
    python3 -m pytest tests/test_acceptance_battery.py -q     # 8 passed, 0 xfailed

`ls -d /home/kara/worktrees/memory-fabric-plugin-MFP-013` → *No such file or
directory*. Run from a fresh clone instead: **8 passed in 7.16s** — the count
claim is true, the path is dead.

## 5. Install leg — ephemeral bunker battery

`bash ~/.hermes/scripts/bunker-qa.sh --project memory-fabric --install` is not a
valid form of the current script (usage: `status | run <repo-dir> [--keep] |
launch <repo-dir> [--keep] | collect --evidence <path> | verify-evidence … |
resolve <repo-dir>`); it exits 0 after printing usage — no guard refusal this
time (the MFP-061/MFP-042 class note blamed the lifecycle guard; the flag form
was also wrong).

Correct form launched: `bunker-qa.sh launch <scratch>/repo` →
`TARGET-BINDING repo=… repo-identity=memory-fabric-plugin verdict=bound`,
agent `938bf53c @ bunker-mvp` (ttl 4h), evidence
`/tmp/bunker-qa-evidence-20261208T044713Z-2235398.jsonl`, phase B =
`bunker-qa.sh collect --evidence <path>`. Launch log: `bunker-launch.log`.

Two shell errors printed by the QA script itself (not the product):
`bunker-qa.sh: line 2160: with:: command not found` (×2) — fleet tooling defect,
reported in the tick report, not filed on this board.
