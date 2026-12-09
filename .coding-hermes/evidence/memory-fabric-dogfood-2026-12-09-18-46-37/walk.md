# Dogfood walk — tick memory-fabric-dogfood-2026-12-09-18-46-37 (fire 1)

Lane: memory-fabric-dogfood. Target: /home/kara/memory-fabric-plugin (the lane's stand-in
workdir /home/kara/.hermes/stand-in/dogfood/memory-fabric is empty by design; the canonical
board is the repo's .coding-hermes/board/tasks.jsonl).
Tested HEAD: 5a43ab6ca47e7be8bffcca34c3e37f482546a2da (2026-12-09T13:34:30-05:00).
Product delta since fire 2 of tick 2026-12-09-12-19-23 (354eab8): NONE —
`git diff --stat 354eab8..HEAD -- . ':!.coding-hermes'` is empty; the three intervening
commits are board/releng records only.

## Family census (before interaction)

GET http://127.0.0.1:9090/api/v1/projects (743 rows, paged 4x200):
- memory-fabric-dogfood  enabled  cooldown 21600  (this lane)
- memory-fabric-foreman  enabled  cooldown 7200   admission_mode=tasks  (governing lane: ENABLED)
- memory-fabric-pm       enabled  cooldown 21600
- memory-fabric-releng   enabled  cooldown 21600
- memory-fabric-sync     enabled  cooldown 21600
- memory-fabric-qa       enabled=false
  disabled_reason="failure rate 90.1% (73/81 ticks, window 100, threshold 0.90)"
  (satellite parked on an automatic threshold — not a target disablement; quoted verbatim)

## Why this arm and not another re-run

Fire 1 today (05:43) walked the artifact-install path from the wheel in a scratch HOME plus
the deploy-parity/served-surface probes; fire 2 (12:19) re-drove those three probes over the
MFP-071 delta. Product code has not moved since. The one documented surface neither fire
touched — and that no row on the board covers — is the README **CLI block**: the
`hermes memory-fabric` subcommands, their exit-code contract, `--config-root`, `--fabric-profile`
and the `--memory-tags` declaration form. This walk drove exactly that surface, read-only
against live state: every write went to /home/kara/.hermes/cache/scratch/mf-cli-1846 (a scratch
config root). Live config, live pending-tags and the board were not touched by any probe.

## Commands and results (raw JSON in this directory)

Working, contract-clean:

| command | rc | wall | stdout |
|---|---|---|---|
| `hermes memory-fabric status` x3 | 0 | 2.771 / 2.626 / 2.765 s | one JSON object (ok, status, config_root, settings, stats, state) |
| `hermes memory-fabric config show` x2 | 0 | 2.691 / 3.124 s | one JSON object, layers L2-project/L3-task/L-file |
| `hermes memory-fabric receipt` x2 | 1 | 3.540 / 3.573 s | one JSON object, status=unavailable code=NO_RECEIPT_SOURCE (documented day-one honest) |
| `hermes memory-fabric --config-root DIR status` (empty DIR) | 0 | 2.62 s | one JSON object, manifest defaults |
| `hermes memory-fabric --config-root DIR config set base_url http://duckbrain.local:3000` | 0 | 2.58 s | one JSON object, settings_source=file-config-root, writes DIR/settings.json |
| `hermes memory-fabric --config-root DIR config set bogus_key x` | 2 | 2.74 s | one JSON object, CONFIG_KEY_UNKNOWN, known=[base_url, api_key_env, profile, enabled] |
| `hermes memory-fabric --config-root DIR config set base_url sk-…` | 2 | 3.17 s | one JSON object, CONFIG_VALUE_INVALID (URL validation fires first; still rc 2) |
| `hermes memory-fabric --config-root DIR --fabric-profile coding status` | 0 | 2.68 s | one JSON object |
| `hermes memory-fabric --profile coding status` (bare Hermes profile) | 1 | 0.82 s | stderr: `Error: Profile 'coding' does not exist. Create it with: hermes profile create coding` — matches the documented refusal verbatim |
| `hermes memory-fabric --bogus-flag status` | 2 | ~0.4 s | Hermes launcher usage on stderr (no session started) |
| `hermes memory-fabric --config-root DIR config set base_url http://10.255.255.1:3000` then `status` | 0 | 2.51 / 2.61 s | ok, available=true → confirms the doc's "status never probes the network" |
| `.venv/bin/python -m memory_fabric.cli --config-root DIR --memory-tags project=memory-fabric,mode=dogfood` | 0 | 0.16–0.18 s | one JSON object with nonce, writes 0600 DIR/pending-tags/<nonce>.json |
| `hermes memory-fabric --config-root DIR --memory-tags project=…,mode=… status` | 0 | <5 s | one JSON object with nonce (the shape MFP-036's AC3 pins) |

BROKEN — the README's documented `--memory-tags` form (see filed MFP-036-R2):

```
hermes memory-fabric --config-root /home/kara/.hermes/cache/scratch/mf-cli-1846/cfg \
    --memory-tags project=memory-fabric,mode=dogfood
→ rc 0, 54.55 s, stdout = interactive Hermes session banner ("Available Tools",
  "Welcome to Hermes Agent! Type your message or /help for commands.") ending in
  "Shutting down… (finalizing session)" — model line glm-5.3-flash: a real LLM
  session was opened. stderr: "Warning: Input is not a terminal (fd=0)".
  No JSON. No pending-tags file written under the config root.
```

The same argv string with a trailing `status` subcommand prints the nonce JSON and writes
the 0600 pending file, so the capability works; only the documented (subcommand-less)
shape misroutes. README CLI block, line 213, prints the subcommand-less shape:

```
hermes memory-fabric --memory-tags project=memory-fabric,mode=foreman   # declare tags (single-use nonce, 300s TTL)
```

Observed but deliberately NOT filed (judgment, disclosed):

1. `config set layer.L2-project.ceiling 1100` on a config root that has no `coding.yaml`
   exits 1 CONFIG_NOT_FOUND; the adjacent README example (`config set base_url …`) exits 0 on
   the same root because it writes only `settings.json`. The refusal carries an exact
   copy-pasteable `cp <template> <root>/coding.yaml` hint, so a user is one command from
   fixed — a doc-ordering nit, not a defect worth a row.
2. `hermes memory-fabric config show` on an empty root reports `layers: []` with
   `config_error: profile config not found` — honest and consistent with the rows above.

## Perf (Step 2b) — measured, no PERF row

Headline cheap operation (`hermes memory-fabric status`, the thing a user runs first):

- warm: 2.626 / 2.765 / 2.771 s (n=3, same host, live config root)
- fresh root: 2.62 s
- `config show`: 2.691 / 3.124 s; `receipt`: 3.540 / 3.573 s
- launcher floor (`hermes --version`): 0.42 / 0.51 / 0.46 s
- plugin-only floor (`python -m memory_fabric.cli status`, same tree, same config root by
  `--config-root`): 0.16 / 0.16 / 0.18 s

So ~2.2–2.4 s of the 2.6 s is Hermes launcher/plugin-dispatch import cost, not plugin work;
the plugin's own read path is 0.17 s. Nothing here is slow enough that a user would change
behaviour, and the excess is not this repo's to fix, so no PERF row and no profile was taken.
The one wait a user DOES feel is the misroute above: 54.55 s plus a paid session, which is
filed as part of MFP-036-R2 rather than as a perf claim.

## Rows filed

- MFP-036-R2 (P2, recurrence of MFP-036) — README's subcommand-less `--memory-tags form
  starts a paid Hermes chat session, rc 0, no nonce.
- MFP-072 (P3) — `--config-root` reports `settings_source: file-config-root` on a root that
  holds no settings or profile file; `config show` prints that label next to
  `config_error: profile config not found` in the same payload.

No code, no row status, no visibility or credential change. No wave composed (WAVE_BUDGET 2
unused: this lane files findings, it does not dispatch).

## Install leg host receipt (added 19:06Z, after the first commit)

`bash ~/.hermes/scripts/bunker-qa.sh status` → 2026-12-09T19:06:59Z, server bunker-mvp,
`bunkerd=active docker=yes act=no uidmap=yes`, rc 0. The leg COULD have run; it was
deliberately not re-run on a byte-identical product tree (see above). Raw receipt:
bunker-status-20261209T190659Z.txt. No install-green claim for this tick: fire 2 of today
already ran the full 31-cell battery at 354eab8 against a product that has not changed
since (evidence: ../memory-fabric-dogfood-2026-12-09-12-19-23/), and MFP-061 remains the
open skip row — re-running a battery over byte-identical product code would be a
  duplicate, not a pass.
