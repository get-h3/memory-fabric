# Dogfood walk — memory-fabric — tick memory-fabric-dogfood-2026-12-09-12-19-23

Walked at product tip `354eab875310849aceb9fe01b362aa965b93f4a3` (origin/main, fetched this fire)
from a fresh clone `/home/kara/.hermes/cache/scratch/mfp-dogfood-1219/repo`
(`git status --porcelain` = 0 lines at start; HEAD == origin/main).

## Delivery + family census

- This tick label: one `agent.turn_context` at 2026-12-09 07:19:30 local (= 12:19:30Z) under session
  a95000bc-0b49-412e-bc94-0b8979427b80, model morph-dsv41flash-1017; one `messages` stamp in
  state.db at 12:19:29Z, same session. One delivery, no duplicate fire.
- `/api/v1/projects` (743 rows, paged by 200): memory-fabric-dogfood enabled=True (this lane,
  cooldown 21600), memory-fabric-foreman enabled=True (tasks), memory-fabric-pm enabled=True,
  memory-fabric-releng enabled=True, memory-fabric-sync enabled=True,
  memory-fabric-qa enabled=FALSE — auto-parked 2026-12-08T11:03:08Z with
  `failure rate 90.1% (73/81 ticks, window 100, threshold 0.90)`. That is a mechanical park of the
  QA lane, not a target disablement; the governed lane (foreman) and this lane are both enabled, so
  the walk proceeded. Disclosed here rather than treated as a family stop.

## What changed since the prior fire (the arm this fire owes)

