# memory-fabric releng readiness sweep — tick memory-fabric-releng-2026-12-07-18-34-33

Measured 2026-12-07 by the release-engineering satellite for the memory-fabric project.

## Fire classification

- FIRST fire of this tick id. Corroborated from board carriers: no commit in any branch names
  `<tick-id>`. The DuckBrain ledger ordinal leg is UNMEASURED this fire (no DuckBrain MCP source is
  connected on this api_server surface).

## Resolved roots

- Lane workdir `/home/kara/.hermes/stand-in/releng-lane/memory-fabric` is board-only by design
  (carries `.coding-hermes/board` only); not adopted as a product checkout.
- Product checkout `/home/kara/memory-fabric-plugin`; board
  `/home/kara/memory-fabric-plugin/.coding-hermes/board`; release-authority remote
  `git@github.com:get-h3/memory-fabric.git` (origin), default branch main.

## Candidate and CI truth

- Candidate tip `bbd4ad6915c6dbcc0d84b57b36bd92baf1b63c51`; `origin/main` = same sha after fetch at
  measurement time.
- CI at the exact SHA (per-SHA check-runs API, run id 47865505439, conclusion success):
  - lint-and-test (py3.12, dev extra) — success
  - container (scripts/container_gate.sh) — success
  - deploy-parity (bootstrap + negative control) — success
- Working tree: clean except untracked `DRIVER-ripg.md` (sibling file, left untouched, not staged).

## Deployed-copy staleness

- Read-only parity probe `scripts/check_deploy_parity.sh` at HEAD: exit 0 — the served plugin deploy
  copy matches this checkout. CI deploy-parity job green at the tip. No stale-deploy finding.

## Version hygiene

- `0.1.0` consistent on all three surfaces: `pyproject.toml` project.version, `plugin.yaml` version,
  `memory_fabric/__init__.py` `__version__` (line 48). Mismatch: none.

## Release channel inventory (repo-owned tooling present — Bane doctrine satisfied)

- No tags locally (0) or remotely (ls-remote --tags empty); `gh release list` empty → FIRST
  publication; owner authorization stays mandatory before any first cut.
- Repository-native contract complete since 12-05: `scripts/release.sh` (dry-run default, dirty-tree
  gate, existing-tag gate, artifact-inventory gate enforcing plugin.yaml + LICENSE inside wheel and
  sdist — the RELEASE-008/RELEASE-003 contracts), `CHANGELOG.md`, `docs/releases.md`, container gate.
  The real cut is executed by that script, not by an ad-hoc tag.

## Census (packaged conventional-commit-census.py, root fc08035..HEAD)

- non_merge_total=328; chore=81 ci=1 docs=17 feat=21 fix=44 test=10; other_conventional=128
  (board/dogfood/evidence bookkeeping subjects); non_conventional=26 (row-id-prefixed product
  commits MFP-*/MFH-*/RELEASE-*, judged on changed paths — product-bearing).
- breaking_subjects=0, breaking_footers=0. bump_rule=minor. Bucket sum check passed (328=328).
- First version proposal: `v0.1.0` (declared version, no release exists, 0 breaking in range).
  No major proposed; owner still names version + SHA in writing per RELEASE-001.

## Release-script dry run (repository's own gate chain)

- Probe boundary: isolated clean clone of bbd4ad6 under the Hermes scratch directory (the shared
  checkout carries untracked `DRIVER-ripg.md`, which the gate-1 refuse would name there).
- Result: DRY-RUN OK; container gate exit status 0 (872 tests passed + 8 acceptance-battery tests
  passed under the mfpuser sandbox); artifact inventory enforced (wheel and sdist carry plugin.yaml
  and LICENSE). Artifacts were built to a fresh mktemp directory outside any tree and are ephemeral;
  the owner-authorized cut rebuilds at the owner-named SHA with the same script.

## Dogfood / QA evidence seen this fire

- `.coding-hermes/evidence/release-qa-2026-12-07.jsonl` (QA lane, 08:49Z): target-binding OK at
  76d28fd (a non-tip head — QA lane's own binding, not credited as tip evidence); preflight-tmp
  BLOCKED on bunker-las-03 (scratch below the launcher floor, refuse happened before any spawn).
  That cell belongs to the QA/dogfood lane, which already owns it; no releng row filed.

## Release decision

- NO-CUT. No attributable mechanical red exists. The standing blocker is authorization-class:
  RELEASE-001 (owner release gate, blocked) — the owner must name version + the then-current SHA +
  channel in writing. The anchor quoted in earlier notes (942722b) is stale (157 commits / 182 paths
  behind bbd4ad6); whatever the owner authorizes must be re-quoted against the current tip at that
  moment. Readiness inputs for the owner decision at bbd4ad6: exact-SHA CI green (run 47865505439,
  3 jobs), parity OK, version consistent, native release contract green in dry run, zero breaking.
- Correction: the 157 commits / 182 paths stated above were measured from 87fe89f, not 942722b. The actual 942722b..bbd4ad6 delta is 187 commits and 194 paths. The version/channel authorization note is a standing board requirement; this sweep does not independently establish any owner communication outside the row. GitReins candidate-bound judgment was not established. The 800aa71a verdict grades 1d5b5dce, reports overall FAIL/degraded; it must not be presented as a candidate verdict.
- WAVE_BUDGET=2 unspent: nothing to dispatch — the only open release row is owner-gated, and every
  closeable gate debt (RELEASE-002..008) landed and closed on 12-05.
