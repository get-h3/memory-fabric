# Deploy parity: where the `hermes` launcher loads memory-fabric from, and why merged fixes lag (MFP-027)

Status: root-cause record for MFP-027. Every claim below is marked MEASURED
(command + output captured verbatim, read-only) or HYPOTHESIS (not yet
measured). The post-refresh live probe (AC3) is deliberately NOT claimed here —
the foreman re-copies and re-probes (AC2/AC3); this repo only owns the
mechanism record and the durable refresh path (`scripts/sync_plugin_deploy.py`).

## 1. AC1 — the exact load path

MEASURED: the `hermes` launcher serves memory-fabric ONLY from the flat plugin
directory; no editable/pip install exists.

- Deploy directory: `~/.hermes/plugins/memory-fabric/` — modules at root with
  NO `memory_fabric/` subdir (flat layout, matching bundled
  `plugins/memory/byterover/`).
- The launcher's Python cannot import either copy as a normal package:

      /home/kara/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3 -I -c \
        "import importlib.util as u; print(u.find_spec('memory_fabric'))"
      → MISSING: 'NoneType' object has no attribute 'origin'

Code paths (verified in the installed checkout at
`/home/kara/.hermes/hermes-agent`, v0.23.5 `7bf108f9605c`):

1. Discovery: `plugins/memory/__init__.py:118` `_iter_provider_dirs()` —
   bundled `plugins/memory/<name>/`, then user `$HERMES_HOME/plugins/<name>/`,
   then project `./.hermes/plugins/` (opt-in), then pip entry points. Bundled
   wins; for memory-fabric, `$HERMES_HOME/plugins/memory-fabric/` is **the**
   copy.
2. Alias: `plugins/memory/__init__.py:104` `_module_name()` — the deploy DIR
   itself is imported as a package named
   `_hermes_user_memory.memory-fabric__source_<sha256(str(resolved_dir))[:16]>`
   (path-hash salt; sibling homes/sources cannot collide).
3. Package load: `plugins/plugin_loader.py:254` `load_plugin_module()` /
   `:303` `_load_plugin_module_locked()` — loads `plugin_dir/__init__.py` and
   then every root `*.py` as `<alias>.<stem>` siblings, bound onto the package
   (`setattr(mod, stem, sub_mod)`). This is why the FLAT layout resolves the
   manifest target `register_memory_provider: memory_fabric.controller:...`
   via the plugin's own `register(ctx)`; the dotted manifest string is
   descriptive, registration is captured through the collector
   (`plugins/memory/__init__.py:376` `_load_provider_from_dir`).
4. CLI seam: `plugins/memory/__init__.py:626` `discover_plugin_cli_commands()`
   — imports ONLY `cli.py` (as `<alias>.cli`) during argparse setup and calls
   its `register_cli(subparser)`. So the `hermes memory-fabric` subparser is
   built from the DEPLOYED `cli.py`, never from this checkout.
5. A second, cosmetic path also scans the same dir: the generic agent-plugin
   manager (`hermes_cli/plugins_loader.py:822` `_directory_module_name` →
   `hermes_plugins.memory_fabric`, `:841` `_load_directory_module`); it does
   not serve the CLI or provider.

## 2. Deploy-lag: MEASURED state on 2026-12-01

The deployed copy predates today's merged product commits
(MFP-022 `1624109`/`9a05350`, MFP-023 `3e3106b`, MFP-024 `f3efa1a`; deploy
mtimes 06:24):

- `grep -c -- '--fabric-profile' ~/.hermes/plugins/memory-fabric/*.py` →
  **0 hits in all 13 files** (worktree HEAD cli.py: 10 hits).
- The MFP-023 refusal copy is absent from the deployed cli.py
  (`grep 'is not a memory-fabric command'` → rc 1, no match).
- `diff` deployed vs HEAD: cli.py differs by 241 changed lines; client.py is
  missing the MFP-024 loopback-proxy block; plugin.yaml missing the MFP-022
  profile-description rewrite. 11 of 13 modules byte-identical.

## 3. The launcher refusal: which layer failed

MEASURED (read-only controls):

