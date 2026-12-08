# MFP-067 README-only walkthrough transcript (2026-12-08T11:48:53Z)
# README lines followed verbatim, with two safe substitutions:
#   <venv> -> /tmp/mfp067-venv-final-636228 (fresh venv, uv pip install of the rebuilt wheel)
#   ~/.hermes -> /tmp/mfp067-hermes-home2 (scratch HERMES_HOME; live ~/.hermes/plugins NEVER written)

$ uv venv /tmp/mfp067-venv-final-636228
Using CPython 3.12.13
Creating virtual environment at: /tmp/mfp067-venv-final-636228

$ uv pip install --python /tmp/mfp067-venv-final-636228/bin/python dist/memory_fabric-0.1.0-py3-none-any.whl
Installed 1 package in 24ms
 + memory-fabric==0.1.0 (from file:///home/kara/worktrees/memory-fabric-plugin-MFP-067/dist/memory_fabric-0.1.0-py3-none-any.whl)

# README claim check: plugin.yaml at venv root
-rw-rw-r-- 1 kara kara 2950 Dec  8 06:48 /tmp/mfp067-venv-final-636228/plugin.yaml
# README claim check: package at <venv>/lib/python3.12/site-packages/memory_fabric/
/tmp/mfp067-venv-final-636228/lib/python3.12/site-packages/memory_fabric/__init__.py

$ mkdir -p /tmp/mfp067-hermes-home2/plugins/memory-fabric/
$ cp -a /tmp/mfp067-venv-final-636228/lib/python3.12/site-packages/memory_fabric/. /tmp/mfp067-hermes-home2/plugins/memory-fabric/
$ cp /tmp/mfp067-venv-final-636228/plugin.yaml /tmp/mfp067-hermes-home2/plugins/memory-fabric/

$ HERMES_HOME=/tmp/mfp067-hermes-home2 hermes plugins list --json   # fabric row:
[
  {
    "name": "memory-fabric",
    "status": "not enabled",
    "version": "0.1.0",
    "description": "Memory Fabric (H3) memory provider: fail-closed identity grading, a live git-backed profile config at ~/.hermes/memory-fabric/<profile>.yaml, budgeted layer mounts, file-backed slices, and the fabric_* tool surface. Layer logic only \u2014 storage belongs to DuckBrain (two-system law).",
    "source": "user",
    "removed": null
  }
]

# live-surface safety: ~/.hermes/plugins/memory-fabric is the PRE-EXISTING production
# deploy (README deploy-parity target, newest mtime 2026-12-07T09:47). This session wrote
# NOTHING there: `find ~/.hermes/plugins/memory-fabric -newermt '2026-12-08 11:30'` = 0 paths.
# The plugins-list check above ran against the scratch HERMES_HOME copy only.
#
# Verification path disclosure: hermes resolves its plugin dir as get_hermes_home()/plugins,
# and get_hermes_home() honors the HERMES_HOME env var (hermes_constants.get_process_hermes_home).
# HERMES_HOME=<scratch> is therefore a genuine plugin-dir override: the same discovery code
# path ran the same layout. The only untested delta vs a real user machine is the home ROOT,
# not the plugin surface.
