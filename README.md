# Memory Fabric Plugin (H3) — memory client

First consumer of the DuckBrain memory substrate. Owns layer logic: controller,
rules, triggers, load/unload tracking, file-backed slices, presentation shim.

Design authority: ~/duckbrain/docs/design/ (handbook HMF4 rev v0.4.3, protocol
doc memory-fabric-protocol-mvp.md — the stable wire + config model + MVP cut).
Board: .coding-hermes/board/tasks.jsonl (MFP-*). Two-system ruling: this repo
never implements storage; DuckBrain never implements layers.

## Install

The supported v0.1.0 artifacts, built and inventory-checked by
`scripts/release.sh` (full contract: [`docs/releases.md`](docs/releases.md)):

| artifact | install command | manifest path inside |
|---|---|---|
| `memory_fabric-0.1.0-py3-none-any.whl` | `uv pip install memory_fabric-0.1.0-py3-none-any.whl` | `memory_fabric-0.1.0.data/data/plugin.yaml` |
| `memory_fabric-0.1.0.tar.gz` | `pip install memory_fabric-0.1.0.tar.gz` | `memory_fabric-0.1.0/plugin.yaml` |

Both artifacts carry the Hermes plugin manifest `plugin.yaml` and the MIT
`LICENSE`; a build that omits either fails the release inventory check.

The project is licensed under the MIT License (`LICENSE` at the repository
root; `pyproject.toml` declares `license = "MIT"`).

Hermes loads a memory provider from a plugin DIRECTORY whose root holds
`__init__.py`, `cli.py`, `config.py`, … flat (same shape as the bundled
`plugins/memory/byterover/`). Whether the package came from one of the
artifacts above or a source checkout, activate it as that directory — the
manifest is the same `plugin.yaml` the artifacts carry.

### Activate from an artifact install (wheel / sdist)

If you installed the wheel (or the sdist — `pip` builds it into the same
wheel and lays it out identically), the artifact does NOT place anything in
`~/.hermes/` for you. Inside the venv you installed into:

- `plugin.yaml` lands at the VENV ROOT (`<venv>/plugin.yaml` — the wheel
  carries it as `memory_fabric-0.1.0.data/data/plugin.yaml`, and the
  installer unpacks data files at the install prefix);
- the package itself lands at
  `<venv>/lib/python3.12/site-packages/memory_fabric/` (the project pins
  `requires-python = ">=3.12,<3.13"`, so the interpreter segment is always
  `python3.12`).

Hermes discovers plugins only from its plugin directory, so copy both pieces
there (verbatim — the trailing `/.` on the first line flattens the package):

    mkdir -p ~/.hermes/plugins/memory-fabric/
    cp -a <venv>/lib/python3.12/site-packages/memory_fabric/. ~/.hermes/plugins/memory-fabric/
    cp <venv>/plugin.yaml                                     ~/.hermes/plugins/memory-fabric/

Afterwards `hermes plugins list` must show the plugin as a user install:

    name: memory-fabric    source: user    version: 0.1.0    status: not enabled

`not enabled` is the expected resting state — the provider activates with the
`hermes memory setup` / `hermes config set memory.provider memory-fabric`
step below. A missing `memory-fabric` row means the copy did not produce the
flat layout above (the plugin directory root must hold `__init__.py` and
`plugin.yaml` side by side).

### Activate from a source checkout

    git clone <repo> /tmp/memory-fabric
    cp -a /tmp/memory-fabric/memory_fabric/. ~/.hermes/plugins/memory-fabric/
    cp /tmp/memory-fabric/plugin.yaml        ~/.hermes/plugins/memory-fabric/

Then activate it (one memory provider per profile):

    hermes memory setup                     # guided: picks memory-fabric
    hermes config set memory.provider memory-fabric   # or directly

`plugin.yaml` declares `name: memory-fabric`,
`register_memory_provider: memory_fabric.controller:MemoryFabricProvider` and
`register_cli: memory_fabric.cli:register_cli`. `memory_fabric/cli.py` resolves
its siblings through the package it was loaded into, so it works both from this
checkout and from the flat installed directory.

