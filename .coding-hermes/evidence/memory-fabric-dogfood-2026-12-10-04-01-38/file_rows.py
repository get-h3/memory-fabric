#!/usr/bin/env python3
"""File the three dogfood findings for tick memory-fabric-dogfood-2026-12-10-04-01-38."""

import subprocess

REPO = "/home/kara/memory-fabric-plugin"
TICK = "memory-fabric-dogfood-2026-12-10-04-01-38"
EV = ".coding-hermes/evidence/" + TICK

ROWS = [
    dict(
        id="MFP-073",
        priority="P2",
        complexity="2",
        type="bug",
        title=(
            "Preload seeder writes lane-slug namespaces while every session reads the family "
            "namespace: 31/31 units and 123/123 planned records land outside read scope"
        ),
        expected_files="scripts/preload_projects.py,docs/preload-taxonomy.md,tests/test_preload_projects.py",
        reasoning=(
            f"Dogfood tick {TICK} (fire 1), HEAD 9eab792, product paths byte-identical to the last "
            "dogfood walk. Fresh surface this fire: the documented preload seeder (scripts/preload_projects.py, "
            "docs/preload-taxonomy.md), which no prior dogfood log entry has exercised.\n\n"
            "MEASURED: '.venv/bin/python scripts/preload_projects.py --dry-run --manifest m.json' exits 0 in 0.89-0.96 s "
            "(3 runs) and plans 123 writes over 31 project units, 72 refusals, 170 exclusions. For every unit the manifest "
            "namespace is the LANE SLUG: auger-foreman, chd-foreman, boardctl-foreman, crier-qa, bunker-qa, duckbrain-qa, "
            "memory-fabric-foreman, code-factory-qa, ... (evidence manifest-run1.json, projects[].namespace).\n\n"
            "The READER side disagrees. The live git-backed profile ~/.hermes/memory-fabric/coding.yaml carries an explicit "
            "lane -> family alias map with 728 entries; entry 'memory-fabric-foreman: memory-fabric' is at line 514 and the "
            "shipped template carries the same entry at memory_fabric/defaults/coding.yaml:519. Memory-fabric/config.py:78 "
            "documents the rule ('a scheduler lane id names a ROW; the memory lives under the project FAMILY namespace') and "
            "controller.py:949-956 applies it at grade time -- 'A lane id that maps to a family namespace reads AND writes "
            "that family's memory'. Driven through the product's own loader and canonicaliser on the live profile, "
            "canonical_project_values({'project': lane}, cfg.projects) returns the family for ALL 31 seeded units and "
            "differs from the seeder's namespace in 31/31 cases (123/123 planned records affected): auger-foreman -> auger, "
            "crier-qa -> crier, duckbrain-qa -> duckbrain, memory-fabric-foreman -> memory-fabric, code-factory-qa -> "
            "code-factory (evidence seam-proof.txt).\n\n"
            "Live reader leg: '.venv/bin/python scripts/probe_lane_scope.py memory-fabric' with "
            "MEMORY_FABRIC_TAGS='project=memory-fabric,mode=lane,grade=declared' exits 0 and prints scoped=true, "
            "project=memory-fabric, grade=declared (probe-lane-scope-tagged.out); without tags it prints scoped=false with "
            "'no lane tags' (probe-lane-scope-untagged.out). So the project a real session is scoped to is 'memory-fabric', "
            "while the seeded records for its own repository sit under 'memory-fabric-foreman'.\n\n"
            "WHY NO EXISTING ROW/proof CATCHES IT: MFP-044 AC7 proves 'per-project keyword recall returns a seeded record' "
            "by querying the SAME namespace the seeder wrote -- a writer-side round trip that cannot detect a reader that "
            "uses another namespace. docs/preload-taxonomy.md section 3.1 makes the mismatch normative on the wrong side: it "
            "derives the namespace from the project name and states the example 'memory-fabric-foreman -> itself', which "
            "contradicts both the shipped template and the live profile.\n\n"
            "DISCLOSURE: dry-run only -- no token was supplied, no --apply ran, nothing was written to DuckBrain, and the "
            "reader probe reports mounted=0 because the namespace grant is unverified while MFH-009 is open; the mismatch is "
            "therefore proven at the plan/grade level, not by a live unreadable record. Evidence: "
            f"{EV}/ (manifest-run1.json, seam-proof.txt, probe-lane-scope-tagged.out, probe-lane-scope-untagged.out, walk.md)."
        ),
        ac=(
            "AC1 Every project unit in the dry-run manifest carries the namespace the reader will actually grade for that "
            "lanes' sessions: running '.venv/bin/python scripts/preload_projects.py --dry-run --manifest m.json' and then, "
            "in the repo venv, comparing each manifest projects[].namespace with "
            "canonical_project_values({'project': entry['name']}, load_profile('coding').projects)['project'] yields zero "
            "mismatches across all units (measured 31 mismatches on HEAD 9eab792). Expected outcome: the comparison prints "
            "0 mismatched units. "
            "AC2 The writer/reader seam is regression-pinned in the suite: a test in tests/test_preload_projects.py asserts "
            "that the seeder's namespace for a lane whose alias entry differs from its slug equals the alias target, and "
            "that test fails on the pre-fix tree. Expected outcome: 'pytest tests/test_preload_projects.py -x -q' passes "
            "with the new test and the same test fails when the derivation is reverted. "
            "AC3 The documentation and code agree on the authority: docs/preload-taxonomy.md section 3.1 no longer states "
            "'memory-fabric-foreman -> itself' as the derivation example and instead names the live profile's projects "
            "alias map (or the mechanism the fix actually implements) as the namespace authority, with the memory-fabric "
            "example shown as memory-fabric-foreman -> memory-fabric. Expected outcome: the section's example names the "
            "family namespace the profile maps to. "
            "AC4 Idempotency and the safety contract are unchanged: two consecutive dry-runs produce identical planned "
            "record ids and source hashes, the planted-secret probe still exits 4 with status denylist_failed, and the "
            "full suite passes. Expected outcome: '.venv/bin/python -m pytest -x -q' exits 0 and the denylist probe exits 4. "
            "AC5 'ruff check .' exits 0 and 'git status --porcelain' shows no new untracked files outside the intended diff."
        ),
    ),
    dict(
        id="MFP-074",
        priority="P3",
        complexity="1",
        type="bug",
        title=(
            "Coverage manifest lists every candidate document (up to 71) while the seeded prd record indexes only the "
            "first ten, with no truncation marker in either artifact"
        ),
        expected_files="scripts/preload_projects.py,docs/preload-taxonomy.md,tests/test_preload_projects.py",
        reasoning=(
            f"Dogfood tick {TICK} (fire 1), HEAD 9eab792, preload seeder dry-run. The manifest's per-project 'docs' "
            "array lists every candidate document: duckbrain-qa 71, task-router-qa 69, doc-writer-ops 54, crier-qa 34, "
            "warpfs-qa 28 (manifest-run1.json). The record that actually gets seeded indexes only the first ten: "
            "plan_docs_record builds entries from documents[:10] (scripts/preload_projects.py:552), which matches docs "
            "section 4 ('one document-index record listing up to ten project documents'). The manifest is the coverage "
            "artifact (docs section 7: 'per project: namespace, workdir, completed-row count, docs, planned writes, "
            "duplicates, refusals; plus the excluded list with reasons, the totals'), and nothing in it or in the record "
            "distinguishes 'documents that exist' from 'documents indexed' -- there is no docs_total/docs_indexed pair and "
            "the prd record carries no 'truncated' marker either. A user asking the manifest whether a project's docs are "
            "in memory reads 71 and concludes yes, while 61 of them were never indexed.\n\n"
            "DISCLOSURE: measured on a dry-run manifest; no --apply ran, so no record content was read back -- the "
            f"ten-document cap is established from the artifact's own claim plus source line 552. Evidence: {EV}/manifest-run1.json."
        ),
        ac=(
            "AC1 The coverage manifest states both numbers per project: for a project with more than ten candidate "
            "documents the manifest carries an indexed count of 10 beside the available count (duckbrain-qa measured at 71 "
            "on HEAD 9eab792), or the docs array itself is truncated to the indexed set with the available count recorded "
            "alongside. Expected outcome: a dry-run manifest for duckbrain-qa shows the indexed total as 10 and the "
            "available total as its full candidate count. "
            "AC2 The prd record content carries the same truncation fact, so a record read back from the daemon can tell it "
            "indexes a subset: the record body names the indexed count and the available count. Expected outcome: reading "
            "the planned documents record body for a project with more than ten candidates shows both counts. "
            "AC3 docs/preload-taxonomy.md section 4 and section 7 describe the two counts consistently with the manifest "
            "and record fields that now ship. Expected outcome: the doc names the same field names the artifacts carry. "
            "AC4 'ruff check .' exits 0 and '.venv/bin/python -m pytest -x -q' passes, including a test that pins the "
            "two-count behaviour for a project with more than ten candidate documents."
        ),
    ),
    dict(
        id="MFP-075",
        priority="P3",
        complexity="1",
        type="bug",
        title=(
            "Preload refusal 'completed row without a commit' fires for a row that carries a commit under the key "
            "'commit'; the required field commit_hash is named in neither the message nor the docs"
        ),
        expected_files="scripts/preload_projects.py,docs/preload-taxonomy.md",
        reasoning=(
            f"Dogfood tick {TICK} (fire 1), HEAD 9eab792. Walked the seeder as a user pointing it at their own "
            "repository: built a probe repo, wrote one completed board row by hand as "
            '{{"id":"GAP-001","title":"...","status":"complete","commit":"<sha>","updated_at":"..."}} with a real '
            "resolving sha, and ran the dry-run. The seeder refused the row with 'GAP-001: completed row without a "
            "commit' plus 'no completed board row with a verifiable commit to seed' and planned only the doc-index record "
            "(refusals: 2, manifest-probe-clean.json). The row plainly carried a commit -- under the key 'commit'. The "
            "seeder reads 'commit_hash' (scripts/preload_projects.py:488 and :738); renaming the key made the same row "
            "seed immediately (planned_writes 2, refusals 0). docs/preload-taxonomy.md section 4 says only 'skipping rows "
            "without an id, without a commit, or whose commit does not resolve in that repository' -- it never names the "
            "field, and the refusal string asserts an absence that is false. A user hand-writing or migrating a board hits "
            "a message that contradicts what they can see, with no hint which key to use.\n\n"
            "DISCLOSURE: probe repo and synthetic three-column registry (name/workdir/enabled) were used because the live "
            "scheduler.db is 19 GB; the live dry-run was also run for contrast. Evidence: "
            + EV
            + "/manifest-probe-clean.json."
        ),
        ac=(
            "AC1 A completed row whose commit lives under the key 'commit' either resolves like a commit_hash row or is "
            "refused with a message that names the missing/required field, so the refusal never claims a commit is absent "
            "while the row carries one. Expected outcome: the dry-run against a probe repo whose row uses 'commit' either "
            "plans that row or states that the field 'commit_hash' is required. "
            "AC2 docs/preload-taxonomy.md section 4 names the field the seeder actually reads, next to the existing rule "
            "that unverifiable rows are skipped. Expected outcome: the section text names commit_hash. "
            "AC3 The doc-named behaviour is pinned by a test: a board row using the wrong commit key produces the "
            "field-naming refusal. Expected outcome: the new test fails against the pre-fix message and passes after. "
            "AC4 'ruff check .' exits 0 and '.venv/bin/python -m pytest -x -q' passes."
        ),
    ),
]

for r in ROWS:
    argv = [
        "boardctl",
        "-C",
        REPO,
        "create",
        "--id",
        r["id"],
        "--title",
        r["title"],
        "--type",
        r["type"],
        "--priority",
        r["priority"],
        "--complexity",
        r["complexity"],
        "--reasoning",
        r["reasoning"],
        "--acceptance-criteria",
        r["ac"],
        "--expected-files",
        r["expected_files"],
        "--meta",
        "lane=memory-fabric-dogfood",
        "--meta",
        "tick=" + TICK,
        "--evidence-run-id",
        TICK,
    ]
    p = subprocess.run(argv, cwd=REPO, capture_output=True, text=True)
    print(
        r["id"],
        "rc=",
        p.returncode,
        (p.stdout or "").strip()[:400],
        (p.stderr or "").strip()[:400],
    )
