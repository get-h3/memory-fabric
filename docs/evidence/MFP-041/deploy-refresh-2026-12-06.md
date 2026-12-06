# MFP-041 deploy refresh — 2026-12-06

- Source checkout: `/home/kara/memory-fabric-plugin`
- Refreshed-from main SHA: `0f68ddc00b4b257a7bf72105ce2f8061a4a17b88` (`0f68ddc`, equal to `origin/main`)
- Deploy target: `/home/kara/.hermes/plugins/memory-fabric`
- RELEASE-007's LAND disposition (merge `6b322e3` series, with `c6fa8ef` an ancestor of main) unblocked this refresh.

## Pre-apply verify

Command:

```sh
python3 /home/kara/memory-fabric-plugin/scripts/sync_plugin_deploy.py --source /home/kara/memory-fabric-plugin
```

Exit code: `1`. Verbatim JSON output:

```json
{"files": [{"path": "plugin.yaml", "state": "diff"}, {"path": "memory_fabric/__init__.py", "state": "diff"}, {"path": "memory_fabric/cli.py", "state": "same"}, {"path": "memory_fabric/client.py", "state": "diff"}, {"path": "memory_fabric/client_stub.py", "state": "diff"}, {"path": "memory_fabric/config.py", "state": "diff"}, {"path": "memory_fabric/controller.py", "state": "diff"}, {"path": "memory_fabric/defaults/coding.yaml", "state": "diff"}, {"path": "memory_fabric/defaults/ops.yaml", "state": "missing"}, {"path": "memory_fabric/defaults/research.yaml", "state": "missing"}, {"path": "memory_fabric/defaults/review.yaml", "state": "missing"}, {"path": "memory_fabric/file_slices.py", "state": "same"}, {"path": "memory_fabric/lane_tags.py", "state": "same"}, {"path": "memory_fabric/monitoring.py", "state": "same"}, {"path": "memory_fabric/record_contract.py", "state": "missing"}, {"path": "memory_fabric/retention.py", "state": "missing"}, {"path": "memory_fabric/tag_arrival.py", "state": "diff"}, {"path": "memory_fabric/tools.py", "state": "diff"}, {"path": "memory_fabric/typed_decisions.py", "state": "same"}, {"path": "memory_fabric/wire_factory.py", "state": "same"}, {"path": "memory_fabric/write_ingest.py", "state": "same"}], "missing_deploy_parts": ["memory_fabric"], "extras": [], "status": "mismatch", "source": "/home/kara/memory-fabric-plugin", "deploy_dir": "/home/kara/.hermes/plugins/memory-fabric", "unequal": ["plugin.yaml", "memory_fabric/__init__.py", "memory_fabric/client.py", "memory_fabric/client_stub.py", "memory_fabric/config.py", "memory_fabric/controller.py", "memory_fabric/defaults/coding.yaml", "memory_fabric/defaults/ops.yaml", "memory_fabric/defaults/research.yaml", "memory_fabric/defaults/review.yaml", "memory_fabric/record_contract.py", "memory_fabric/retention.py", "memory_fabric/tag_arrival.py", "memory_fabric/tools.py"]}
```

The 14 unequal paths were refreshed. `extras` was empty, and `docs/deploy-parity.md` section 6 documents plain `--apply` for the post-merge refresh, so no prune was needed.

## Apply

Command:

```sh
python3 /home/kara/memory-fabric-plugin/scripts/sync_plugin_deploy.py --source /home/kara/memory-fabric-plugin --apply
```

Exit code: `0`. Verbatim JSON output, including the empty prune removal list:

```json
{"files": [{"path": "plugin.yaml", "state": "same"}, {"path": "memory_fabric/__init__.py", "state": "same"}, {"path": "memory_fabric/cli.py", "state": "same"}, {"path": "memory_fabric/client.py", "state": "same"}, {"path": "memory_fabric/client_stub.py", "state": "same"}, {"path": "memory_fabric/config.py", "state": "same"}, {"path": "memory_fabric/controller.py", "state": "same"}, {"path": "memory_fabric/defaults/coding.yaml", "state": "same"}, {"path": "memory_fabric/defaults/ops.yaml", "state": "same"}, {"path": "memory_fabric/defaults/research.yaml", "state": "same"}, {"path": "memory_fabric/defaults/review.yaml", "state": "same"}, {"path": "memory_fabric/file_slices.py", "state": "same"}, {"path": "memory_fabric/lane_tags.py", "state": "same"}, {"path": "memory_fabric/monitoring.py", "state": "same"}, {"path": "memory_fabric/record_contract.py", "state": "same"}, {"path": "memory_fabric/retention.py", "state": "same"}, {"path": "memory_fabric/tag_arrival.py", "state": "same"}, {"path": "memory_fabric/tools.py", "state": "same"}, {"path": "memory_fabric/typed_decisions.py", "state": "same"}, {"path": "memory_fabric/wire_factory.py", "state": "same"}, {"path": "memory_fabric/write_ingest.py", "state": "same"}], "missing_deploy_parts": [], "extras": [], "status": "ok", "source": "/home/kara/memory-fabric-plugin", "deploy_dir": "/home/kara/.hermes/plugins/memory-fabric", "unequal": [], "copied": ["plugin.yaml", "memory_fabric/__init__.py", "memory_fabric/cli.py", "memory_fabric/client.py", "memory_fabric/client_stub.py", "memory_fabric/config.py", "memory_fabric/controller.py", "memory_fabric/defaults/coding.yaml", "memory_fabric/defaults/ops.yaml", "memory_fabric/defaults/research.yaml", "memory_fabric/defaults/review.yaml", "memory_fabric/file_slices.py", "memory_fabric/lane_tags.py", "memory_fabric/monitoring.py", "memory_fabric/record_contract.py", "memory_fabric/retention.py", "memory_fabric/tag_arrival.py", "memory_fabric/tools.py", "memory_fabric/typed_decisions.py", "memory_fabric/wire_factory.py", "memory_fabric/write_ingest.py"], "pruned": [], "refused": []}
```