Prior fire memory-fabric-dogfood-2026-12-09-05-43-23 measured 2a2863a and filed MFP-071.

    git diff --name-status 2a2863a..origin/main
    M .coding-hermes/board/{events,tasks}.jsonl
    M .coding-hermes/dogfood-log.md
    A .coding-hermes/evidence/memory-fabric-dogfood-2026-12-09-05-43-23/*  (prior fire's own bundle)
    M docs/deploy-parity.md | scripts/check_served_surface.py | tests/test_check_served_surface.py

The only product commit in the delta is edbd481 (merge of 4998813, MFP-071: gateway ambiguity
disclosure in the served-surface probe). 354eab8 is board-only. So this fire drove exactly that
changed behavior through its documented entry points.

## Arm 1 — the probe on this host (two gateways), default path

    cd <fresh clone at 354eab8> && python3 scripts/check_served_surface.py

exit 1, 73.83 s wall, 96 788 KB maxrss. Key fields (full JSON: probe-live.json):

    gateway_pids:        [1408255, 2312001]
    gateway_identities:  ["pid 1408255: profile voice", "pid 2312001: default api_server"]
    age_notes:           ["gateway discovery ambiguous: 2 processes match 'gateway run'
                          (pids 1408255, 2312001); gateway-age signal skipped — pass
                          --gateway-pid PID to disambiguate"]
    census_gateway_pid:  2312001
    census_gateway_identity: "pid 2312001: default api_server"
    gateway_pid/gateway_stale/gateway_start_epoch: null (explained by age_notes)
    status: shortfall; missing: [fabric_reslice, fabric_remember, fabric_update, fabric_forget,
                                 fabric_recall, fabric_budget]
    remediation: {fix: "restart the gateway so it re-snapshots provides_tools (docs/deploy-parity.md
                  §8 restart requirement)", restart_candidates: [pid 2312001, pid 1408255]}

This is exactly what docs/deploy-parity.md §8 (the 14 added lines) promises for the multi-gateway
case. AC1 (disclosed skip, not silent null), AC2 (censused gateway identified) and AC3 (remediation
named) all hold on a real two-gateway host. The shortfall itself is MFP-066 (owner-gated restart,
still blocked), not new.

## Arm 2 — the documented escape hatch

    python3 scripts/check_served_surface.py --gateway-pid 2312001

exit 1, 34.21 s wall. JSON (probe-gwpid.json): gateway_pid 2312001, gateway_identity
"pid 2312001: default api_server", gateway_pids [2312001], gateway_stale **true**,
gateway_start_epoch 1796480035, remediation.restart_candidates narrowed to that one pid. Age signal
populates as AC4 requires.

## Arm 3 — the documented ops wrapper (what CI/ops actually runs)

    bash scripts/check_deploy_parity.sh

exit 1, 41.86 s wall. stdout: "DEPLOY-PARITY OK: deploy copy matches this checkout".
stderr: "SERVED-SURFACE FAIL: live gateway serves a stale plugin-tool snapshot; missing tools are in
the report above (python3 .../check_served_surface.py --plugin-yaml ...)" followed by the full JSON
object, which carries the new `remediation` block verbatim.

Observation (not filed): the human-readable FAIL line still names no restart step; the remediation is
only inside the trailing JSON. MFP-071's AC3 wording is "the probe's (or wrapper's) failure output
names the documented fix", and the probe's payload does, so the row's acceptance is satisfied and no
sibling defect row was minted. The wrapper's own sentence, and the phrase "in the report above" while
the report is printed below it, are cosmetic residue for a future polish pass.

Second observation (not filed): docs §8 says gateway_identities carry "`--profile <name>`"; the live
strings read "profile voice" (no leading dashes). Cosmetic.

## Perf (Step 2b) — measured, nothing filed

Same host, same tree, three runs of the headline operation:

| operation | wall | note |
|---|---|---|
| `python3 scripts/check_served_surface.py` (multi-gateway) | 73.83 s | first run from a fresh clone this fire |
| `bash scripts/check_deploy_parity.sh` (file parity + census) | 41.86 s | second census, warm session |
| `python3 scripts/check_served_surface.py --gateway-pid 2312001` | 34.21 s | third census |

Prior-fire baseline at 2a2863a: 98.9 s wrapper, 168.2 s bare probe, 55.8 s for a bare
`hermes -z "Reply OK"` session. So the current cost is at or below that baseline and the floor is the
census session itself — the design (only a real session proves the served surface), not a regression.
A user waits 35-75 s for a check that cannot be faked without a session. No PERF row: a win nobody can
feel would devalue the real ones. No profile was taken because no number justified one.

## Install leg — fresh isolated battery (not a silent pass)

- Host census: `bash ~/.hermes/scripts/bunker-qa.sh status` → bunker-mvp lead: bunkerd=active
  docker=yes act=no uidmap=yes.
- First launch with `BUNKER_QA_PROJECT_IDENTITY=memory-fabric` was refused BEFORE any cell:
  `TARGET-INVALID: declared identity ... != resolved repository identity 'memory-fabric-plugin'`
  (bunker-qa-launch.log). Relaunched with the resolved identity.
- `BUNKER_QA_PROJECT_IDENTITY=memory-fabric-plugin bunker-qa.sh launch <clone>` →
  agent **088b2253 @ bunker-mvp** (tailscale), ttl 4h, ledger
  /tmp/bunker-qa-evidence-20261209T122609Z-402398.jsonl. Target-binding cell:
  repo identity memory-fabric-plugin (source=origin-remote), verdict=bound.
- Collected ledger: 31 cells, `tested_sha=354eab8…` on every product cell, completion marker
  `~/qa-run.finished` present (empty), `CELLS-DONE` in ~/qa-run.log.
  Tally: **17 OK / 1 PASS / 2 FAIL / 2 UNVERIFIED / 2 SKIPPED / 4 N/A / 2 INFO / 1 WARN**
  (exact cell lines in battery-tally.txt).
  - fresh-install OK (deps installed into a fresh venv on a machine that never saw the repo)
  - lint OK (ruff check . rc=0)
  - tests OK 904/904 (up from 894: the MFP-071 tests)
  - chaos-resource PASS (3 GiB cap), chaos-disconnect INFO (no network dep)
  - chaos-corruption UNVERIFIED / chaos-errorpath INFO — "no start command detected" (library shape)
  - docker_build / compose_config / upgrade / ui-probe N/A (no triggers)
  - docker-deploy + chaos-shutdown SKIPPED (safety gate: live controller host)
  - **ci-pass FAIL / ci-act UNVERIFIED — harness class, not product**: act's container could not
    start (`runc create failed: unable to apply cgroup configuration: unable to start unit
    docker-15a1de94…scope`), i.e. the
    bunker host's cgroup scope creation, while the agent-host native `pytest -x -q` returned rc=0 and
    hosted GitHub Actions run **48293271037 is success at the same sha 354eab8**. Same class as the
    prior fire's ci-pass failure; no product row.
  - destroy-verify FAIL within the battery: `bunker destroy 088b2253` refused (live_processes:
    1 sshd notty under uid 1909 — a leftover of this fire's own `bunker run` inspection).
    `bunker destroy 088b2253 --force` then destroyed it; `bunker list --status all | grep -c 088b2253`
    = 0 and `bunker info 088b2253` = not_found. **Teardown verified.**

## Verdict

The only product delta since the prior fire (MFP-071) does what its docs claim on a real
two-gateway host, through all three documented entry points; the fresh install battery is green on a
machine that never saw the repo except for the harness-side act/cgroup cell, which hosted CI
contradicts at the same sha. **Zero new rows filed** — nothing this fire found is both real and
unowned. Pending inventory unchanged: MFP-061 (install-skip row, evidence attached this fire as an
audit event), RELEASE-009, INT-GITREINS-002; blocked: MFP-017, MFP-066, MFP-067, MFP-068, MFP-069,
MFH-013, MFP-042, RELEASE-001.
