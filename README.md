# Memory Fabric Plugin (H3) — memory client

First consumer of the DuckBrain memory substrate. Owns layer logic: controller,
rules, triggers, load/unload tracking, file-backed slices, presentation shim.

Design authority: ~/duckbrain/docs/design/ (handbook HMF4 rev v0.4.3, protocol
doc memory-fabric-protocol-mvp.md — the stable wire + config model + MVP cut).
Board: .coding-hermes/board/tasks.jsonl (MFP-*). Two-system ruling: this repo
never implements storage; DuckBrain never implements layers.