## Post-apply verify

Command:

```sh
python3 /home/kara/memory-fabric-plugin/scripts/sync_plugin_deploy.py --source /home/kara/memory-fabric-plugin
```

Exit code: `0`. Verbatim JSON output:

```json
{"files": [{"path": "plugin.yaml", "state": "same"}, {"path": "memory_fabric/__init__.py", "state": "same"}, {"path": "memory_fabric/cli.py", "state": "same"}, {"path": "memory_fabric/client.py", "state": "same"}, {"path": "memory_fabric/client_stub.py", "state": "same"}, {"path": "memory_fabric/config.py", "state": "same"}, {"path": "memory_fabric/controller.py", "state": "same"}, {"path": "memory_fabric/defaults/coding.yaml", "state": "same"}, {"path": "memory_fabric/defaults/ops.yaml", "state": "same"}, {"path": "memory_fabric/defaults/research.yaml", "state": "same"}, {"path": "memory_fabric/defaults/review.yaml", "state": "same"}, {"path": "memory_fabric/file_slices.py", "state": "same"}, {"path": "memory_fabric/lane_tags.py", "state": "same"}, {"path": "memory_fabric/monitoring.py", "state": "same"}, {"path": "memory_fabric/record_contract.py", "state": "same"}, {"path": "memory_fabric/retention.py", "state": "same"}, {"path": "memory_fabric/tag_arrival.py", "state": "same"}, {"path": "memory_fabric/tools.py", "state": "same"}, {"path": "memory_fabric/typed_decisions.py", "state": "same"}, {"path": "memory_fabric/wire_factory.py", "state": "same"}, {"path": "memory_fabric/write_ingest.py", "state": "same"}], "missing_deploy_parts": [], "extras": [], "status": "ok", "source": "/home/kara/memory-fabric-plugin", "deploy_dir": "/home/kara/.hermes/plugins/memory-fabric", "unequal": []}
```

## AC4 probes against the deployed files

The documented deploy layout is flat: `__init__.py` and `cli.py` are directly under `/home/kara/.hermes/plugins/memory-fabric`, with no `memory_fabric/` package subdirectory. Consequently, the literal requested command with only `PYTHONPATH=/home/kara/.hermes/plugins/memory-fabric` cannot resolve `python3 -m memory_fabric.cli`. Both literal attempts were preserved rather than hidden or worked around in the deploy directory.

Literal malformed-tag attempt, exit code `1`, verbatim output:

```text
/home/kara/.hermes/installs/b0e47ae07995f891/environments/c560b7e5dfd04ffdbd618f993b7c84dc/venv/bin/python3: Error while finding module specification for 'memory_fabric.cli' (ModuleNotFoundError: No module named 'memory_fabric')
```

Literal valid-tag attempt, exit code `1`, verbatim output:

```text
/home/kara/.hermes/installs/b0e47ae07995f891/environments/c560b7e5dfd04ffdbd618f993b7c84dc/venv/bin/python3: Error while finding module specification for 'memory_fabric.cli' (ModuleNotFoundError: No module named 'memory_fabric')
```

For the behavioral AC4 probes, `/tmp/mfp041-deployed-import/memory_fabric` is a symlink to the deployed directory `/home/kara/.hermes/plugins/memory-fabric`. Running from `/tmp` with `PYTHONPATH=/tmp/mfp041-deployed-import` therefore imports the deployed files themselves, not the worktree package. `PYTHONDONTWRITEBYTECODE=1` prevented probe bytecode writes; each probe used a fresh temporary config root.

Malformed-tag command:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/mfp041-deployed-import python3 -m memory_fabric.cli --config-root /tmp/mfp041-config-invalid-deployed.pYCm3O --memory-tags "=x" status
```

Exit code: `2`. Exactly one JSON refusal object, no traceback; verbatim output:

```json
{
  "status": "error",
  "ok": false,
  "provider": "memory-fabric",
  "code": "USAGE",
  "reason": "bad tag entry '=x'"
}
```

Valid-tag command:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/mfp041-deployed-import python3 -m memory_fabric.cli --config-root /tmp/mfp041-config-valid-deployed.6vwaaR --memory-tags "project=probe-mfp041,grade=verified,chat_id=c,thread_id=t" status
```

Exit code: `0`. Verbatim output:

```json
{
  "status": "ok",
  "ok": true,
  "nonce": "b3a35ff181454a45afd045fcc4d18fe3",
  "tags": {
    "project": "probe-mfp041",
    "grade": "verified",
    "chat_id": "c",
    "thread_id": "t"
  }
}
```

## Worktree gates

The worktree environment was provisioned with `UV_LINK_MODE=copy uv venv` and `UV_LINK_MODE=copy uv pip install -e '.[dev]'`.

`python3 -m pytest tests -q` (via `.venv/bin/python`), exit code `0`:

```text
761 passed in 56.30s
```

`python3 -m ruff check .` (via `.venv/bin/python`), exit code `0`:

```text
All checks passed!
```

`python3 -m ruff format --check .` (via `.venv/bin/python`), exit code `0`:

```text
86 files already formatted
```
