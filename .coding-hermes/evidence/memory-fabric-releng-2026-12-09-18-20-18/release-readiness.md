# memory-fabric release readiness — tick memory-fabric-releng-2026-12-09-18-20-18

Measured by tick `memory-fabric-releng-2026-12-09-18-20-18` (lane `memory-fabric-releng`,
seat k3 / kimi-for-coding), 2026-12-09 18:20–18:45 UTC. Verify-only pass: no development,
no tag, no Release object, no registry upload, no version edit, no deploy refresh.

## Identity

| item | value |
|---|---|
| product root | `/home/kara/memory-fabric-plugin` (real Git root) |
| lane stand-in CWD | `/home/kara/.hermes/stand-in/releng-lane/memory-fabric` (`.coding-hermes/board` → product board; verified, not a Git root by design) |
| release authority remote | `origin` = `git@github.com:get-h3/memory-fabric.git` (single remote, default branch `main`) |
| candidate | `95b5ccf46677f927adfa12b95b84a6a8eeb51d80` |
| candidate == origin/main | yes, after fetch rc 0; `git rev-parse HEAD` == `git rev-parse origin/main`; ahead/behind 0/0 |
| prior certified candidate | `49c8d1a8f8646179970670b6c2b54c8b2a801fdd` (tick 2026-12-09-11-14-25) |

## Decision: NO-CUT

Two independent classes hold the cut, in the release driver's own gate order
(`scripts/release.sh`, gates read from the script):

1. **Gate 1 — clean working tree.** From the canonical checkout the driver refuses
   before anything else: `git status --porcelain` names untracked `DRIVER-ripg.md`
   (3664 bytes, sha256 `0bb357f9cdb1e3b41c81c765a74e685fe058cd1f31a1b9be19f5f252a1024df7`,
   not matched by `.gitignore`, named on no board row). The product tree itself is
   clean; this is checkout residue. Filed as RELEASE-010 (P3).
2. **Owner authorization (RELEASE-001, P0, blocked).** Zero tags locally and remotely
   (`git tag` empty; `git ls-remote --tags origin` empty) and `gh release list` empty,
   so this remains a FIRST publication. `docs/releases.md` states a release is cut only
   when the owner records an authorized version + SHA on the board, and the driver does
   not check that record. No owner record exists on the board or in the lane's memory
   family. The `942722b` anchor RELEASE-001 names is now 212 commits / 116 product
   paths stale.

A third, non-blocking item: the workflow has no tag trigger (see RELEASE-009).

## Gates measured this pass

| gate | receipt | result |
|---|---|---|
| exact-SHA hosted CI at `95b5ccf` | run `48304251112` (`memory-fabric CI`), created 2026-12-09T12:41:46Z | **success** |
| — lint-and-test (py3.12, dev extra) | check-run `148304341551` | success |
| — container (`scripts/container_gate.sh`) | check-run `148304342078` | success |
| — deploy-parity (bootstrap + negative control) | check-run `148305190353` | success |
| carrier CI at `354eab8` | run `48293271037` | success |
| release driver dry run at `95b5ccf` | isolated worktree `/home/kara/mf-rel-1220`, scratch branch `releng-dryrun-18-20-18`, artifacts + gate log `RELEASE_OUT_DIR` outside the tree | **DRY-RUN OK**, exit 0 |
| — artifact inventory | wheel `memory_fabric-0.1.0-py3-none-any.whl` (manifest `…data/data/plugin.yaml`, license `…dist-info/licenses/LICENSE`); sdist `memory_fabric-0.1.0.tar.gz` (manifest `plugin.yaml`, license `LICENSE`) | both artifacts carry both members (RELEASE-008 / RELEASE-003 enforced) |
| — bare-container gate | `python:3.12-slim`, dev extra, full suite **900 passed in 79.51s**, acceptance battery (a)–(h) **8 passed in 7.32s**, `DOCKER_EXIT_STATUS=0` | 0 |
| version surfaces | `pyproject.toml` 0.1.0 = `plugin.yaml` 0.1.0 = `memory_fabric/__init__.py` 0.1.0 | agree |
| deployed copy freshness | `scripts/sync_plugin_deploy.py` verify against `~/.hermes/plugins/memory-fabric` | `status: ok`, 21 files `same`, 0 `unequal`, 0 missing, 0 extras |
| GitReins exact-candidate verdict | full-SHA grep of `refs/gitreins/history` for `95b5ccf…` | **absent** — no candidate-bound judgment exists (standing gap) |
| tags / Releases | local, remote, forge | 0 / 0 / 0 |
| conventional census, first-release inventory | `fc08035069c5b5ab8f0f879dd724fa1e9cce73ad..95b5ccf`, root excluded (stated) | 352 commits: feat 22, fix 48, docs 20, test 10, chore 90, ci 1, other conventional 133, non-conventional 28; 0 breaking (subjects and footers); mechanical bump_rule `minor` — the initial version stays an owner decision, not a derived bump |

Artifacts built this pass (scratch, outside the tree, reproducible from `95b5ccf`):
wheel sha256 `c672fe104e51c4e979f7b21404287f79ea4dbb5bf844ecb3e1073252c23c250e`,
sdist sha256 `cc62e32073fcdc12677e153d08f9dbd8bd3cc6c2c11a041ff8e1806b6b4d6c80`,
dry-run log sha256 `13dd9dad543c7b344d2272fedf46a415e559080bd658e38b0a896c117b5576d3`.
Logs committed beside this file as `release-dryrun.log` and `container_gate.log`.

