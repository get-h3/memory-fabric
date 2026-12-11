"""Install / grant UX tests (MFP-010): plugin manifest, CLI surface, backup paths.

Coverage map:
  * ``plugin.yaml`` is a valid Hermes manifest: keys, dotted targets that RESOLVE,
    ``provides_tools`` in lockstep with ``tools.py``, and a ``config_schema`` whose
    four fields carry the documented defaults — with no field that could hold a key.
  * ``memory_fabric/cli.py`` honours the Hermes seam (``register_cli`` + ``set_defaults``),
    stays stdlib-only when imported BY PATH (that is how Hermes loads it), and every
    subcommand emits one typed JSON object: status / config show / config set / receipt.
  * the parked (``enabled=false``) path is deterministic and touches no provider I/O.
  * config ``set`` only touches whitelisted keys, refuses secrets instead of storing
    them, and validates a rewritten layer budget through the profile loader first.
  * ``backup_paths`` / ``get_status_config`` point at the LIVE profile, never the
    plugin tree (protocol doc sec 2).

Bind-free: no test opens a socket (``no_network`` arms an audit hook), and every
settings read/write goes through an injected store — the live Hermes config is never
read or written here.
"""

from __future__ import annotations

import importlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import memory_fabric.cli as cli
from memory_fabric import MemoryFabricProvider
from memory_fabric.config import DEFAULT_PROFILE, load_profile, profile_path
from memory_fabric.tools import tool_names

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "plugin.yaml"
PLUGIN_PACKAGE_DIR = REPO_ROOT / "memory_fabric"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def manifest() -> dict:
    import yaml

    return yaml.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))


class FakeStore:
    """Stand-in for hermes_cli.plugins_settings: records writes, never touches disk."""

    source = "hermes-plugins-settings"

    def __init__(self, values=None, refuse=None):
        self.values = dict(values or {})
        self.writes = []
        self.refuse = refuse

    def read(self):
        return dict(self.values)

    def write(self, key, value):
        if self.refuse is not None:
            raise self.refuse
        self.writes.append((key, value))
        self.values[key] = value


@pytest.fixture
def run_cli(monkeypatch):
    """Invoke the CLI in-process with an injected settings store and park notice."""

    def _run(*argv, store=None, notice=""):
        monkeypatch.setattr(cli, "settings_store", lambda *args, **kwargs: store)
        monkeypatch.setattr(cli, "parked_notice", lambda: notice)
        out = io.StringIO()
        code = cli.main(list(argv), out=out)
        text = out.getvalue()
        return code, json.loads(text), text

    return _run


# ---------------------------------------------------------------------------
# plugin.yaml — the manifest Hermes discovers
# ---------------------------------------------------------------------------


def test_manifest_parses_with_required_identity():
    data = manifest()
    assert data["name"] == "memory-fabric"
    assert data["version"] == "0.1.0"
    assert data["manifest_version"] == 1
    assert data["api_version"] == 1
    assert data["license"] == "MIT"
    assert data["kind"] == "exclusive"  # one memory provider per profile
    assert isinstance(data["description"], str) and len(data["description"]) > 40


def test_manifest_targets_resolve_to_real_objects():
    data = manifest()
    provider_ref = data["register_memory_provider"]
    module_name, _, attribute = provider_ref.partition(":")
    module = importlib.import_module(module_name)
    provider_cls = getattr(module, attribute)
    assert provider_cls is MemoryFabricProvider
    # The container's dev extra makes this assertion mandatory there. A bare
    # host interpreter used only by GitReins may not ship Hermes; only that
    # non-Hermes host arm skips, matching the pre-existing optional integration
    # policy (and never the clean-container gate).
    agent_memory_provider = pytest.importorskip("agent.memory_provider")
    assert issubclass(provider_cls, agent_memory_provider.MemoryProvider)

    cli_ref = data["register_cli"]
    cli_module, _, cli_attribute = cli_ref.partition(":")
    assert importlib.import_module(cli_module) is cli
    assert getattr(cli, cli_attribute) is cli.register_cli


def test_manifest_provides_tools_match_tools_py():
    """A declared tool the provider cannot serve (or vice versa) is a silent 404."""
    assert sorted(manifest()["provides_tools"]) == sorted(tool_names())


def test_manifest_config_schema_shape_and_defaults():
    schema = manifest()["config_schema"]
    assert set(schema) == {"base_url", "api_key_env", "profile", "enabled"}
    assert schema["base_url"]["default"] == "http://127.0.0.1:3000"
    assert schema["api_key_env"]["default"] == cli.DEFAULT_API_KEY_ENV
    assert schema["profile"]["default"] == DEFAULT_PROFILE
    assert schema["enabled"]["default"] is True
    assert str(schema["enabled"]["type"]).lower() in {"bool", "boolean"}
    for key in ("base_url", "api_key_env", "profile"):
        assert str(schema[key]["type"]).lower() in {"str", "string"}
        assert schema[key].get("description")


def test_manifest_declares_no_value_field_for_the_key():
    """Secrets stay env-referenced: a schema field holding a key would be the defect."""
    schema = manifest()["config_schema"]
    for key, spec in schema.items():
        assert "value" not in spec, f"{key} declares a literal value"
        assert not key.lower().endswith(
            ("_key", "_token", "_secret")
        )  # api_key_env is a NAME
    # api_key_env's default must look like an env var NAME, never a key
    import re

    assert re.fullmatch(r"[A-Z][A-Z0-9_]*", schema["api_key_env"]["default"])
    optional_env = {entry["name"]: entry for entry in manifest()["optional_env"]}
    assert optional_env[cli.DEFAULT_API_KEY_ENV]["secret"] is True


def test_manifest_declares_no_install_dependencies():
    """Stdlib-only package: a declared dependency would be an invented one.

    Hermes surfaces ``pip_dependencies`` as a memory-provider setup step, so listing a
    dependency the code is built to run without turns install into a nag.
    """
    data = manifest()
    assert data["requires_env"] == []
    assert data.get("pip_dependencies") == []
    assert data.get("python_dependencies") in (None, [])