- `hermes memory-fabric --fabric-profile coding status` → exit 2:
      hermes memory-fabric: 'coding' is not a `hermes memory-fabric` command.
      Did you mean: config?
      Run `hermes memory-fabric --help` to see all commands.
- `python3 -m memory_fabric.cli --fabric-profile coding status` (this
  checkout) → exit 0, JSON with `"profile": "coding"`.
- `hermes memory-fabric status` (no flag, deployed copy) → exit 0, JSON
  `status ok` — the launcher finds and serves the plugin CLI today; only the
  flag surface is broken.

Layer attribution (both MEASURED components):

1. **Message layer = Hermes core parser, not the plugin.** The text comes from
   `hermes_cli/_parser.py:356` `HermesArgumentParser._check_value` (`:365`):
   an argparse `_SubParsersAction` choice check prints
   `'{prog}: '{value}' is not a `{prog}` command.'` plus a `difflib`
   suggestion ('coding' ≈ 'config'). Core has NO knowledge of
   `--fabric-profile` (`grep -rn fabric-profile <core>/hermes_cli` → 0 hits),
   so core does not strip or claim this flag (unlike bare `--profile`, which
   core pre-parses — the documented MFP-022 seam).
2. **Cause layer = the stale deployed copy.** The `hermes memory-fabric`
   subparser's argv surface is `_build_parser` of the DEPLOYED cli.py
   (`~/.hermes/plugins/memory-fabric/cli.py:825`), which declares no
   `--fabric-profile` argument. With `--fabric-profile coding status`, argparse
   cannot bind the unknown option, so `coding` falls into the `command`
   positional and fails the subcommand-choice check with the exit-2 refusal
   above. The worktree's MFP-022-era cli.py (`:992` `_build_parser`) DOES
   declare `--fabric-profile`, so the same argv parses cleanly once the deploy
   copy is refreshed.

HYPOTHESIS (AC3, foreman verifies post-refresh): after re-copying HEAD into
the deploy dir, `hermes memory-fabric --fabric-profile coding status` exits 0.
Nothing measured here contradicts it; nothing here proves it.

## 4. Root cause

MEASURED: no refresh step exists anywhere in the install/merge flow. README's
Install section documents a one-time `cp -a` (README.md "Install"), and no
script, CI step, or post-merge hook re-syncs the deploy directory. Today's
merges (MFP-022/023/024) therefore never reached the served copy: deploy lag is
a missing durable *update path*, not a loader defect. The launcher's flag-split
behavior (this file §3) is correct as designed; it just exposes the stale copy.

## 5. Durable fix (delivered with this row)

- `scripts/sync_plugin_deploy.py` — read-only `verify` (default) and `--apply`
  re-copy of `plugin.yaml` + `memory_fabric/**` (flattened, `__pycache__`
  excluded) into `~/.hermes/plugins/memory-fabric/`, JSON output, exit 0/1/2.
  Run it after every release merge; `--apply` then a verify-again gives the
  AC2 byte-equality receipt (`files[].state == "same"` for every path).
  **Checkout-only:** this script ships in neither the wheel nor the sdist, so
  running it requires a git clone of this repository
  (https://github.com/get-h3/memory-fabric).
- Prune (MFP-029, `--apply --prune`) — deletes deploy files that no source
  file maps to (a module deleted from `memory_fabric/` upstream no longer
  lingers at the deploy root, where the launcher keeps importing it). Safety
  defaults:
  - Prune NEVER runs without the explicit `--prune` flag, and `--prune`
    requires `--apply` — `--prune` alone exits 2 with nothing deleted. Plain
    `--apply` stays copy-only and only reports the extras it would prune.
  - Every removed path is listed in the report's `pruned` array, in the same
    JSON object as everything else (empty array when there was nothing to
    delete) — a removal that is not listed cannot happen.
  - The pruned set is exactly the parity report's `extras` set (`.pyc`/`.pyo`
    bytecode stays untouched); a stale extra now also makes `verify` (and
    plain `--apply`) report `status: mismatch` / exit 1 instead of claiming
    parity while the stale module is still loaded.
- `tests/test_sync_plugin_deploy.py` — pytest coverage of verify/apply/flattening/
  cache-exclusion/failure modes plus prune (stale file removed and listed; default
  run keeps it; `--prune` without `--apply` deletes nothing) against throwaway
  trees (the suite never touches the live deploy dir).