### Update / refresh (deploy parity)

The install above is SNAPSHOTTED: the launcher serves the plugin from the flat
directory, and nothing re-copies it when the repo moves. Stale deploys surface
as launcher refusals for flags the checkout understands (MFP-027: after the
`--fabric-profile` merge the served copy still lacked it, so
`hermes memory-fabric --fabric-profile coding status` failed with
`'coding' is not a `hermes memory-fabric` command.` while
`python -m memory_fabric.cli --fabric-profile coding status` worked).
Mechanism and evidence: `docs/deploy-parity.md`. After every release merge,
refresh and verify (read-only unless `--apply`):

**Checkout-only:** the `scripts/` helpers ship in neither the wheel nor the
sdist, so this command requires a git clone of this repository
(https://github.com/get-h3/memory-fabric). An artifact-only install (wheel or
sdist) cannot run it.

    python3 scripts/sync_plugin_deploy.py            # verify parity, exit 0 when equal
    python3 scripts/sync_plugin_deploy.py --apply    # re-copy, then verify again
    python3 scripts/sync_plugin_deploy.py --apply --prune  # also delete stale deploy-only files (requires --apply; lists every removed path)

A verify run prints one JSON object; every `files[].state` reported `same`
against merged HEAD is the byte-equality receipt. User config
(`~/.hermes/memory-fabric/`) is never touched.

## Setup — the live profile

Configuration is USER DATA, never plugin-tree data:

    ~/.hermes/memory-fabric/<profile>.yaml        # live, git-backed, you edit this
    memory_fabric/defaults/<profile>.yaml         # shipped template only — never edited

    mkdir -p ~/.hermes/memory-fabric
    cp memory_fabric/defaults/coding.yaml ~/.hermes/memory-fabric/coding.yaml

`MEMORY_FABRIC_CONFIG_ROOT` overrides the directory (tests, second machine).
A plugin update replaces files under the plugin directory, so a profile living
there would be silently clobbered — the loader never reads the template as live
config, and `backup_paths()` covers the live path only.

Settings Hermes stores as plugin settings (all non-secret): `base_url`
(`http://127.0.0.1:3000`), `api_key_env` (the NAME of the env var holding the
key, default `DUCKBRAIN_FABRIC_API_KEY` — never the key), `profile` (`coding`),
`enabled` (`true`; `false` parks the provider with no I/O). The key itself lives
in the environment (`~/.hermes/.env`); this plugin never writes, logs, or echoes
a secret value.

Inside a Hermes core session those settings live in Hermes' own plugin-settings
store. When you pass `--config-root DIR` (or export `MEMORY_FABRIC_CONFIG_ROOT`),
`config set` instead writes a file-backed store at `DIR/settings.json` — beside
the profile YAMLs, never in the plugin tree — and `config show` / `status` read
it back. The second-machine / tests path works from a plain shell with no Hermes
process, but reading profile YAML requires PyYAML in that Python environment.
Install it with `pip install pyyaml` before running `python -m memory_fabric.cli`.
A stored entry whose key is secret-shaped is never
surfaced in any output; only the whitelisted non-secret settings are read back.
With neither a Hermes core nor an explicit config root, `config set` refuses with
`CONFIG_STORE_UNAVAILABLE` and names both the requirement and a working command.

### Proxy behavior (MFP-024)

The wire speaks plain HTTP(S) through Python's stdlib `urllib`, which honors
`HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` with NO loopback exception — a
self-hosted daemon would silently break behind any proxy env (a dead proxy
included). This plugin therefore splits the two setups deterministically:

- loopback targets (`127.0.0.1`, `::1`, `localhost` — the default
  `http://127.0.0.1:3000`) always connect DIRECTLY; proxy environment
  variables are ignored for them, no `NO_PROXY` entry needed;
