# Memory Fabric release readiness — 2026-12-12-04-06-08

Verify-only decision: NO CUT. Candidate origin/main d8463f43afa2d29db773033a88c60730264c51d2, fetched successfully; remote get-h3/memory-fabric. No local or remote tags and no GitHub Release objects were observed. First publication requires owner authorization and a channel decision (RELEASE-001). Version 0.1.0 agrees across pyproject.toml, plugin.yaml and memory_fabric/__init__.py.

The documented unpublished anchor 942722b to candidate has 228 non-merge commits: 9 feat, 33 fix, 81 chore, 19 docs, 9 test, 1 ci, 1 style, 63 other conventional, 12 non-conventional. No breaking subject or footer markers detected; that is not an API compatibility assessment. Mechanical minor is not an initial-release version decision. CHANGELOG describes the earlier f0c3fd0 endpoint as 211 total, 9 feat and 29 fix: RELEASE-016 already owns stale notes.

Exact-candidate CI run 48861035753 completed successfully: lint-and-test check 150251683009, container 150251683136, deploy-parity 150252641307. Each reported a Node 20 deprecation warning, not a failure annotation. The candidate differs from prior measured 387e2b767a6a4d4efaec613f9058276d4503cd24 only in board and readiness evidence paths.

Repository-owned scripts/release.sh dry run at candidate in an isolated worktree exited 0: wheel and sdist built, both manifest/license inventories passed; container suite 936 passed, 3 skipped; separate acceptance battery 8 passed. Wheel sha256 596bd71abaa077f90b1d038c4ec65476c0e5961eb59e3771ef43d83e4086d3bc; sdist sha256 dca5656df65809a974542e8b48327ed98a4b4835cf097bf73da8b693da72050c. These scratch artifacts are not published. Canonical-checkout dry run exited 2 at the clean-tree gate due to untracked .memory-fabric.tags (RELEASE-017). The marker carries a newer foreman nonce than the previous sweep; it was regenerated between measurements. Do not remove another lane's marker.

Acceptance battery at the repository root exited 1: 7 passed and the untagged-session grade assertion failed, declared versus unknown. Running the same file from scratch with the same checkout interpreter exited 0, 8 passed. Existing RELEASE-019 owns test hermeticity; RELEASE-017 separately owns driver handling.

Read-only deploy parity exited 1: deployed file copy matched checkout, but the default API gateway served 4 of 10 advertised tools. Gateway age was indeterminate because two processes matched. MFP-066 and RELEASE-012 own this served-snapshot issue. No restart was attempted.

GitReins history ref search for exact candidate returned no hit; positive control e698dd9b8d13dd2af348d36744f5e3350057a8c7 returned ce4cfcd8 paths. This is not a complete search of all verdict stores. The prior sweep reports a failed task-scoped verdict at e698dd9 and historical or unbound dogfood/QA; exact-candidate dogfood/QA remains unverified here.

Existing open rows RELEASE-001, 012, 014–019 and MFP-066 carry the observed issues. The local marker and scratch evidence are not shipped. No tag, release, deployment or product edit was made. Publication of a GitHub Release and current notes remains tracked by RELEASE-018 and RELEASE-016. PyPI's memory-fabric package endpoint returned HTTP 200 and version 1.7.1; channel ownership and suitability are not verified by this measurement.