- README "Update / refresh (deploy parity)" section points at the helper.

## 6. Post-merge deliverable (mandatory, foreman)

Every code-merge wave on this repo MUST end with the deploy refresh before the
close is reported — a merge to the repo does not touch the served copy, and
skipping this step is how the MFP-027 class recurs (it did on 2026-12-01,
filed as MFP-027-R2). Checkout-only: the sync script ships in neither the
wheel nor the sdist, so both steps below run from a git clone of this
repository (https://github.com/get-h3/memory-fabric).

1. `python3 scripts/sync_plugin_deploy.py --apply` against
   `~/.hermes/plugins/memory-fabric`.
2. Verify parity: `python3 scripts/sync_plugin_deploy.py` -> `status: ok`,
   zero `unequal` files, 15/15 byte-equal.
3. Probe the real launcher surface: `hermes memory-fabric --fabric-profile
   coding status` -> exit 0, `status: ok`, `profile: coding`.
4. Record the receipt — named `foreman_post_merge` in the wave manifest and a
   `boardctl event` on the closing activity (greppable `post-merge deliverable`
   + deploy refresh note), so the closeout is auditable, not memory-dependent.

Receipt of the 2026-12-01T20:4xZ recovery refresh (tick
memory-fabric-foreman-2026-12-01-20-41-00): stale deployed `cli.py` sha256
`87862b79…` (blob `45c78a555…`, last refresh MFP-027 @43380ea) replaced by the
repo HEAD `6e84cb28…` copy; `sync_plugin_deploy.py` verdict `status: ok`,
15/15 `same`, 0 `unequal`; live probe exit 0 `status: ok / profile: coding`.

## 7. Automated check (MFP-053)

The §6 refresh is a manual deliverable, and a manual deliverable is exactly how
the drift class recurred on 2026-12-05→12-06 (14 mismatched files until a manual
refresh). Two automated surfaces now make the next drift loud instead of silent:

### Host wrapper — `scripts/check_deploy_parity.sh`

Runs `scripts/sync_plugin_deploy.py` in verify mode (read-only, never
`--apply`) against `~/.hermes/plugins/memory-fabric` by default. Like the sync
script itself, the wrapper is checkout-only — it ships in neither the wheel
nor the sdist, so these commands require a git clone of this repository:

    bash scripts/check_deploy_parity.sh                 # verify the live deploy dir
    bash scripts/check_deploy_parity.sh --deploy-dir DIR

Exit 0 = parity; nonzero = drift (status mismatch or a nonzero verify exit).
`--help` prints usage. The wrapper is the local counterpart of the CI job
below — run it (or wire it into the post-merge step) after every product merge.

### CI job — `deploy-parity` in `.github/workflows/ci.yml`

Same triggers as the rest of the workflow (push to main, PRs,
workflow_dispatch). Hosted runners have no `~/.hermes/plugins/` deploy dir, so
the job proves the check itself rather than the live box:

- **Leg A (bootstrap parity):** `sync_plugin_deploy.py --apply --prune
  --deploy-dir "$RUNNER_TEMP/deploy"` from the clean checkout, then verify
  against that same dir — must report parity. Catches sync-script/mapping
  regressions (unmapped modules, missing `plugin.yaml`).
- **Leg B (negative control — the falsifier):** corrupt one file in the temp
  deploy dir (append a byte) and verify again — must exit nonzero. If the
  corrupted tree still verifies as parity, the check is broken and the job
  FAILS. No warning-only steps: any leg misbehaving fails the run.

### Escape hatch — `.deploy-parity-exception.json` (tracked, repo root)

For intentional divergence (a deliberate, temporary deploy-side change). When
present, parseable, and its `"until"` date (ISO) is in the future, the wrapper
skips the check with a loud one-line notice naming the marker and its expiry,
and exits 0. An expired or corrupt marker never silences anything — the strict
check runs anyway (fail toward strict). Deleting the marker re-enables the
strict check; the hatch cannot be silenced by deletion. Leg A/Leg B in CI are
unaffected by the marker (they bootstrap their own temp deploy dir).

## 8. Served-surface staleness (MFP-066) — what file parity CANNOT see

File parity proves the DEPLOY COPY matches this checkout. It does NOT prove
anything about what sessions actually get: the Hermes api_server gateway
snapshots the plugin tool surface at PROCESS START. Refreshing
`~/.hermes/plugins/memory-fabric/` does not refresh an already-running
gateway — a gateway that started before the refresh keeps serving the OLD
tool list to every new session until it is RESTARTED. A byte-equal deploy
copy and a stale served surface coexist silently.

MEASURED on 2026-12-08: gateway pid 2312001 started 2026-12-05 09:13:55
EST, while the deploy copy's surface-defining files (`plugin.yaml`,
`tools.py`) were refreshed 2026-12-05 14:27–15:16 EST (the CRUD tool
landing). File parity reported OK, yet a fresh census session saw only 4 of
the 10 advertised tools (`fabric_status`, `fabric_mount`, `fabric_unmount`,
`fabric_write`); the new verbs `fabric_reslice`, `fabric_remember`,
`fabric_update`, `fabric_forget`, `fabric_recall`, `fabric_budget` were
unreachable from every session. The ONLY fix is a gateway restart
(OWNER-GATED) — re-copying, re-verifying, or re-probing file parity cannot
reach it.