- every other host keeps urllib's default behavior: environment proxies are
  honored and `NO_PROXY` still excludes hosts.

Self-hosted setups need no proxy configuration; a remote DuckBrain host is
proxied exactly as your environment directs.

## Per-project token mint and live wire proof

The shipped pilot token is scoped to `fabric-pilot`; it cannot mount another
project's namespace. Mint a writer token for EACH project namespace, substituting
the project name below. Keep the one-line mint result outside the repository and
private (`umask 077` creates the redirect target as mode 600); never commit it.
`duckbrain token list --json` prints scope metadata, never token secrets.

There are two supported mint forms. The preset grants the four fabric tables but
NOT `memories`, so it cannot perform the optional bootstrap write. That preset
gap is tracked separately as MFH-008 on the DuckBrain side; this client does not
silently widen it.

    umask 077
    duckbrain token create --name=mf-probe --fabric-writer --namespace=memory-fabric-foreman --expires-in=30d --json
    duckbrain token list --json | jq -e '.. | objects | select(.name? == "mf-probe" and .roles? == ["writer"] and .namespaces? == ["memory-fabric-foreman"]) | {name,roles,namespaces,tableGrants,expiresAt}'

The verification command exits 0 and prints a metadata object whose `roles` is
`["writer"]`, whose `namespaces` is exactly `["memory-fabric-foreman"]`, and
whose four `tableGrants` are rw. The second form is the working read+write path:
it grants those fabric tables plus `memories` explicitly.

    umask 077
    duckbrain token create --name=mf-probe-rw --namespace=memory-fabric-foreman --role=writer --table-grant=fabric_binding=rw --table-grant=fabric_mounts=rw --table-grant=fabric_receipts=rw --table-grant=fabric_records=rw --table-grant=memories=rw --expires-in=30d --json > ~/.config/duckbrain/mf-probe-rw-token.json
    duckbrain token list --json | jq -e '.. | objects | select(.name? == "mf-probe-rw" and .roles? == ["writer"] and .namespaces? == ["memory-fabric-foreman"] and .tableGrants.memories? == "rw") | {name,roles,namespaces,tableGrants,expiresAt}'

That verification exits 0 and prints the same scoped metadata with all five
`tableGrants` rw. The optional bootstrap records the diagnostic mint/probe
procedure as a `raw_note`, not a finished unit of work. It does not provide
mount content under the shipped coding profile: that profile selects `completed`
and `prd` records. A fresh namespace needs separately seeded matching records
before the probe can report a nonempty mount. Source and task id `MFH-009`
stay on the diagnostic record.

