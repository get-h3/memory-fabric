# Changelog

All notable changes to the Memory Fabric plugin. The release contract lives in
`scripts/release.sh` and `docs/releases.md`.

## Unreleased (target v0.1.0)

The original seed range `fc080350..942722b` holds 173 non-merge commits,
including 13 `feat` and 27 `fix` subjects. The candidate update range `942722b..f0c3fd0ab456f773ecb5f2445585296d8bc27428` ends at the latest product commit before this refresh. It contains **211 non-merge commits**, including **9 `feat`** and **29 `fix`** subjects (conventional prefixes, including scoped prefixes). No breaking changes are declared.

### Features

- feat: selectable memory profiles, record retention and governance, and idempotent project seeding (MFP-045, MFP-046, MFP-044)
- feat: lane environment tags and a served-surface probe for gateway staleness (MFH-011, MFP-066)
- feat: enforce the plugin manifest and license in release artifact inventories (RELEASE-008, RELEASE-003)
- feat: memory fabric plugin skeleton — fail-closed tag grading, profile config loader, T0-in-initialize, network-free availability (MFP-002)
- feat: /api/fabric/v1 wire client (mounts/binding/validate/receipts) — fail-closed versioning, envelope, retry-then-degrade (MFP-003)
- feat: file-backed slices (FILE kind) — file:// only, root-confined, read-once, never forked (MFP-005)
- feat: wire source=file layers into T0/manual mounts and windowed tail delivery (MFP-005)
- feat: cold-K unmount and server-side mount deltas — delta_chars touches, layer floors/pins, atomic reslice (MFP-006)
- feat: fetch configured duckbrain slices at T0 for tail-only prefetch (MFP-004)
- feat: add receipt/event-only ossification watchdog and audit CLI (MFP-009)
- feat: install/grant CLI, plugin manifest, and status config (MFP-010)
- feat: bridge built-in memory writes through records:validate with committed previous_content hashes (MFP-015)
- feat: build the live fabric wire client from profile engines (MFP-014)
- feat: declared multi-project scope (self-tagging) (MFP-019)
- feat: derive scheduler lane wake tags fail-closed (MFP-020)
- feat: receipt typed-decisions ambiguity calls (MFP-013)
- feat: durable agent CRUD — fabric_remember/fabric_update/fabric_forget/fabric_recall over DuckBrain scoped records, real create/delete receipts, expected_revision conflicts, pre-wire scope and byte caps; fabric_write is now a durable alias, the validate-only path is removed (MFP-043)

### Fixes

- fix(ux): empty --config-root no longer claims file-config-root provenance (MFP-072)
- fix(preload): derive seeder namespaces from profile alias map (MFP-073)
- fix(preload): manifest and doc-index record carry indexed vs available counts (MFP-074)
- fix(preload): refusal for wrong commit key names required field commit_hash (MFP-075)
- fix(docs): bootstrap probe writes are disclosed and no longer overclaim mount supply (MFP-076)
- fix(tools): unscoped fabric_mount/unmount/write refusals carry the unscoped reason (MFP-077)
- fix(ux): stop README's subcommand-less --memory-tags form from starting a paid session (MFP-036-R2)
- fix: prevent declaration files from forging channel identity
- fix: exclude unrelated records from completed-mount windows and reject unmappable memory kinds (MFP-056, MFH-010)
- fix: enforce owned test-root boundaries and validate hostless base URLs (MFP-063, MFP-040)
- fix: handle_tool_call matches the deployed manager call shape — positional tool_name, JSON-string return (MFP-011)
- fix: derive thread-distinct binding identity for mount keys (MFP-012)
- fix: receipt typed-decisions (jev) ambiguity calls and degrade engine failures (MFP-013)
- fix: malformed duckbrain_read base_url degrades instead of escaping initialize (MFP-004)
- fix: non-printable credentials and URL encoding failures degrade the T0 read path (MFP-004)
- fix: sanitize wire surrogates and non-UTF-8 profiles so T0 reads always degrade (MFP-004)
- fix: resolve CLI module siblings when installed as a plugin directory (MFP-010)
- fix: declare no install dependencies; prove the fail-closed yaml premise (MFP-010)
- fix: a disabled provider is parked with zero provider I/O (MFP-004/MFP-010)
- fix: mount every T0-firing rule, fail closed on any unresolved placeholder, and unmount all slices of a uri (MFP-004/MFP-006)
- fix: pin the explicit Ruff lint baseline for reproducible acceptance gates (MFP-016)
- fix: move the explicit Ruff baseline to ruff.toml — no packaging marker (MFP-016)
- fix: make the clean python:3.12-slim plugin gate portable (MFP-018)
- fix: send the graded project namespace on every fabric wire verb
- fix: guard repairs on declared multi-project scope (MFP-019)
- fix: emit declared-projects tag from scheduler lane rows (MFP-020)
- fix: align receipt schema to server contract (MFH-002)
- fix: reload FILE slices on reslice — close the dark-mount gap found by judge e3348578. Addresses MFP-005.
- fix: sync_plugin_deploy --apply gains explicit --prune that lists removed deploy files (MFP-029)
- fix: serialize _FileSettings read-merge-write so concurrent config set cannot drop keys (MFP-028)
- fix(tags): close MFP-035 AC1/AC3/AC5/AC6 gaps
- fix(tags): AC2 nonce single-use + AC4 blank-tag fallthrough
- fix(tags): AC4 — blank-supplied nonce/global tags stop the merge
- fix(tags): refused declaration blocks lower layers
- fix(tags): unusable declarations block cwd; refusal is receipted
- fix(tags): blank declarations carry the refusal marker
- fix(tags): root registry entry matches descendants (longest-prefix contract)

### Known issues

- RELEASE-001: First release awaits owner authorization and distribution-channel selection.
- MFP-066: The served gateway snapshot is stale; a gateway restart remains owner-gated.
- RELEASE-012: The live plugin deployment is missing fixes present in the repository.

### Chores

- Packaging, CI workflow, dogfood evidence, and board bookkeeping land
  continuously on `main`; they are not listed per-commit here. See
  `git log fc080350..HEAD` for the full record.
