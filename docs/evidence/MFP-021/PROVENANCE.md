# MFP-021 deployed-plugin drift — evidence snapshot (2026-12-01)

Deployed plugin: ~/.hermes/plugins/memory-fabric/ (flat layout, live provider for this host).

Diverged vs repo main 7f1d3eb: client.py, client_stub.py, controller.py, typed_decisions.py
differ; lane_tags.py (MFP-019/MFP-020 seam) absent from deploy. controller.py delta = 704
diff lines. Deployed mtimes: client 2026-11-30 03:50Z, controller 03:52Z (pre-MFP-019).

ALL four diverged files carry content that matches NO git blob in repo history
(sha1 97018dc2 / f90cb398 / 32cfba17 / 2b3e4a35) — unrecoverable if the deploy
is ever overwritten. This snapshot preserves them byte-for-byte with SHA256SUMS
for provenance before any deploy sync. Files are stored with a .py.txt suffix so the
lint/format/static-analysis baseline (ruff.toml: deliberately no excludes) keeps
scanning .py on merit — the snapshots are evidence bytes, not package code.

No snapshot overwrites the live deploy; the deployed copy stays untouched
(clause 15(4): never touch a live service's files — only evidence copies).