## Product delta and carry

`git diff --name-only 49c8d1a8f8646179970670b6c2b54c8b2a801fdd 95b5ccf46677f927adfa12b95b84a6a8eeb51d80`
excluding `.coding-hermes`, `.gitreins`, `docs`, `reports` → **0 paths**. The product tree is
unchanged since the prior pass, so SHA-bound measurements carry; the one gate the prior pass
recorded as missing (a current release-driver dry run — the last receipt was `bbd4ad6`,
2026-12-07, and four product paths changed after it: `README.md`,
`scripts/check_deploy_parity.sh`, `scripts/check_served_surface.py`,
`tests/test_check_served_surface.py`) is now discharged at the current candidate above.

The 18-path delta `354eab8..95b5ccf` is entirely `.coding-hermes` (board, dogfood log,
evidence), so the dogfood battery fired 2026-12-09-12-19-23 at `354eab8` is
**BOUND-VIA-ANCESTOR**: product-identical to the candidate, zero product-path delta.
Both SHAs retained.

## Dogfood

Battery `memory-fabric-dogfood-2026-12-09-12-19-23` (evidence
`.coding-hermes/evidence/memory-fabric-dogfood-2026-12-09-12-19-23/`): agent-host native
pytest rc=0, hosted CI run `48293271037` success at the same SHA. Inside the battery,
destroy-verify FAIL (destroy refused; one sshd notty left by the fire's own inspection),
chaos-corruption UNVERIFIED / chaos-errorpath INFO (no start command — library shape),
docker-deploy and chaos-shutdown SKIPPED by the live-controller safety gate; teardown
verified (`bunker list` 0, `bunker info` not_found). These are chaos-cell residencies on a
library-shaped product, not candidate regressions; the MFP-061 audit event carries them.

## GitReins

No verdict is bound to the candidate. Newest records in `.gitreins/history` are
`3b976479` and `95e43314` (2026-12-09), both MFP-071 task verdicts: `passed: true`,
`pass_class: degraded`, graded commit `edbd48116813de92d88c414a1fa04a36ab004fa9`, whose
product tree equals the candidate. They are task-scoped verdicts on an equivalent tree,
not exact-candidate evidence for the cut. INT-GITREINS-002 (pending) owns the GR-208
regrade blocker. No row filed: the cut is owner-gated first, and a new judge row would
re-dispatch work nobody needs.

## Open items (live status read this pass)

| row | status | note |
|---|---|---|
| RELEASE-001 | blocked (P0) | owner must name version + SHA + channel in writing; anchor stale by 212 commits / 116 product paths |
| RELEASE-009 | pending (P2) | changelog inventory stops at `942722b`; workflow triggers on push-to-main / pull_request / workflow_dispatch only — **no tag trigger**, re-verified live in `.github/workflows/ci.yml`. Premise unchanged, no new row |
| RELEASE-010 | new this pass (P3) | canonical checkout carries untracked `DRIVER-ripg.md`, so the release driver refuses at gate 1 from that checkout |
| MFP-061 | pending | bunker fresh-install skip; install evidence event 283 landed today |
| INT-GITREINS-002 | pending (bug) | gitreins 0.23 GR-208 citation downgrade |
| MFP-017, MFP-042, MFH-013, MFP-066, MFP-067, MFP-068, MFP-069 | blocked | unrelated to the cut's mechanical gates; MFP-066 is the served-surface (gateway snapshot) staleness, which is a runtime freshness problem, not an artifact problem |

MFP-067 / MFP-068 / MFP-069 are artifact-user documentation gaps that will affect the
first release's user-facing notes but do not gate the cut mechanically.

## Lineage

Memory family `/releng/memory-fabric/…` under namespace `memory-fabric`, domain `event`.
Enumeration across the `event/2026-12` partition finds six prior keys (all in the shard,
not only `current.jsonl`): `2026-12-02-21-44-16/pass-02..pass-05`, `2026-12-02-22-25-56/pass-01`,
`2026-12-03-04-47-21/pass-01`. Keys restart at `pass-01` under each new tick directory in this
family. Three prior fires minted no key and are named here so their absence is not read as
a first fire: `2026-12-07-18-34-33` (artifact + board + carrier `1f6883c`), `2026-12-09-04-29-06`
(artifact only in the row note), `2026-12-09-11-14-25` (board carrier `354eab8`, no artifact
directory). This pass mints `2026-12-09-18-20-18/pass-01` — first key since 2026-12-03.

## Mutations

None on the product, tag space, forge Releases, registry, version surfaces or the deploy
copy. Planned writes: this artifact + its two logs and `SHA256SUMS` (own carrier commit),
then one board carrier commit adding RELEASE-010 and the notes on RELEASE-001 / RELEASE-009,
then the ledger record, then delivery. `WAVE_BUDGET 2` unspent — this lane files rows; it
does not dispatch.

## Delivery

`telegram:-1003310984808:118900` (lane `projects.deliver`, read live from the scheduler API).