def test_missing_yaml_degrades_fail_closed_instead_of_being_a_dependency():
    """PREMISE for the empty dependency list: config.py survives an absent yaml parser.

    ``load_profile`` must raise the typed ConfigError (fail-closed) rather than
    ImportError — if this ever stops holding, the empty ``pip_dependencies`` list in
    plugin.yaml becomes a lie and the manifest has to declare the parser again.
    """
    probe = textwrap.dedent(
        """
        import sys

        class _BlockYaml:
            def find_spec(self, name, path=None, target=None):
                if name == "yaml" or name.startswith("yaml."):
                    raise ImportError("yaml blocked: fail-closed premise")
                return None

        sys.meta_path.insert(0, _BlockYaml())
        sys.path.insert(0, sys.argv[1])

        import memory_fabric.config as config

        assert config._YAML_AVAILABLE is False, "yaml was importable; the premise is void"
        try:
            config.load_profile("coding")
        except config.ConfigError as exc:
            print(str(exc))
        else:
            raise AssertionError("load_profile must fail closed when yaml is absent")
        """
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe, str(REPO_ROOT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "fail-closed" in proc.stdout, proc.stdout


def test_manifest_is_accepted_by_the_installed_hermes_parser():
    """Exercise the real Hermes parser on every supported dev environment.

    Current Hermes exposes ``plugins_manifest`` including config-schema type
    validation. PyPI 0.19.0 predates that module but still ships the real
    ``PluginManager`` manifest parser; its exposed fields are asserted here,
    while ``test_manifest_config_schema_shape_and_defaults`` covers the schema
    itself. Neither arm is optional: a clean container must not skip this test.
    """
    if importlib.util.find_spec("hermes_cli") is not None and (
        importlib.util.find_spec("hermes_cli.plugins_manifest") is not None
    ):
        plugins_manifest = importlib.import_module("hermes_cli.plugins_manifest")
        parsed = plugins_manifest.parse_manifest_file(
            MANIFEST_PATH, REPO_ROOT, "user", ""
        )
        assert parsed is not None
        assert parsed.name == "memory-fabric"
        assert parsed.config_schema["api_key_env"]["default"] == cli.DEFAULT_API_KEY_ENV
        defaults = {
            key: spec.get("default")
            for key, spec in parsed.config_schema.items()
            if "default" in spec
        }
        assert (
            plugins_manifest.validate_config_schema(
                "memory-fabric", parsed.config_schema, defaults
            )
            == []
        )
        return

    hermes_plugins = pytest.importorskip("hermes_cli.plugins")
    parsed = hermes_plugins.PluginManager()._parse_manifest(
        MANIFEST_PATH, REPO_ROOT, "user", ""
    )
    assert parsed is not None
    assert parsed.name == "memory-fabric"
    assert parsed.kind == "exclusive"
    assert parsed.requires_env == []
    assert sorted(parsed.provides_tools) == sorted(tool_names())


def test_cli_module_is_stdlib_only_when_imported_by_path():
    """Hermes imports cli.py BY PATH during argparse setup — it must not pull the runtime."""
    probe = (
        "import importlib.util, sys;"
        f"spec = importlib.util.spec_from_file_location('mfp_cli_probe', {str(PLUGIN_PACKAGE_DIR / 'cli.py')!r});"
        "mod = importlib.util.module_from_spec(spec); sys.modules['mfp_cli_probe'] = mod;"
        "spec.loader.exec_module(mod);"
        "leaked = [m for m in ('memory_fabric', 'memory_fabric.controller', 'agent', 'memory_fabric.cli')"
        " if m in sys.modules];"
        "print(','.join(leaked) or 'clean');"
        "print(callable(mod.register_cli))"
    )
    proc = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    leaked, callable_flag = proc.stdout.split()
    assert leaked == "clean", f"importing cli.py by path imported {leaked}"
    assert callable_flag == "True"


def test_cli_resolves_its_siblings_in_an_installed_plugin_dir(tmp_path):
    """An INSTALLED plugin has no top-level ``memory_fabric`` module — the CLI must cope.

    Hermes execs ``<plugins>/memory-fabric/cli.py`` under a synthetic package that was
    never executed, with the plugin directory flat (``__init__.py``, ``cli.py``,
    ``config.py``, ``defaults/`` …). A hardcoded ``from memory_fabric import config``
    therefore raises ModuleNotFoundError and every command answers INTERNAL_ERROR —
    exactly what the real-loader install probe measured before ``_sibling()``.
    """
    plugin_dir = tmp_path / "plugins" / "memory-fabric"
    plugin_dir.mkdir(parents=True)
    for item in PLUGIN_PACKAGE_DIR.iterdir():
        if item.name == "__pycache__":
            continue
        if item.is_dir():
            shutil.copytree(item, plugin_dir / item.name)
        else:
            shutil.copy2(item, plugin_dir / item.name)
    profiles = tmp_path / "memory-fabric"
    profiles.mkdir()
    shutil.copy2(
        PLUGIN_PACKAGE_DIR / "defaults" / "coding.yaml", profiles / "coding.yaml"
    )

    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    env["MEMORY_FABRIC_CONFIG_ROOT"] = str(profiles)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    # PREMISE: the flat installed shape must not resolve the checkout through
    # an editable install's .pth entry. Block that absolute package in BOTH the
    # control and the real harness, or MFP-018 would make this test pass for the
    # wrong reason (a hardcoded `import memory_fabric` could reach the checkout).
    block_checkout = textwrap.dedent(
        """
        import sys

        class _BlockCheckoutMemoryFabric:
            def find_spec(self, name, path=None, target=None):
                if name == "memory_fabric" or name.startswith("memory_fabric."):
                    raise ModuleNotFoundError("checkout package blocked by install probe")
                return None

        sys.meta_path.insert(0, _BlockCheckoutMemoryFabric())
        """
    )
    control = subprocess.run(
        [sys.executable, "-c", block_checkout + "\nimport memory_fabric\n"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        env=env,
    )
    assert control.returncode != 0, (
        "the checkout is importable despite the explicit block; the premise is void"
    )

    harness = block_checkout + textwrap.dedent(
        """
        import argparse, importlib.util, sys, types
        from pathlib import Path

        plugin_dir = Path(sys.argv[1])
        package = "_installed_memory_provider_probe"
        parent = types.ModuleType(package)
        parent.__path__ = [str(plugin_dir)]
        sys.modules[package] = parent

        spec = importlib.util.spec_from_file_location(
            f"{package}.cli", str(plugin_dir / "cli.py")
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)

        parser = argparse.ArgumentParser()
        subparsers = parser.add_subparsers(dest="command")
        group = subparsers.add_parser("memory-fabric")
        module.register_cli(group)
        args = parser.parse_args(["memory-fabric", "config", "show"])
        sys.exit(args.func(args))
        """
    )
    proc = subprocess.run(
        [sys.executable, "-c", harness, str(plugin_dir)],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["status"] == "ok"
    assert payload["config_path"] == str(profiles / "coding.yaml")
    assert [layer["id"] for layer in payload["layers"]] == [
        "L2-project",
        "L3-task",
        "L-file",
    ]


# ---------------------------------------------------------------------------
# CLI seam
# ---------------------------------------------------------------------------


def test_register_cli_wires_func_because_the_handler_name_cannot_exist():
    """The loader looks up ``memory-fabric_command`` — not an identifier, so never found."""
    import argparse

    assert getattr(cli, "memory-fabric_command", None) is None
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    command = subparsers.add_parser("memory-fabric")
    cli.register_cli(command)
    args = parser.parse_args(["memory-fabric", "status"])
    assert getattr(args, "func", None) is cli.main_from_namespace


def test_effective_settings_falls_back_to_the_manifest_defaults():
    settings = cli.effective_settings(store=None)
    assert settings["base_url"] == "http://127.0.0.1:3000"
    assert settings["api_key_env"] == cli.DEFAULT_API_KEY_ENV
    assert settings["profile"] == DEFAULT_PROFILE
    assert settings["enabled"] is True
    assert settings["settings_source"] == "manifest-defaults"


def test_effective_settings_lets_the_store_win():
    store = FakeStore({"profile": "cos", "base_url": "http://duckbrain:3000/"})
    settings = cli.effective_settings(store=store)
    assert settings["profile"] == "cos"
    assert settings["base_url"] == "http://duckbrain:3000/"
    assert settings["enabled"] is True  # untouched keys keep their declared default


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------


def test_status_is_network_free_and_reports_a_missing_profile(
    run_cli, tmp_path, no_network
):
    root = str(tmp_path / "profiles")
    (tmp_path / "profiles").mkdir()
    code, payload, _text = run_cli("status", "--config-root", root, store=FakeStore())
    assert code == 0
    assert payload["status"] == "ok"
    assert payload["provider"] == "memory-fabric"
    assert payload["available"] is False
    assert "not found" in payload["unavailable_reason"]
    assert payload["config_path"] == profile_path("coding", root)
    assert payload["initialized"] is False  # initialize() mounts T0: never from status
    assert payload["stats"]["mounts"] == 0


def test_status_reports_available_profile(run_cli, config_root, no_network):
    code, payload, _text = run_cli(
        "status", "--config-root", config_root, store=FakeStore()
    )
    assert code == 0
    assert payload["available"] is True
    assert payload["unavailable_reason"] == ""
    assert payload["state"]["backup_paths"] == [profile_path("coding", config_root)]


def test_status_profile_precedence(run_cli, tmp_path, no_network):
    """explicit --profile beats the setting beats the built-in default."""
    root = str(tmp_path)
    _code, payload, _text = run_cli(
        "status",
        "--config-root",
        root,
        "--profile",
        "cos",
        store=FakeStore({"profile": "acme"}),
    )
    assert payload["profile"] == "cos"
    _code, payload, _text = run_cli(
        "status", "--config-root", root, store=FakeStore({"profile": "acme"})
    )
    assert payload["profile"] == "acme"
    _code, payload, _text = run_cli("status", "--config-root", root, store=FakeStore())
    assert payload["profile"] == DEFAULT_PROFILE


def test_status_accepts_options_after_the_subcommand(run_cli, tmp_path, no_network):
    """Both positions work: argparse subparser defaults must not clobber the group value."""
    root = str(tmp_path)
    _code, before, _text = run_cli("--config-root", root, "status", store=FakeStore())
    _code, after, _text = run_cli("status", "--config-root", root, store=FakeStore())
    assert before["config_path"] == after["config_path"] == profile_path("coding", root)


def test_status_parked_is_deterministic_and_does_no_provider_io(
    run_cli, config_root, monkeypatch
):
    def explode(*_args, **_kwargs):  # pragma: no cover - only fires on a regression
        raise AssertionError("parked status must not construct the provider")

    monkeypatch.setattr(cli, "make_provider", explode)
    code, payload, _text = run_cli(
        "status", "--config-root", config_root, store=FakeStore({"enabled": False})
    )
    assert code == 0
    assert payload == {
        "status": "parked",
        "ok": True,
        "provider": "memory-fabric",
        "reason": "plugin disabled",
    }


def test_status_parked_when_hermes_parks_the_provider(
    run_cli, config_root, monkeypatch
):
    def explode(*_args, **_kwargs):  # pragma: no cover
        raise AssertionError("parked status must not construct the provider")

    monkeypatch.setattr(cli, "make_provider", explode)
    code, payload, _text = run_cli(
        "status",
        "--config-root",
        config_root,
        store=FakeStore(),
        notice="⚠ turned off: plugins.disabled",
    )
    assert code == 0
    assert payload["status"] == "parked"
    assert payload["reason"] == "plugin disabled"
    assert "plugins.disabled" in payload["notice"]


# ---------------------------------------------------------------------------
# --fabric-profile vs --profile (MFP-022): two namespaces, one alias
# ---------------------------------------------------------------------------


def _seed_scratch_profile(config_root: str) -> None:
    """A second fabric profile so status path math has a real target."""
    shutil.copy2(
        PLUGIN_PACKAGE_DIR / "defaults" / "coding.yaml",
        Path(config_root) / "scratch.yaml",
    )


def test_fabric_profile_flag_selects_the_fabric_config_profile(
    run_cli, config_root, no_network
):
    """MFP-022: --fabric-profile NAME resolves <config-root>/<NAME>.yaml in status JSON."""
    _seed_scratch_profile(config_root)
    store = FakeStore({"profile": "acme"})  # the flag must beat the stored setting
    for argv in (
        ("--fabric-profile", "scratch", "status", "--config-root", config_root),
        ("status", "--config-root", config_root, "--fabric-profile", "scratch"),
    ):
        code, payload, _text = run_cli(*argv, store=store)
        assert code == 0
        assert payload["profile"] == "scratch"
        assert payload["config_path"] == profile_path("scratch", config_root)
        assert payload["state"]["config_path"] == payload["config_path"]


def test_profile_alias_still_selects_the_fabric_config_profile_standalone(
    run_cli, config_root, no_network
):
    """MFP-022: bare --profile stays a working alias where nothing claims it."""
    _seed_scratch_profile(config_root)
    code, payload, _text = run_cli(
        "status",
        "--config-root",
        config_root,
        "--profile",
        "scratch",
        store=FakeStore(),
    )
    assert code == 0
    assert payload["profile"] == "scratch"
    assert payload["config_path"] == profile_path("scratch", config_root)


def test_help_states_the_profile_namespace_split(capsys):
    """MFP-022: --help must say which namespace each profile flag selects."""
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--help"])
    assert excinfo.value.code == 0
    text = capsys.readouterr().out
    assert "--fabric-profile" in text
    assert "fabric config profile" in text
    assert "alias of --fabric-profile" in text
    assert "Hermes live-profile" in text
    assert "~/.hermes/profiles" in text


def test_missing_profile_refusal_names_the_flag_and_both_namespaces(run_cli, tmp_path):
    """MFP-022: CONFIG_NOT_FOUND names --fabric-profile and BOTH profile namespaces."""
    root = str(tmp_path / "profiles")
    (tmp_path / "profiles").mkdir()
    code, payload, _text = run_cli(
        "config",
        "set",
        "layer.L2-project.ceiling",
        "10",
        "--config-root",
        root,
        store=FakeStore(),
    )
    assert code == 1
    assert payload["code"] == "CONFIG_NOT_FOUND"
    assert payload["hint"].startswith("cp ")
    assert "--fabric-profile" in payload["hint"]
    assert "fabric config profile" in payload["hint"]
    assert "~/.hermes/profiles" in payload["hint"]


def test_config_show_missing_profile_setup_hint_names_both_namespaces(
    run_cli, tmp_path
):
    """MFP-022: the show-path setup hint carries the same two-namespace disambiguation."""
    root = str(tmp_path / "profiles")
    (tmp_path / "profiles").mkdir()
    code, payload, _text = run_cli(
        "config", "show", "--config-root", root, store=FakeStore()
    )
    assert code == 0
    assert payload["setup_hint"].startswith("cp ")
    assert "--fabric-profile" in payload["setup_hint"]
    assert "~/.hermes/profiles" in payload["setup_hint"]


# ---------------------------------------------------------------------------
# config show / set
# ---------------------------------------------------------------------------


def test_config_show_reports_live_paths_and_layers(run_cli, config_root, no_network):
    code, payload, _text = run_cli(
        "config", "show", "--config-root", config_root, store=FakeStore()
    )
    assert code == 0
    assert payload["config_path"] == profile_path("coding", config_root)
    assert payload["backup_paths"] == [profile_path("coding", config_root)]
    assert payload["config_error"] == ""
    assert {layer["id"] for layer in payload["layers"]} == {
        "L2-project",
        "L3-task",
        "L-file",
    }
    assert str(PLUGIN_PACKAGE_DIR) not in payload["config_path"]


def test_config_show_points_at_the_shipped_template_when_absent(
    run_cli, tmp_path, no_network
):
    root = str(tmp_path / "profiles")
    (tmp_path / "profiles").mkdir()
    code, payload, _text = run_cli(
        "config", "show", "--config-root", root, store=FakeStore()
    )
    assert code == 0
    assert "not found" in payload["config_error"]
    assert payload["template_path"].endswith("defaults/coding.yaml")
    assert payload["setup_hint"].startswith("cp ")
    assert payload["layers"] == []


def test_empty_file_backed_root_reports_manifest_defaults(tmp_path, no_network):
    root = tmp_path / "profiles"
    root.mkdir()

    out = io.StringIO()
    code = cli.main(["--config-root", str(root), "status"], out=out)
    assert code == 0, out.getvalue()
    status = json.loads(out.getvalue())
    assert status["settings"]["base_url"] == "http://127.0.0.1:3000"
    assert status["settings"]["settings_source"] == "manifest-defaults"

    out = io.StringIO()
    code = cli.main(["--config-root", str(root), "config", "show"], out=out)
    assert code == 0, out.getvalue()
    shown = json.loads(out.getvalue())
    assert shown["config_error"] == f"profile config not found: {root / 'coding.yaml'}"
    assert shown["settings"]["settings_source"] == "manifest-defaults"
    assert list(root.iterdir()) == []


def test_existing_empty_settings_document_owns_the_default_values(tmp_path, no_network):
    root = tmp_path / "profiles"
    root.mkdir()
    (root / cli.FILE_SETTINGS_NAME).write_text("{}\n", encoding="utf-8")

    out = io.StringIO()
    code = cli.main(["--config-root", str(root), "config", "show"], out=out)
    assert code == 0, out.getvalue()
    shown = json.loads(out.getvalue())
    assert shown["settings"]["base_url"] == "http://127.0.0.1:3000"
    assert shown["settings"]["settings_source"] == "file-config-root"


def test_file_settings_source_tracks_each_read_and_write(tmp_path, monkeypatch):
    store = cli._FileSettings(str(tmp_path))
    calls = []
    original = store._read_raw

    def read_once():
        calls.append(1)
        return original()

    monkeypatch.setattr(store, "_read_raw", read_once)
    assert cli.effective_settings(store)["settings_source"] == "manifest-defaults"
    assert len(calls) == 1
    store.write("base_url", "http://127.0.0.1:3100")
    assert store.source == "file-config-root"
    calls.clear()
    assert cli.effective_settings(store)["settings_source"] == "file-config-root"
    assert len(calls) == 1
    (tmp_path / cli.FILE_SETTINGS_NAME).unlink()
    assert cli.effective_settings(store)["settings_source"] == "manifest-defaults"
    (tmp_path / cli.FILE_SETTINGS_NAME).write_text("invalid", encoding="utf-8")
    assert cli.effective_settings(store)["settings_source"] == "manifest-defaults"


def test_default_root_without_settings_reports_manifest_defaults(
    tmp_path, monkeypatch, no_network
):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("MEMORY_FABRIC_CONFIG_ROOT", raising=False)
    monkeypatch.setattr(cli, "settings_store", lambda *args, **kwargs: None)

    out = io.StringIO()
    code = cli.main(["status"], out=out)
    assert code == 0, out.getvalue()
    status = json.loads(out.getvalue())
    assert status["settings"]["base_url"] == "http://127.0.0.1:3000"
    assert status["settings"]["settings_source"] == "manifest-defaults"


def test_config_show_never_prints_the_api_key(run_cli, config_root, monkeypatch):
    monkeypatch.setenv(cli.DEFAULT_API_KEY_ENV, "sk-do-not-print-me")
    code, payload, text = run_cli(
        "config", "show", "--config-root", config_root, store=FakeStore()
    )
    assert code == 0
    assert payload["settings"]["api_key_set"] is True
    assert "sk-do-not-print-me" not in text
    assert payload["settings"]["api_key_env"] == cli.DEFAULT_API_KEY_ENV


def test_config_set_writes_only_whitelisted_keys(run_cli):
    store = FakeStore()
    code, payload, _text = run_cli(
        "config", "set", "base_url", "http://duckbrain:3000", store=store
    )
    assert code == 0
    assert payload["changed"] == {"base_url": "http://duckbrain:3000"}
    assert store.writes == [("base_url", "http://duckbrain:3000")]


def test_config_set_refuses_unknown_keys(run_cli):
    store = FakeStore()
    code, payload, _text = run_cli("config", "set", "log_level", "debug", store=store)
    assert code == 2
    assert payload["code"] == "CONFIG_KEY_UNKNOWN"
    assert payload["known"] == list(cli.SETTING_KEYS)
    assert store.writes == []


@pytest.mark.parametrize(
    "key,value",
    [
        ("api_key_env", "sk-live-abcdef"),
        ("api_key_env", "not a name"),
        ("base_url", "duckbrain:3000"),
        ("profile", "../escape"),
        ("enabled", "maybe"),
    ],
)
def test_config_set_refuses_invalid_values(run_cli, key, value):
    store = FakeStore()
    code, payload, text = run_cli("config", "set", key, value, store=store)
    assert code == 2
    assert payload["code"] == "CONFIG_VALUE_INVALID"
    assert store.writes == []
    if key == "api_key_env":
        assert "sk-live-abcdef" not in text  # never echo a value that may be the key


def test_config_set_secret_refusal_points_at_env_not_a_file(run_cli):
    code, payload, text = run_cli(
        "config", "set", "api_key_env", "sk-live-abcdef", store=FakeStore()
    )
    assert code == 2
    assert cli.DEFAULT_API_KEY_ENV in payload["hint"]
    assert ".env" in payload["hint"]
    assert "sk-live-abcdef" not in text


def test_config_set_refuses_without_a_settings_store(run_cli):
    code, payload, _text = run_cli("config", "set", "enabled", "true", store=None)
    assert code == 1
    assert payload["code"] == "CONFIG_STORE_UNAVAILABLE"
    # AC3: the refusal names the exact requirement AND a working alternative command.
    assert "--config-root" in payload["hint"]
    assert "MEMORY_FABRIC_CONFIG_ROOT" in payload["hint"]
    assert "hermes plugins settings" in payload["hint"]


def test_file_backed_store_round_trips_inside_the_config_root(tmp_path):
    """``--config-root`` alone (no Hermes store) must write and read back the value."""
    root = str(tmp_path / "profiles")
    out = io.StringIO()
    code = cli.main(
        ["--config-root", root, "config", "set", "base_url", "http://127.0.0.1:3100"],
        out=out,
    )
    assert code == 0, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["changed"] == {"base_url": "http://127.0.0.1:3100"}
    assert payload["settings_source"] == "file-config-root"

    settings_path = Path(root) / cli.FILE_SETTINGS_NAME
    assert settings_path.is_file()
    assert json.loads(settings_path.read_text(encoding="utf-8")) == {
        "base_url": "http://127.0.0.1:3100"
    }

    out = io.StringIO()
    code = cli.main(["--config-root", root, "config", "show"], out=out)
    assert code == 0, out.getvalue()
    shown = json.loads(out.getvalue())
    assert shown["settings"]["base_url"] == "http://127.0.0.1:3100"
    assert shown["settings"]["settings_source"] == "file-config-root"
    # the settings document lives in the config root, never in the plugin tree
    assert str(PLUGIN_PACKAGE_DIR) not in str(settings_path)


def test_env_config_root_selects_the_file_backed_store(tmp_path, monkeypatch):
    root = tmp_path / "profiles"
    monkeypatch.setenv("MEMORY_FABRIC_CONFIG_ROOT", str(root))
    out = io.StringIO()
    code = cli.main(["config", "set", "enabled", "false"], out=out)
    assert code == 0, out.getvalue()
    assert json.loads(out.getvalue())["settings_source"] == "file-config-root"
    assert (root / cli.FILE_SETTINGS_NAME).is_file()

    out = io.StringIO()
    code = cli.main(["config", "show"], out=out)
    assert code == 0, out.getvalue()
    shown = json.loads(out.getvalue())
    assert shown["enabled"] is False
    assert shown["settings"]["settings_source"] == "file-config-root"


def test_file_backed_store_never_surfaces_secret_shaped_entries(tmp_path):
    """A hand-added secret entry stays on disk and never reaches the JSON output."""
    root = tmp_path / "profiles"
    root.mkdir()
    (root / cli.FILE_SETTINGS_NAME).write_text(
        json.dumps({"base_url": "http://duckbrain:3000", "api_key": "sk-live-secret"}),
        encoding="utf-8",
    )
    out = io.StringIO()
    code = cli.main(["--config-root", str(root), "config", "show"], out=out)
    assert code == 0, out.getvalue()
    text = out.getvalue()
    assert "sk-live-secret" not in text
    assert json.loads(text)["settings"]["base_url"] == "http://duckbrain:3000"
    # the secret is not deleted from the user's document — only never displayed — read path (config show) and write path (config set) both hold
    assert json.loads((root / cli.FILE_SETTINGS_NAME).read_text())["api_key"] == (
        "sk-live-secret"
    )

    # same guarantee on the WRITE path (MFP-025): config set must not delete it
    out2 = io.StringIO()
    code2 = cli.main(
        ["--config-root", str(root), "config", "set", "enabled", "false"],
        out=out2,
    )
    assert code2 == 0, out2.getvalue()
    assert "sk-live-secret" not in out2.getvalue()
    doc = json.loads((root / cli.FILE_SETTINGS_NAME).read_text(encoding="utf-8"))
    assert doc["enabled"] is False
    assert doc["api_key"] == ("sk-live-secret")


def test_config_set_preserves_hand_added_keys(tmp_path):
    """A hand-added non-whitelisted key survives config set on the write path.

    The read path filters foreign keys out of *output* (MFP-023); the write path
    must never drop them from the on-disk document (MFP-025). Before the fix,
    ``write`` re-serialized the whitelist-filtered ``read`` result, so the next
    ``config set`` silently deleted the hand-added entry.
    """
    root = tmp_path / "profiles"
    root.mkdir()
    settings_path = root / cli.FILE_SETTINGS_NAME
    settings_path.write_text(
        json.dumps({"base_url": "http://duckbrain:3000", "api_key": "sk-live-secret"}),
        encoding="utf-8",
    )
    out = io.StringIO()
    code = cli.main(
        ["--config-root", str(root), "config", "set", "enabled", "false"],
        out=out,
    )
    assert code == 0, out.getvalue()
    doc = json.loads(settings_path.read_text(encoding="utf-8"))
    # hand-added non-whitelisted key still present, value byte-for-byte
    assert doc["api_key"] == "sk-live-secret"
    assert doc["base_url"] == "http://duckbrain:3000"
    # ... and the requested change landed
    assert doc["enabled"] is False


def test_config_set_from_a_plain_shell_subprocess(tmp_path):
    """AC4: subprocess invocation (no hermes_cli importable) writes + shows the value."""
    root = tmp_path / "profiles"
    root.mkdir()
    harness = textwrap.dedent(
        """
        import sys

        class _BlockHermesCli:
            def find_spec(self, name, path=None, target=None):
                if name == "hermes_cli" or name.startswith("hermes_cli."):
                    raise ModuleNotFoundError("hermes_cli blocked by plain-shell probe")
                return None

        sys.meta_path.insert(0, _BlockHermesCli())
        from memory_fabric.cli import main

        raise SystemExit(main(sys.argv[1:]))
        """
    )
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    env["PYTHONPATH"] = str(REPO_ROOT)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("MEMORY_FABRIC_CONFIG_ROOT", None)

    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            harness,
            "--config-root",
            str(root),
            "config",
            "set",
            "base_url",
            "http://127.0.0.1:3100",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["changed"] == {"base_url": "http://127.0.0.1:3100"}
    assert payload["settings_source"] == "file-config-root"

    settings_path = root / cli.FILE_SETTINGS_NAME
    assert json.loads(settings_path.read_text(encoding="utf-8")) == {
        "base_url": "http://127.0.0.1:3100"
    }

    show = subprocess.run(
        [sys.executable, "-c", harness, "--config-root", str(root), "config", "show"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        env=env,
    )
    assert show.returncode == 0, show.stderr
    shown = json.loads(show.stdout)
    assert shown["settings"]["base_url"] == "http://127.0.0.1:3100"
    assert shown["settings"]["settings_source"] == "file-config-root"


def test_config_set_surfaces_hermes_write_refusals(run_cli):
    store = FakeStore(
        refuse=ValueError("'enabled' is not declared in the plugin's config_schema")
    )
    code, payload, _text = run_cli("config", "set", "enabled", "true", store=store)
    assert code == 1
    assert payload["code"] == "CONFIG_WRITE_REFUSED"


def test_config_set_enabled_false_round_trips_to_parked(run_cli, config_root):
    store = FakeStore()
    code, payload, _text = run_cli("config", "set", "enabled", "false", store=store)
    assert code == 0 and payload["changed"] == {"enabled": False}
    code, payload, _text = run_cli("status", "--config-root", config_root, store=store)
    assert payload["status"] == "parked"


def test_config_set_layer_ceiling_preserves_the_comment_column(run_cli, config_root):
    path = Path(profile_path("coding", config_root))
    before = path.read_text(encoding="utf-8")
    original_line = next(
        line for line in before.splitlines() if line.strip().startswith("ceiling: 1200")
    )
    hash_column = original_line.index("#")

    code, payload, _text = run_cli(
        "config",
        "set",
        "layer.L2-project.ceiling",
        "900",
        "--config-root",
        config_root,
        store=FakeStore(),
    )
    assert code == 0
    assert payload["changed"] == {"layer.L2-project.ceiling": 900}

    after = path.read_text(encoding="utf-8")
    updated_line = next(
        line for line in after.splitlines() if line.strip().startswith("ceiling: 900")
    )
    assert updated_line.index("#") == hash_column  # aligned table stays aligned
    assert "# chars; floor: 0" in updated_line
    assert load_profile("coding", config_root).layers[0].ceiling == 900
    # exactly one line changed on disk
    assert len(before.splitlines()) == len(after.splitlines())
    assert [line for line in after.splitlines() if line not in before.splitlines()] == [
        updated_line
    ]


def _layer_block(text: str, layer_id: str) -> str:
    """Text of one ``- id:`` block in a profile file (up to the next layer/top-level key)."""
    start = text.index(f"- id: {layer_id}")
    remainder = text[start + 1 :]
    for marker in ("\n  - id: ", "\nrules:", "\nengines:", "\nhold:", "\ntriggers:"):
        index = remainder.find(marker)
        if index != -1:
            remainder = remainder[:index]
    return remainder


def test_config_set_layer_inserts_a_missing_budget_key(run_cli, config_root):
    path = Path(profile_path("coding", config_root))

    # L2-project has no floor KEY (only a comment mentioning one) — the insert path is
    # what is under test, so assert the premise before relying on it.
    def floor_keys(text: str, layer_id: str) -> list:
        return [
            line
            for line in _layer_block(text, layer_id).splitlines()
            if line.lstrip().startswith("floor:")
        ]

    assert floor_keys(path.read_text(encoding="utf-8"), "L2-project") == []
    code, payload, _text = run_cli(
        "config",
        "set",
        "layer.L2-project.floor",
        "120",
        "--config-root",
        config_root,
        store=FakeStore(),
    )
    assert code == 0
    text = path.read_text(encoding="utf-8")
    block = _layer_block(text, "L2-project")
    assert floor_keys(text, "L2-project") == ["    floor: 120"]
    # inserted inside the L2-project block (after its last key), not after the document
    assert block.index("floor: 120") > block.index("rules: [recent-5, prd-on-load]")
    assert floor_keys(text, "L3-task") == ["    floor: 400"]


@pytest.mark.parametrize("value", ["0", "-5", "abc", "1.5"])
def test_config_set_layer_refuses_out_of_range(run_cli, config_root, value):
    path = Path(profile_path("coding", config_root))
    before = path.read_text(encoding="utf-8")
    code, payload, _text = run_cli(
        "config",
        "set",
        "layer.L2-project.ceiling",
        value,
        "--config-root",
        config_root,
        store=FakeStore(),
    )
    assert code == 2
    assert payload["code"] == "CONFIG_VALUE_INVALID"
    assert path.read_text(encoding="utf-8") == before


def test_config_set_layer_unknown_layer_lists_known_ids(run_cli, config_root):
    code, payload, _text = run_cli(
        "config",
        "set",
        "layer.L9-nope.ceiling",
        "10",
        "--config-root",
        config_root,
        store=FakeStore(),
    )
    assert code == 1
    assert payload["code"] == "LAYER_NOT_FOUND"
    assert payload["known_layers"] == ["L2-project", "L3-task", "L-file"]


def test_config_set_layer_refuses_when_the_profile_is_missing(run_cli, tmp_path):
    root = str(tmp_path / "profiles")
    (tmp_path / "profiles").mkdir()
    code, payload, _text = run_cli(
        "config",
        "set",
        "layer.L2-project.ceiling",
        "10",
        "--config-root",
        root,
        store=FakeStore(),
    )
    assert code == 1
    assert payload["code"] == "CONFIG_NOT_FOUND"
    assert payload["hint"].startswith("cp ")


def test_config_set_layer_refuses_to_write_an_invalid_profile(run_cli, config_root):
    """A profile that is already invalid (unknown source) is never rewritten."""
    path = Path(profile_path("coding", config_root))
    broken = path.read_text(encoding="utf-8").replace("source: file", "source: sqlite")
    path.write_text(broken, encoding="utf-8")
    code, payload, _text = run_cli(
        "config",
        "set",
        "layer.L3-task.ceiling",
        "1234",
        "--config-root",
        config_root,
        store=FakeStore(),
    )
    assert code == 1
    assert payload["code"] == "CONFIG_INVALID"
    assert path.read_text(encoding="utf-8") == broken


def test_config_set_layer_never_writes_into_the_plugin_tree(run_cli, config_root):
    template = PLUGIN_PACKAGE_DIR / "defaults" / "coding.yaml"
    before = template.read_bytes()
    code, _payload, _text = run_cli(
        "config",
        "set",
        "layer.L2-project.ceiling",
        "700",
        "--config-root",
        config_root,
        store=FakeStore(),
    )
    assert code == 0
    assert template.read_bytes() == before  # the shipped template is read-only input


def test_config_without_action_is_a_usage_error(run_cli):
    code, payload, _text = run_cli("config", store=FakeStore())
    assert code == 2
    assert payload["code"] == "USAGE"


# ---------------------------------------------------------------------------
# receipt
# ---------------------------------------------------------------------------


def test_receipt_is_a_typed_unavailable_not_a_fabrication(
    run_cli, config_root, no_network
):
    code, payload, _text = run_cli(
        "receipt", "--config-root", config_root, store=FakeStore()
    )
    assert code == 1
    assert payload["status"] == "unavailable"
    assert payload["ok"] is False
    assert payload["code"] == "NO_RECEIPT_SOURCE"
    assert payload["source"] == "none"
    assert "receipts" in payload["detail"]
    assert "receipts" not in payload  # no ledger rows invented


def test_no_subcommand_is_a_usage_error(run_cli):
    code, payload, _text = run_cli(store=FakeStore())
    assert code == 2
    assert payload["code"] == "USAGE"
    assert "status" in payload["hint"]


# ---------------------------------------------------------------------------
# provider install surface: backup_paths / get_status_config
# ---------------------------------------------------------------------------


def test_get_status_config_returns_live_profile_paths(make_provider, config_root):
    state = make_provider(profile="coding").get_status_config()
    live = profile_path("coding", config_root)
    assert state == {
        "profile": "coding",
        "config_path": live,
        "backup_paths": [live],
        "enabled": True,
    }
    assert str(PLUGIN_PACKAGE_DIR) not in live
    assert "defaults" not in live


def test_backup_paths_cover_the_live_profile_only(make_provider, config_root):
    provider = make_provider(profile="coding")
    assert provider.backup_paths() == (profile_path("coding", config_root),)
    for path in provider.backup_paths():
        assert not path.startswith(str(PLUGIN_PACKAGE_DIR))


def test_get_status_config_is_pure_path_math(make_provider, tmp_path, no_network):
    """No file read: a profile that does not exist still yields its live paths."""
    root = str(tmp_path / "absent")
    provider = MemoryFabricProvider(profile="cos", config_root=root)
    state = provider.get_status_config()
    assert state["config_path"] == profile_path("cos", root)
    assert state["profile"] == "cos"
    assert state["backup_paths"] == [profile_path("cos", root)]


def test_get_status_config_reports_the_enabled_flag(make_provider):
    assert make_provider(enabled=False).get_status_config()["enabled"] is False


def test_write_lands_key_when_fcntl_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "fcntl", None)
    store = cli._FileSettings(str(tmp_path))
    store.write("base_url", "http://127.0.0.1:3000")
    assert store.read().get("base_url") == "http://127.0.0.1:3000"


def test_write_lands_key_when_fcntl_available(tmp_path: Path) -> None:
    store = cli._FileSettings(str(tmp_path))
    store.write("base_url", "http://127.0.0.1:3001")
    assert store.read().get("base_url") == "http://127.0.0.1:3001"


def test_write_lock_raises_permission_error_when_os_open_fails(tmp_path, monkeypatch):
    from memory_fabric.cli import _FileSettings

    settings = _FileSettings(tmp_path)
    monkeypatch.setattr(
        "memory_fabric.cli.os.open",
        lambda *a, **k: (_ for _ in ()).throw(OSError("boom")),
    )
    import pytest

    with pytest.raises(PermissionError):
        with settings._write_lock():
            pass


def test_write_lock_raises_permission_error_when_flock_fails(tmp_path, monkeypatch):
    from memory_fabric.cli import _FileSettings
    import memory_fabric.cli as cli_mod
    import pytest

    original_open = cli_mod.os.open
    monkeypatch.setattr(cli_mod.os, "open", original_open)

    # fcntl present but flock raises
    class _FakeFcntl:
        LOCK_EX = 1
        LOCK_UN = 2

        def flock(self, descriptor, flag):
            raise OSError("lock boom")

    monkeypatch.setattr(cli_mod, "fcntl", _FakeFcntl())
    settings = _FileSettings(tmp_path)
    with pytest.raises(PermissionError):
        with settings._write_lock():
            pass


def test_write_lock_degrades_on_non_posix_without_fcntl(tmp_path, monkeypatch):
    from memory_fabric.cli import _FileSettings
    import memory_fabric.cli as cli_mod

    monkeypatch.setattr(cli_mod, "fcntl", None)
    settings = _FileSettings(tmp_path)
    settings.write("base_url", "http://127.0.0.1:9999")
    assert settings.read()["base_url"] == "http://127.0.0.1:9999"


# ---------------------------------------------------------------------------
# MFP-040: base_url must be parsed, never prefix-matched
# ---------------------------------------------------------------------------

MFP040_MALFORMED = ["http://", "https://", "http://:3000", "http:///path"]


@pytest.mark.parametrize("value", MFP040_MALFORMED)
def test_mfp040_config_set_refuses_hostless_base_url(run_cli, value):
    store = FakeStore()
    code, payload, _text = run_cli("config", "set", "base_url", value, store=store)
    assert code == 2
    assert payload["code"] == "CONFIG_VALUE_INVALID"
    assert store.writes == []


@pytest.mark.parametrize("value", MFP040_MALFORMED)
def test_mfp040_persisted_profile_bytes_unchanged_on_refusal(tmp_path, value):
    root = tmp_path / "cfg"
    root.mkdir()
    template = (REPO_ROOT / "memory_fabric" / "defaults" / "coding.yaml").read_text(
        encoding="utf-8"
    )
    path = root / "coding.yaml"
    path.write_text(template, encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(cli.CliRefusal) as excinfo:
        cli._coerce_setting("base_url", value)
    assert excinfo.value.code == "CONFIG_VALUE_INVALID"
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "value, stored",
    [
        ("http://127.0.0.1:3000", "http://127.0.0.1:3000"),
        ("http://127.0.0.1:3000/", "http://127.0.0.1:3000"),
    ],
)
def test_mfp040_valid_base_url_still_normalizes(value, stored):
    assert cli._coerce_setting("base_url", value) == stored


def test_mfp040_hostless_profile_config_fails_closed_and_names_base_url(tmp_path):
    root = tmp_path / "cfg"
    root.mkdir()
    template = (REPO_ROOT / "memory_fabric" / "defaults" / "coding.yaml").read_text(
        encoding="utf-8"
    )
    # point the engine wire base_url at a hostless value
    broken = template.replace(
        "base_url: http://127.0.0.1:3000", "base_url: http://:3000"
    )
    assert broken != template
    (root / "coding.yaml").write_text(broken, encoding="utf-8")
    with pytest.raises(Exception) as excinfo:
        load_profile("coding", str(root))
    assert "base_url" in str(excinfo.value)
    provider = MemoryFabricProvider(profile="coding", config_root=str(root))
    assert provider.is_available() is False
    assert "base_url" in provider.unavailable_reason()