**Checkout-only:** `scripts/probe_live_wire.py` ships in neither the wheel nor
the sdist; the commands below require a git clone of this repository
(https://github.com/get-h3/memory-fabric).

    python3 scripts/probe_live_wire.py --bootstrap memory-fabric-foreman
    python3 scripts/probe_live_wire.py memory-fabric-foreman

The exact final command exits 0 and prints one JSON object with
`"status":"ok"`, `"namespace":"memory-fabric-foreman"`, `"scoped":true`,
`"mounted":1` or greater, and `"prefetch_chars"` greater than zero. Neither
output contains the token. Override the default token file with
`--token-file PATH` or `DUCKBRAIN_FABRIC_TOKEN_FILE=PATH`. Both probe operations
use the real `apply_mounts` and prefetch paths; bootstrap writes a real record,
and its JSON reports `bootstrap.record_id` and `bootstrap.action` (`created` or
`unchanged`). Every probe run writes real mount/receipt records for its
throwaway session.

## CLI

    hermes memory-fabric status                    # availability, parked state, stats
    hermes memory-fabric config show               # live path, layers, non-secret settings
    hermes memory-fabric config set base_url http://duckbrain.local:3000
    hermes memory-fabric --config-root DIR config set base_url http://duckbrain.local:3000
    hermes memory-fabric config set layer.L2-project.ceiling 1100
    hermes memory-fabric receipt                   # audit view (typed "unavailable" today)
    python -m memory_fabric.cli --memory-tags project=memory-fabric,mode=foreman   # declare tags (single-use nonce, 300s TTL)

Use the module form for a tag declaration without a subcommand. The Hermes
launcher can instead start chat for the subcommand-less form; with an explicit
config root, use `python -m memory_fabric.cli --config-root DIR --memory-tags project=memory-fabric,mode=foreman`.
The module must be installed in the Python environment used for this command.

Where a session's `project` / `mode` / `grade` actually come from — the four arrival layers, their
precedence, the fail-closed rules and the exact commands — is documented in
[docs/tag-arrival.md](docs/tag-arrival.md).

Selectable memory profiles (MFP-045) — the named preset set (coding / review /
ops / research), the call > lane > default precedence, declared budgets, write
policy and the `fabric_reslice` tool — are documented in
[docs/profiles.md](docs/profiles.md).

Record-scale and retention governance (MFP-046) — byte caps, revision caps and
the receipted compaction policy, retention classes with TTL dry-run plans,
tombstone vs owner-approved hard delete, namespace caps, the per-class storage
cost table and the read-only `fabric_budget` tool — are documented in
[docs/retention.md](docs/retention.md).

Two profile namespaces share a name — `--fabric-profile` selects ours:

    hermes memory-fabric --fabric-profile coding status      # fabric config profile (~/.hermes/memory-fabric/coding.yaml, or DIR with --config-root)
    hermes --profile <hermes-profile> memory-fabric status   # Hermes live profile (~/.hermes/profiles, Hermes' own selector)

`--fabric-profile NAME` resolves `<config-root>/<NAME>.yaml` and wins over the
stored `profile` setting for that invocation. The bare `--profile` belongs to
Hermes itself under the `hermes` launcher: it is pre-parsed as a Hermes live
profile and stripped from argv before this plugin CLI runs, which is why a
fabric profile name (`--profile coding`) is refused there with
`Profile '<name>' does not exist. Create it with: hermes profile create …`.
`--profile NAME` stays a compatibility alias of `--fabric-profile` for the
standalone entry (`python -m memory_fabric.cli …`), where nothing claims it.

Every command prints exactly ONE JSON object; exit 0 on success, 1 when the
answer is a typed refusal (unavailable/error), 2 when the arguments are refused
(unknown key, secret-shaped value). `status` never probes the network — a
configured-but-unreachable backend is normal, reported as `available: false` with
a reason. `config set` accepts only the four settings above plus
`layer.<id>.ceiling` / `layer.<id>.floor`, validates the rewritten profile through
the loader before keeping it, and refuses anything secret-shaped.

`receipt` is day-one honest: this plugin keeps no receipt ledger (two-system
law), so with no durable receipt source configured it reports
`{"status":"unavailable","code":"NO_RECEIPT_SOURCE"}` rather than inventing rows.

Health auditing: `scripts/memory_fabric_watchdog.py` audits the change feed +
receipts and prints one JSON verdict (exit 0 healthy / 2 alarm / 3 non-verdict)
— signals, thresholds, feed-establishment policy, markers and the exit-code
table live in [docs/monitoring.md](docs/monitoring.md). **Checkout-only:** the
watchdog ships in neither the wheel nor the sdist; running it requires a git
clone of this repository (https://github.com/get-h3/memory-fabric).

## Disabled / parked

`enabled=false` (or `plugins.disabled` listing the plugin) is deterministic and
does nothing on the wire:

    $ hermes memory-fabric status
    {"status":"parked","ok":true,"provider":"memory-fabric","reason":"plugin disabled"}

## Releases

The repository owns its release contract: `scripts/release.sh` (dry-run by
default), `CHANGELOG.md`, and [`docs/releases.md`](docs/releases.md). A dry run
builds the sdist/wheel outside the tree and runs the bare-container gate; it
creates no tag. See `docs/releases.md` for the version surfaces and the
authorization rule.
