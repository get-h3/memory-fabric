"""MFP-018 packaging and clean-container gate contracts (stdlib parsing only)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
CONTAINER_GATE = REPO_ROOT / "scripts" / "container_gate.sh"


def _project() -> dict:
    with PYPROJECT.open("rb") as handle:
        return tomllib.load(handle)


def _concrete_pins(requirements: list[str]) -> dict[str, str]:
    pins = {}
    for requirement in requirements:
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([^=]+)", requirement)
        assert match is not None, f"dev requirement is not an exact pin: {requirement}"
        pins[match.group(1).lower()] = match.group(2)
    return pins


def test_pyproject_exists_and_parses_with_stdlib_tomllib():
    document = _project()
    assert document["project"]["name"] == "memory-fabric"
    assert document["project"]["version"] == "0.1.0"
    assert document["build-system"]["build-backend"] == "setuptools.build_meta"


def test_python_is_pinned_to_the_312_line():
    assert _project()["project"]["requires-python"] == ">=3.12,<3.13"


def test_runtime_is_stdlib_only_and_dev_test_dependencies_are_pinned():
    project = _project()["project"]
    assert project["dependencies"] == []
    pins = _concrete_pins(project["optional-dependencies"]["dev"])
    required = {"hermes-agent", "pyyaml", "pytest", "ruff"}
    assert required <= pins.keys()
    assert all(version and version.strip() == version for version in pins.values())


def test_package_discovery_and_shipped_default_are_explicit():
    setuptools = _project()["tool"]["setuptools"]
    assert setuptools["packages"]["find"]["include"] == ["memory_fabric*"]
    assert "defaults/coding.yaml" in setuptools["package-data"]["memory_fabric"]
    assert (REPO_ROOT / "memory_fabric" / "defaults" / "coding.yaml").is_file()


def test_every_shipped_profile_template_is_packaged():
    """MFP-045 AC1: the named preset set ships in the package, not just the repo."""
    package_data = _project()["tool"]["setuptools"]["package-data"]["memory_fabric"]
    for name in ("coding", "review", "ops", "research"):
        assert f"defaults/{name}.yaml" in package_data
        assert (REPO_ROOT / "memory_fabric" / "defaults" / f"{name}.yaml").is_file()


def test_source_and_editable_test_imports_share_one_package_path():
    assert _project()["tool"]["pytest"]["ini_options"]["pythonpath"] == ["."]


def test_tests_are_a_package_with_unique_conftest_and_stub_imports():
    assert (REPO_ROOT / "tests" / "__init__.py").is_file()
    # Split literals below so this file is not a finding in its own scan.
    for forbidden in (
        "from con" + "ftest import",
        "from acceptance_" + "stub import",
    ):
        for path in (REPO_ROOT / "tests").rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert forbidden not in text, (
                f"{path}: use a tests.* import so pytest and mypy resolve one module"
            )


def test_container_gate_is_executable_and_uses_the_bare_python_image():
    assert os.access(CONTAINER_GATE, os.X_OK), "container gate must be executable"
    script = CONTAINER_GATE.read_text(encoding="utf-8")
    assert "python:3.12-slim" in script
    assert "docker build" not in script
    assert "/source:ro" in script


def test_container_gate_performs_only_the_declared_install_then_both_suites():
    script = CONTAINER_GATE.read_text(encoding="utf-8")
    install = "run python -m pip install -e '.[dev]'"
    full = "python -m pytest tests -q"
    battery = "python -m pytest tests/test_acceptance_battery.py -q"
    assert install in script
    assert full in script
    assert battery in script
    assert f"run runuser -u mfpuser -- env HOME=/home/mfpuser {full}" in script
    assert f"run runuser -u mfpuser -- env HOME=/home/mfpuser {battery}" in script
    assert script.index(install) < script.index(full) < script.index(battery)


# --- RELEASE-008 / RELEASE-003: release artifact inventory -------------------

# The documented inventory (docs/releases.md): both v0.1.0 artifacts carry the
# Hermes plugin manifest and the MIT LICENSE.
WHEEL_MANIFEST_SUFFIX = ".data/data/plugin.yaml"
SDIST_MANIFEST_SUFFIX = "/plugin.yaml"
WHEEL_LICENSE_SUFFIX = ".dist-info/licenses/LICENSE"
SDIST_LICENSE_SUFFIX = "/LICENSE"


def _build_artifacts(out_dir: Path) -> tuple[Path, Path]:
    """Build the sdist and wheel exactly as a release does, out of tree.

    The build runs on a throwaway copy of the source tree so backend
    byproducts (*.egg-info) can never touch the real checkout.
    """
    source_copy = out_dir / "source"
    shutil.copytree(
        REPO_ROOT,
        source_copy,
        ignore=shutil.ignore_patterns(
            ".git", ".venv", "dist", "__pycache__", "*.egg-info", ".pytest_cache"
        ),
    )
    subprocess.run(
        [sys.executable, "-m", "build", "--outdir", str(out_dir), str(source_copy)],
        check=True,
        capture_output=True,
        text=True,
    )
    wheels = list(out_dir.glob("*.whl"))
    sdists = list(out_dir.glob("*.tar.gz"))
    assert len(wheels) == 1, f"expected exactly one wheel, got {wheels}"
    assert len(sdists) == 1, f"expected exactly one sdist, got {sdists}"
    return wheels[0], sdists[0]


def test_built_wheel_and_sdist_carry_the_plugin_manifest(tmp_path):
    version = _project()["project"]["version"]
    wheel, sdist = _build_artifacts(tmp_path)

    manifest_bytes = (REPO_ROOT / "plugin.yaml").read_bytes()
    license_bytes = (REPO_ROOT / "LICENSE").read_bytes()

    with zipfile.ZipFile(wheel) as archive:
        wheel_names = archive.namelist()
        wheel_manifest = f"memory_fabric-{version}{WHEEL_MANIFEST_SUFFIX}"
        assert wheel_manifest in wheel_names, (
            f"wheel omits the Hermes plugin manifest {wheel_manifest}: {wheel_names}"
        )
        assert archive.read(wheel_manifest) == manifest_bytes
        wheel_license = f"memory_fabric-{version}{WHEEL_LICENSE_SUFFIX}"
        assert wheel_license in wheel_names, (
            f"wheel omits the MIT license {wheel_license}: {wheel_names}"
        )
        assert archive.read(wheel_license) == license_bytes

    with tarfile.open(sdist) as archive:
        sdist_names = archive.getnames()
        sdist_manifest = f"memory_fabric-{version}{SDIST_MANIFEST_SUFFIX}"
        assert sdist_manifest in sdist_names, (
            f"sdist omits the Hermes plugin manifest {sdist_manifest}: {sdist_names}"
        )
        extracted = archive.extractfile(sdist_manifest)
        assert extracted is not None
        assert extracted.read() == manifest_bytes
        sdist_license = f"memory_fabric-{version}{SDIST_LICENSE_SUFFIX}"
        assert sdist_license in sdist_names, (
            f"sdist omits the MIT license {sdist_license}: {sdist_names}"
        )
        extracted_license = archive.extractfile(sdist_license)
        assert extracted_license is not None
        assert extracted_license.read() == license_bytes


def test_build_floor_pins_pep639_license_support():
    """RELEASE-003 failure-path detector: a toolchain downgrade must fail LOUD.

    ``license-files`` (PEP 639) is what carries LICENSE into the wheel's
    ``dist-info/licenses/``; setuptools older than 77 ignores it silently, so
    the wheel would ship without the license while every other surface still
    looked correct. Pin the floor and the declaration here so such a
    downgrade breaks the suite instead of a release artifact.
    """
    data = _project()
    requires = data["build-system"]["requires"]
    floors = [
        int(match.group(1))
        for entry in requires
        if (match := re.fullmatch(r"setuptools>=(\d+)", entry.strip()))
    ]
    assert floors, f"build-system.requires must pin a setuptools floor: {requires}"
    assert max(floors) >= 77, (
        "setuptools>=77 is the minimum that honours PEP 639 license-files; "
        f"found {requires}"
    )
    assert data["project"].get("license-files") == ["LICENSE"], (
        "project.license-files must declare LICENSE or the wheel omits it: "
        f"{data['project'].get('license-files')!r}"
    )
