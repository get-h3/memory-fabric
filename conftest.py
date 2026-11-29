"""Test-local root conftest: puts the plugin repo root on sys.path.

pytest inserts the directory of a root conftest.py into sys.path (prepend
import mode), which is what makes ``import memory_fabric`` resolve in this
repo without any packaging extras.
"""
