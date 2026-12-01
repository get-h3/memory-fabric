# Dogfood evidence — qa-20261201T185839Z (installed battery, HEAD 8b5861c)

Lane: memory-fabric-dogfood, tick memory-fabric-dogfood-2026-12-01-18-38-16
(fire 1). Copy of the collect evidence dir for the installed bunker battery,
committed in the same fire because the live collect path resolves outside the
checkout (`evidence-outside-repo` WARN cell: "collect evidence /tmp/
bunker-qa-evidence-memory-fabric-dogfood-2026-12-01-18-38-16-f1.jsonl resolves
outside the checkout ... a closeout citing it cites a deletable path").

| Field | Value |
|---|---|
| Project | memory-fabric |
| Tested commit | 8b5861c2c16bd385b91eca3a753db20e0d2d5853 (target-binding cell) |
| Agent / server | 2ffbf871 @ bunker-mvp (ttl 4h) |
| Launch stamp | 2026-12-01T18:50:25Z |
| Collect command | `bunker-qa.sh collect --evidence /tmp/bunker-qa-evidence-memory-fabric-dogfood-2026-12-01-18-38-16-f1.jsonl` (attempt 1, 4.3s) |
| Source dir (byte-identical copy) | /home/kara/.hermes/qa/evidence/memory-fabric/qa-20261201T185839Z |
| Evidence rows | 28 (ledger sha256 ed764388c69a09684a0b1f0962a1bfa20cf6b037da2b0d09a23bea629c31c4cc, same as /tmp collect file) |
| Cell verdicts | fresh-install OK, lint OK, tests OK (pytest -x -q, 519 passed in 42.24s, rc=0), ci-pass OK (act skip — no triggerable workflow), chaos-disconnect INFO "passes with network cut", chaos-resource PASS (3GB ulimit -v cap), docker-deploy/chaos-shutdown SKIPPED (safety gate: controller is the live Hermes host), chaos-corruption/chaos-errorpath N/A, docker_build/compose_config/ui-probe/upgrade N/A |
| Executed on the fresh machine | `python -m memory_fabric.cli --fabric-profile coding status` via the installed venv → rc=0, typed first-run refusal `profile config not found` (no config yet — correct read-only UX) |

Transformations: none — this is a byte-identical copy (`diff -r` clean,
relative paths preserved, absolute host paths in the originals kept as-is).
