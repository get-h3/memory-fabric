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

## AC2 reconcile — measured 2026-12-01 (worktree HEAD 37905cd)

Board row `MFP-021` is the authority for this section. The four diverged
deployed files are preserved above; the live `~/.hermes/plugins/memory-fabric/`
copy is READ-ONLY from here on and is not synced by a worker.

### Preservation check (live vs SHA256SUMS)

All four live deployed files re-hash to exactly the preserved SHA256SUMS bytes
(no drift since the snapshot):

| file | live sha256 (head 16) | preserved sha256 (head 16) |
| --- | --- | --- |
| client.py | `0cfc7269b7bf57a9` | `0cfc7269b7bf57a9` |
| client_stub.py | `f03726179c9d4475` | `f03726179c9d4475` |
| controller.py | `71423427e1130249` | `71423427e1130249` |
| typed_decisions.py | `d27c5171d00a1229` | `d27c5171d00a1229` |

### Per-file reconcile decisions

Method: `git diff --no-index` from each live deployed file to the same file in
the worktree HEAD. All four divergences are repo-HEAD-forward changes, i.e. the
repo carries NEWER layer-logic behavior than the deployed copy; the diff shows
no deployed-only behavior (no hotfix-only lines, no untracked live fix) and
every '-' line in the diff is the older form of a '+' line in HEAD. None of
this is a commit-history claim about where the deployed copy came from.

#### `client.py` — SUPERSEDE

- diff: `+3 / −1` (1 hunk).
- rationale: the deployed copy is the older single-line signature of
  `FabricHttpClient.get_binding`; HEAD only re-flows the same signature across
  lines. Same semantics, newer formatting; nothing live-only.
- distinctive deployed-side fragment:
  ```python
  def get_binding(self, session_id: str, project_ns: str = "") -> Mapping[str, Any] | None:
  ```
  HEAD's counterpart:
  ```python
  def get_binding(
      self, session_id: str, project_ns: str = ""
  ) -> Mapping[str, Any] | None:
  ```
- authority: repo HEAD, exercised by `tests/test_fabric_client.py`.

#### `client_stub.py` — SUPERSEDE

- diff: `+4 / −2` (1 hunk).
- rationale: HEAD extends the stub's `get_binding` signature with a
  `project_ns` kwarg to match the live client; the deployed stub still only
  accepts `session_id`. This is the pre-MFP-019 surface and is actively
  narrower than the repo.
- distinctive deployed-side fragment:
  ```python
  def get_binding(self, session_id: str) -> Optional[Mapping[str, Any]]:
  ```
  HEAD's counterpart:
  ```python
  def get_binding(
      self, session_id: str, project_ns: str = ""
  ) -> Optional[Mapping[str, Any]]:
  ```
- authority: repo HEAD, exercised by `tests/test_client_stub.py`.

#### `controller.py` — SUPERSEDE

- diff: `+603 / −103` (28 hunks).
- rationale: the deployed controller predates the MFP-019 namespace-scope
  machinery in HEAD; HEAD adds (among others) `DECLARATION_TAGS`,
  `NamespaceScope`, `parse_declared_namespaces`, `grade_namespace_scope`,
  `uri_namespace`, `_resolve_namespace`, per-namespace T0/turn transactions,
  declaration receipts, manual-mount/write namespace refusals, and
  `TRIGGER_MANUAL`. The deployed-only diff lines are all old single-project
  forms of exactly those newer forms (single binding read, one global T0
  transaction, shared turn transaction, bare manual trigger, unconstrained
  `fabric_write` project), not independent live fixes.
- distinctive deployed-side fragment (one of the replaced forms):
  ```python
  try:
      self._client.get_binding(self._session_id or "", project_ns=self._project_ns())
  except WireUnavailable as exc:
      self._degraded_reason = f"{exc.verb}: {exc.reason}"
  ```
  HEAD's counterpart:
  ```python
  for namespace in self._namespaces():
      try:
          self._client.get_binding(self._session_id or "", project_ns=namespace)
      except WireUnavailable as exc:
          if not self._degraded_reason:
              self._degraded_reason = f"{exc.verb}: {exc.reason}"
          log.info(
              "memory-fabric: binding read degraded for %s: %s",
              namespace,
              exc,
          )
          continue
  ```
- authority: repo HEAD, exercised by `tests/test_declared_projects.py` and
  `tests/test_t0_initialize.py`.

#### `typed_decisions.py` — SUPERSEDE

- diff: `+26 / −10` (5 hunks).
- rationale: HEAD extends the typed-decisions seam with the MFP-019
  declaration-arbitration surface (new constants, `DecisionRequest.verb` /
  `DecisionRequest.outcome`, and `arbitrate_declaration` /
  `declaration_ambiguity` routing), while the deployed copy still supports only
  the MFP-013 identity-ambiguity surface. No live-fix content exists in the
  deployed copy that HEAD lacks.
- distinctive deployed-side fragment:
  ```python
  VERB_GRADE_AMBIGUITY = "grade_ambiguity"
  DECISION_IDENTITY_AMBIGUITY = "identity_ambiguity"
  OUTCOME_UNSCOPED = "unscoped"
  ```
  HEAD's counterpart:
  ```python
  VERB_GRADE_AMBIGUITY = "grade_ambiguity"
  VERB_ARBITRATE_DECLARATION = "arbitrate_declaration"
  DECISION_IDENTITY_AMBIGUITY = "identity_ambiguity"
  DECISION_DECLARATION_AMBIGUITY = "declaration_ambiguity"
  OUTCOME_UNSCOPED = "unscoped"
  OUTCOME_REFUSED = "refused"
  ```
- authority: repo HEAD, exercised by `tests/test_typed_decisions.py`.

### Deploy-dir census (context only; foreman handles the sync)

- `memory_fabric/lane_tags.py` — MISSING from the deployed dir (repo HEAD only).
- `memory_fabric/wire_factory.py` — present and byte-identical to repo HEAD.
- `plugin.yaml` — present at the deploy root and byte-identical to repo HEAD.
- `memory_fabric/defaults/coding.yaml` — present at
  `~/.hermes/plugins/memory-fabric/defaults/coding.yaml` and byte-identical to
  repo HEAD.
- Every other HEAD `memory_fabric` source file is present and byte-identical.

