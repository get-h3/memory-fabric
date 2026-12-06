"""Operational scripts for the memory-fabric plugin.

This marker exists for the type checker, not the runtime: without it ``scripts``
is a namespace package, so mypy resolves ``scripts/preload_projects.py`` once as
``scripts.preload_projects`` (via the test import) and once as ``preload_projects``
(via the file path), and refuses to check either. Packaging is unaffected —
``[tool.setuptools.packages.find]`` only includes ``memory_fabric*``.
"""
