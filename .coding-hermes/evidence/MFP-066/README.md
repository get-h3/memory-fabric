# MFP-066 evidence — served-surface staleness that file parity cannot see

Measured 2026-12-08 06:01–06:15 EST on the live host. All commands read-only
against the gateway (fresh `hermes -z` census sessions + /proc + stat). The
gateway was NOT restarted, killed, or signalled (owner-gated).

Live gateway: pid 2312001, started Sat Dec 5 09:13:55 2026 EST (main
api_server gateway). A second gateway process is also live (`--profile
voice`, pid 1408255), which is why the probe's automatic pid discovery
reports `gateway_pid: null` when ambiguous and the evidence passes
`--gateway-pid 2312001` explicitly — fail closed, never guess.

## red-live-census.json — the live gateway IS stale (exit 1)

    python3 scripts/check_served_surface.py --gateway-pid 2312001

- advertised (plugin.yaml `provides_tools`): 10 tools
- served (fresh `hermes -z` census session, directly bound): 4 tools —
  fabric_status, fabric_mount, fabric_unmount, fabric_write
- MISSING (named by the probe): fabric_reslice, fabric_remember,
  fabric_update, fabric_forget, fabric_recall, fabric_budget
- `status: shortfall`, `exit_code=1`, and the age signal in the same
  payload: `gateway_stale: true` (start epoch 1796480035 = 2026-12-05
  09:13:55 EST predates surface mtime epoch 1796501810 = 2026-12-05
  15:16:50 EST by 6.05 h — the gateway predates the deploy refresh that
  landed the CRUD tool schemas).

## green-fixture-ok.json — fixture arm proves the green path (exit 0)

    python3 scripts/check_served_surface.py \
      --served-file <fixture: all 10 advertised names> 

`status: ok`, `missing: []`, `exit_code=0`. The comparison logic therefore
exits 0 ONLY when the served set covers every advertised name.

## indeterminate-transport-fail.json — census transport dies (exit 2)

    python3 scripts/check_served_surface.py --hermes /bin/false --timeout 10

`status: indeterminate`, `error: "census transport exited 1"`,
`missing: null`, `exit_code=2`. Transport failure is NEVER reported as a
shortfall and NEVER as parity.

## indeterminate-garbage-census.json — unparseable census output (exit 2)

    python3 scripts/check_served_surface.py \
      --hermes <stub printing prose> --timeout 10

`status: indeterminate`, `error: "census output carried no parseable
fabric_tools JSON object"`, `missing: null`, `exit_code=2`. An empty or
garbage census answer cannot masquerade as a shortfall (and an empty
`fabric_tools` list is also rejected into this class).

## process-age.log — gateway pid/start-time vs deploy mtimes (raw probes)

`ps` start time Sat Dec 5 09:13:55 2026; `/proc/2312001/stat` field 22
derived start epoch 1796480035 (matches ps exactly); deploy
`plugin.yaml`/`tools.py` mtimes 2026-12-05 15:16:50.561827242 -0500 (epoch
1796501810). Gateway predates the deploy refresh by 6.05 h →
`gateway_stale: true`.

## Wrapper invocation evidence (check_deploy_parity.sh)

- `--deploy-dir <throwaway>` (no `--served-surface`): file parity runs, the
  served-surface leg is skipped, exit 0.
- `--deploy-dir <throwaway> --served-surface`: served leg runs AFTER parity
  and propagated the live shortfall as `SERVED-SURFACE FAIL` + `exit 1`
  (captured in the session log; reproducible while the gateway stays
  stale).
