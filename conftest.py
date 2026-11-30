"""Test-local root conftest: documents the single package import path.

``pyproject.toml`` sets pytest's ``pythonpath`` to the checkout root, and the
container gate installs this same checkout editable. Both in-repo and installed
pytest runs therefore resolve the same ``memory_fabric`` sources without any
test-owned ``sys.path`` mutation.
"""