### Probe — `scripts/check_served_surface.py`

Compares the ADVERTISED set (parsed from the deploy copy's `plugin.yaml`
`provides_tools`) against the SERVED set (a fresh throwaway `hermes -z`
census session reporting its directly bound `fabric*` tools), plus a
gateway-process-age signal (pid start-time vs the deploy copy's
`plugin.yaml`/`tools.py` mtimes — corroboration only; file mtimes cannot
name missing tools, so age alone never fails the check):

    python3 scripts/check_served_surface.py                     # live census
    python3 scripts/check_served_surface.py --served-file F     # fixture arm
    python3 scripts/check_served_surface.py --plugin-yaml P --gateway-pid PID

Exit classes, fail closed (never infer):

- `0` — served covers every advertised tool.
- `1` — SHORTFALL: the census session is missing advertised tools; stdout
  (one JSON object) names each MISSING tool.
- `2` — INDETERMINATE: the census transport failed (hermes missing/nonzero
  exit/timeout, or unparseable/empty census output, or unreadable
  fixture). Never reported as a shortfall and never as parity — an empty or
  unreadable answer is not evidence of absence.
- `3` — usage error (bad arguments, unreadable manifest).

Gateway identity and ambiguity disclosure (MFP-071): on a host where
`pgrep -f "gateway run"` matches more than one process, the age signal is
SKIPPED — but never silently. The stdout JSON then carries `gateway_pids`,
`gateway_identities` (pid + `--profile <name>` vs default api_server,
classified from each process's `/proc/<pid>/cmdline`) and an `age_notes`
entry stating the count, the pids, and the `--gateway-pid PID` escape
hatch. `census_gateway_pid` names the default-profile gateway a fresh
`hermes -z` census session would be served by when exactly one such
candidate exists, so the operator knows which process the served set
describes. A shortfall payload additionally carries a `remediation`
object: the documented fix (restart the gateway so it re-snapshots
`provides_tools`, per the restart requirement below) plus the candidate
gateway process(es) to restart.

### Wrapper wiring — `check_deploy_parity.sh`

The served-surface probe runs AFTER the file-parity step. It is auto-enabled
on the default live run (`bash scripts/check_deploy_parity.sh`, which
targets `~/.hermes/plugins/memory-fabric`) and can be forced with
`--served-surface`. Throwaway `--deploy-dir` trees (tests, CI) skip the leg:
they have no gateway to census. The wrapper propagates the probe's exit
class — shortfall (1) and indeterminate (2) both fail the wrapper, loudly
and distinctly.

### Restart requirement (the operational rule)

When this probe reports a shortfall, the deploy copy is fine and the fix is
always the same: restart the gateway process so it re-imports the plugin and
re-snapshots `provides_tools`. Until that restart, every new tool or verb
added to `provides_tools` + `tools.py` is dead weight for sessions — and the
post-merge deliverable (§6) is not complete, no matter what file parity
says. Evidence for the 2026-12-08 stale-gateway finding lives in
`.coding-hermes/evidence/MFP-066/`.
