"""``hermes memory-fabric`` — install / grant / audit CLI for the memory provider.

WHY THIS FILE IS LOADED BY PATH: ``plugins.memory.discover_plugin_cli_commands()``
imports the *active* provider's ``cli.py`` during argparse setup, so the module body
must stay stdlib-only — importing ``memory_fabric`` here would drag the provider (and
the agent runtime behind it) into every ``hermes --help``. Handlers import the provider
lazily; tests pin that invariant.

Contract, taken verbatim from that seam:

* ``register_cli(subparser)`` is the ``setup_fn``;
* ``handler_fn`` is looked up as ``getattr(cli_mod, f"{provider}_command")`` — this
  provider is named ``memory-fabric``, which is not a Python identifier, so no such
  attribute can ever exist. ``register_cli`` therefore calls
  ``subparser.set_defaults(func=...)`` itself: the same seam, set from the setup half.

Every command prints ONE JSON object, so the surface is scriptable and the values are
the ones the provider acts on:

  status   network-free availability, parked state, ``stats()`` and ``get_status_config()``
  config   ``show`` effective non-secret settings + live paths / ``set`` a whitelist
  receipt  audit view; a typed "unavailable" today (no durable receipt source here)

Exit codes: 0 = ok (the parked state is ok), 1 = typed refusal/unavailable, 2 = usage.

Flag namespaces — do not confuse them: ``--fabric-profile NAME`` selects the
FABRIC config profile (``<config-root>/<NAME>.yaml``, e.g. ``coding``), and
``--profile NAME`` is kept as a compatibility alias of it. Under the ``hermes``
launcher the bare ``--profile`` is not reachable here: Hermes pre-parses
``--profile NAME`` (any argv position) as its own live profile
(``~/.hermes/profiles``), strips the flag, and refuses unknown names before
plugin code runs. Select a Hermes live profile with
``hermes --profile NAME memory-fabric …`` (before the subcommand); select a
fabric config profile with ``--fabric-profile`` after ``memory-fabric``.

Two-system law: this CLI writes exactly three kinds of thing — Hermes plugin settings
(through Hermes' own writer), a file-backed settings document INSIDE an explicitly
requested config root (``--config-root`` / ``MEMORY_FABRIC_CONFIG_ROOT``: the
second-machine / tests path, no core process required), and the live profile config's
layer budgets. It never writes under the plugin dir, never creates a secret file, and
never stores or prints a secret value: ``api_key_env`` holds a variable NAME and the
key itself stays in ``~/.hermes/.env``.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import json
import os
import re
import sys
import types
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

try:
    import fcntl  # POSIX advisory locks (stdlib; absent on non-POSIX hosts)
except ImportError:  # pragma: no cover - non-POSIX host: writes stay unlocked
    fcntl = None  # type: ignore[assignment]

PROVIDER = "memory-fabric"
DEFAULT_PROFILE = "coding"
DEFAULT_API_KEY_ENV = "DUCKBRAIN_FABRIC_API_KEY"
DEFAULT_BASE_URL = "http://127.0.0.1:3000"

#: Settings this CLI will write, and nothing else (unknown keys are a typed error).
SETTING_KEYS = ("base_url", "api_key_env", "profile", "enabled")
#: ``layer.<id>.ceiling`` / ``layer.<id>.floor`` rewrite the LIVE profile config.
LAYER_KEY_RE = re.compile(r"^layer\.(?P<layer>[^.]+)\.(?P<field>ceiling|floor)$")
_ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_USAGE_CODES = frozenset(
    {"CONFIG_KEY_UNKNOWN", "USAGE", "CONFIG_VALUE_INVALID", "LAYER_FIELD_INVALID"}
)
_BOOL_WORDS = {
    **dict.fromkeys(("1", "true", "yes", "on", "enabled"), True),
    **dict.fromkeys(("0", "false", "no", "off", "disabled"), False),
}
#: Sentinel: "argument not supplied" vs an explicit ``None`` (meaning "no store at all").
_UNSET = object()

#: Help text for the fabric config profile flags. ``--fabric-profile`` is the flag that
#: reaches this CLI under the ``hermes`` launcher; the bare ``--profile`` does not,
#: because Hermes pre-parses ``--profile NAME`` as its own live profile and strips it
#: before plugin code runs (the two namespaces are named in the text, fail-closed).
_FABRIC_PROFILE_HELP = (
    "fabric config profile: <config-root>/<NAME>.yaml, e.g. coding "
    "(default: the stored 'profile' setting, else 'coding')"
)
_PROFILE_ALIAS_HELP = (
    "compatibility alias of --fabric-profile (same fabric config profile); "
    "under `hermes`, --profile NAME is claimed by the Hermes live-profile "
    "selector (~/.hermes/profiles) before this CLI runs — use --fabric-profile"
)


# ---------------------------------------------------------------------------
# typed refusals
# ---------------------------------------------------------------------------


class CliRefusal(Exception):
    """A typed, printable refusal — never a traceback and never a fabricated result."""

    def __init__(
        self,
        code: str,
        reason: str,
        *,
        hint: str = "",
        detail: str = "",
        extra: Optional[Mapping[str, Any]] = None,
    ) -> None:
        self.code = code
        self.reason = reason
        self.hint = hint
        self.detail = detail
        self.extra = dict(extra or {})
        super().__init__(f"{code}: {reason}")

    @property
    def exit_code(self) -> int:
        return 2 if self.code in _USAGE_CODES else 1

    def payload(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "status": "error",
            "ok": False,
            "provider": PROVIDER,
            "code": self.code,
            "reason": self.reason,
        }
        if self.hint:
            payload["hint"] = self.hint
        if self.detail:
            payload["detail"] = self.detail
        payload.update(self.extra)
        return payload


# ---------------------------------------------------------------------------
# plugin dir / manifest defaults (the plugin ships templates, never live config)
# ---------------------------------------------------------------------------


def _plugin_dir() -> Path:
    """Directory holding ``plugin.yaml`` — beside the package, or one level up."""
    here = Path(__file__).resolve().parent
    for candidate in (here, here.parent):
        for name in ("plugin.yaml", "plugin.yml"):
            if (candidate / name).is_file():
                return candidate
    return here.parent


def manifest() -> Dict[str, Any]:
    """Parsed ``plugin.yaml`` (``{}`` when unreadable) — the shipped defaults authority."""
    for name in ("plugin.yaml", "plugin.yml"):
        path = _plugin_dir() / name
        if not path.is_file():
            continue
        try:
            import yaml  # lazy: the module body must stay stdlib-only

            data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}
        return dict(data) if isinstance(data, Mapping) else {}
    return {}


def _declared_defaults() -> Dict[str, Any]:
    """``config_schema`` defaults from the manifest, with the built-in defaults beneath."""
    defaults: Dict[str, Any] = {
        "base_url": DEFAULT_BASE_URL,
        "api_key_env": DEFAULT_API_KEY_ENV,
        "profile": DEFAULT_PROFILE,
        "enabled": True,
    }
    schema = manifest().get("config_schema")
    if isinstance(schema, Mapping):
        for key, spec in schema.items():
            if key in defaults and isinstance(spec, Mapping) and "default" in spec:
                defaults[key] = spec["default"]
    return defaults


# ---------------------------------------------------------------------------
# settings: Hermes plugin settings store, else manifest defaults
# ---------------------------------------------------------------------------


class _HermesSettings:
    """Adapter over ``hermes_cli.plugins_settings`` (``plugins.entries.<id>.settings``)."""

    source = "hermes-plugins-settings"

    def __init__(self, module: Any) -> None:
        self._module = module

    def read(self) -> Dict[str, Any]:
        values: Dict[str, Any] = {}
        for field in self._module.plugin_settings_fields(PROVIDER, _plugin_dir()):
            # A secret field carries only ``env``/``has_value`` — never a value.
            if field.get("type") == "secret" or "value" not in field:
                continue
            values[str(field["key"])] = field["value"]
        return values

    def write(self, key: str, value: Any) -> None:
        self._module.save_plugin_settings(PROVIDER, _plugin_dir(), {key: value})


#: Settings document written INSIDE an explicitly-requested config root. It sits beside
#: the profile YAMLs (user data; never the plugin tree), so the documented second-machine
#: / tests path — ``--config-root DIR`` or ``MEMORY_FABRIC_CONFIG_ROOT=DIR`` — works with
#: no Hermes core process and no invented second live config.
FILE_SETTINGS_NAME = "settings.json"
#: Single-writer sidecar lock beside the settings document (MFP-028). Created
#: once, never deleted — see :meth:`_FileSettings._write_lock`.
SETTINGS_LOCK_NAME = ".memory-fabric-settings.lock"
#: Key-name fragments marking a value as secret-bearing. ``api_key_env`` is deliberately
#: exempt: its value is the NAME of a variable, never the key itself.
_SECRET_KEY_TOKENS = ("secret", "password", "api_key")
_SECRET_MASK = "«redacted»"


def mask_setting(key: str, value: Any) -> Any:
    """Pass *value* through unless *key* names a secret-bearing setting (then mask it)."""
    if key == "api_key_env":
        return value
    lowered = key.lower()
    if any(token in lowered for token in _SECRET_KEY_TOKENS) and value not in (
        None,
        "",
        False,
    ):
        return _SECRET_MASK
    return value


class _FileSettings:
    """File-backed settings for one explicit config root (second machine / tests).

    Hermes' own ``plugins.entries.<id>.settings`` writer stays the authority *inside* a
    core process. This store serves the documented ``--config-root`` /
    ``MEMORY_FABRIC_CONFIG_ROOT`` path where no core process exists: exactly one JSON
    document inside the resolved config root (user data beside the profiles), written
    atomically, read back byte-for-byte, and filtered to the whitelisted setting keys so
    no other (possibly secret) entry can ever reach an output payload. Filtering applies
    to *reads* only: writes merge into the raw document and preserve every
    non-whitelisted key the user added to it (a secret placed there stays on disk —
    it is masked on output, never deleted). Read-merge-write cycles are serialized
    across processes with a sidecar flock so concurrent writers merge into each
    other's landed result instead of clobbering it (MFP-028).
    """

    def __init__(self, config_root: str) -> None:
        config_mod = _sibling("config")  # lazy: provider package
        self.root = config_mod.resolve_config_root(config_root)
        self.path = os.path.join(self.root, FILE_SETTINGS_NAME)
        # Provenance follows the document actually read or written, not the mere
        # existence of a config-root store. No extra existence check is needed.
        self.source = "manifest-defaults"

    def read(self) -> Dict[str, Any]:
        data = self._read_raw()
        return {key: data[key] for key in SETTING_KEYS if key in data}

    def _read_raw(self) -> Dict[str, Any]:
        """The whole on-disk document (whitelisted + hand-added entries alike)."""
        self.source = "manifest-defaults"
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            return {}
        except OSError as exc:
            raise ValueError(f"cannot read {self.path}: {exc}") from None
        except json.JSONDecodeError as exc:
            raise ValueError(f"{self.path} is not valid JSON: {exc}") from None
        if not isinstance(data, Mapping):
            raise ValueError(f"{self.path} must hold a JSON object")
        self.source = "file-config-root"
        return dict(data)

    def write(self, key: str, value: Any) -> None:
        # Merge into the RAW document: read() is whitelist-filtered for output, so
        # re-serializing it here would silently delete hand-added non-whitelisted
        # entries (e.g. an api_key a user placed in settings.json) — MFP-025. The
        # write lock makes the whole read-merge-write one critical section: two
        # concurrent ``config set`` processes must merge into each other's landed
        # result, not into two stale copies of the same snapshot (whose second
        # replace silently dropped the first writer's key) — MFP-028.
        with self._write_lock():
            current = self._read_raw()
            current[key] = value
            self._atomic_write(json.dumps(current, indent=2, sort_keys=True) + "\n")
            self.source = "file-config-root"

    @contextlib.contextmanager
    def _write_lock(self):
        """Serialize read-merge-write against every other writer of this root.

        The lock is an exclusive ``flock`` on a stable sidecar path BESIDE the
        settings document, so it scopes to exactly one config root and works
        across processes (each acquires it on its own descriptor; ``flock`` is
        per open-file-description, so two writers block each other whether they
        are two processes or two threads). The lock file is created once and
        never deleted: the OS releases the lock when the last descriptor closes
        (including on crash), so a leftover file is harmless — deleting it would
        race a concurrent acquirer. On platforms without ``fcntl`` the write
        degrades to the previous unlocked behavior rather than failing.
        """
        try:
            os.makedirs(self.root, exist_ok=True)
        except OSError as exc:
            raise PermissionError(
                f"cannot create config root {self.root}: {exc}"
            ) from None
        try:
            descriptor = os.open(
                os.path.join(self.root, SETTINGS_LOCK_NAME),
                os.O_CREAT | os.O_RDWR,
                0o600,
            )
        except OSError as exc:
            raise PermissionError(
                f"cannot open lock file {os.path.join(self.root, SETTINGS_LOCK_NAME)}: {exc}"
            ) from None
        try:
            try:
                if fcntl is not None:
                    fcntl.flock(descriptor, fcntl.LOCK_EX)
            except OSError as exc:
                raise PermissionError(
                    f"cannot acquire lock on {os.path.join(self.root, SETTINGS_LOCK_NAME)}: {exc}"
                ) from None
            try:
                yield
            finally:
                if fcntl is not None:
                    fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)

    def _atomic_write(self, text: str) -> None:
        """Same-directory temp file + ``os.replace`` — never a half-written settings file."""
        import tempfile

        try:
            os.makedirs(self.root, exist_ok=True)
        except OSError as exc:
            raise PermissionError(
                f"cannot create config root {self.root}: {exc}"
            ) from None
        descriptor, temp_path = tempfile.mkstemp(
            dir=self.root, prefix=".memory-fabric-settings-", suffix=".json"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(text)
            os.replace(temp_path, self.path)
        except BaseException:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            raise


def settings_store(config_root: Optional[str] = None) -> Optional[Any]:
    """The settings store for this invocation, or ``None`` when none is reachable.

    Resolution order:

    1. An explicitly requested config root (``--config-root``, else
       ``MEMORY_FABRIC_CONFIG_ROOT``) -> a :class:`_FileSettings` at that root. This is
       the documented second-machine / tests path and needs no Hermes process.
    2. A running Hermes core (``hermes_cli.plugins_settings``) -> its
       ``plugins.entries.<id>.settings`` writer, authoritative inside a core session.
    3. Otherwise ``None``: the caller refuses and names both the requirement and a
       working alternative command — it never invents a second live config file.
    """
    requested = config_root or os.environ.get("MEMORY_FABRIC_CONFIG_ROOT")
    if requested:
        try:
            return _FileSettings(str(requested))
        except Exception:
            return None
    try:
        settings_module = getattr(
            importlib.import_module("hermes_cli"), "plugins_settings"
        )
    except Exception:
        return None
    try:
        return _HermesSettings(settings_module)
    except Exception:
        return None


def effective_settings(store: Any = _UNSET) -> Dict[str, Any]:
    """Manifest defaults overlaid with stored settings (secret values never included).

    ``store`` defaults to an unset sentinel so a caller can pass ``None`` to mean
    "manifest defaults only" (no Hermes config read at all) — relevant for tests and
    for any surface that must stay off the live config.
    """
    settings = _declared_defaults()
    settings["settings_source"] = "manifest-defaults"
    if store is _UNSET:
        store = settings_store()
    if store is not None:
        try:
            stored = store.read()
        except Exception:
            stored = {}
        for key in SETTING_KEYS:
            if key in stored and stored[key] is not None:
                settings[key] = stored[key]
        settings["settings_source"] = store.source
    return settings


def _requested_config_root(args: argparse.Namespace) -> Optional[str]:
    """The config root the operator EXPLICITLY asked for (``None`` when neither given).

    Only an explicit root selects the file-backed store: falling back to the default
    ``~/.hermes/memory-fabric`` would create a second settings document a live Hermes
    session never reads, which is exactly the silent divergence this CLI refuses.
    """
    explicit = getattr(args, "config_root", None)
    if explicit:
        return str(explicit)
    env_root = os.environ.get("MEMORY_FABRIC_CONFIG_ROOT")
    return str(env_root) if env_root else None


def _store_for(args: argparse.Namespace) -> Optional[Any]:
    """Resolve the settings store for one parsed invocation (file root, else Hermes)."""
    return settings_store(_requested_config_root(args))


def parked_notice() -> str:
    """Hermes' ``plugins.disabled`` park notice for this provider (``""`` when active)."""
    try:
        notice_module = importlib.import_module("plugins.memory")
        return str(getattr(notice_module, "parked_provider_notice")(PROVIDER) or "")
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# provider construction / resolution (lazy by contract)
# ---------------------------------------------------------------------------

_STANDALONE_PACKAGE = "_memory_fabric_standalone"


def _sibling(name: str) -> Any:
    """Import a sibling module of this file, whatever shape the install has.

    Two shapes must both work, and the difference is not cosmetic:

    * **repo checkout / pip install** — this file is ``memory_fabric.cli``, so
      ``__package__`` is ``memory_fabric`` and the siblings import normally.
    * **plugin directory** — Hermes execs ``<plugins>/memory-fabric/cli.py`` via
      ``spec_from_file_location`` under a *synthetic* package name
      (``_hermes_user_memory.<name>__source_<hash>.cli``) whose parent package has
      ``__path__`` set but was never executed. There is no top-level
      ``memory_fabric`` module there, so a hardcoded ``from memory_fabric import
      config`` raises ModuleNotFoundError and every command dies with
      INTERNAL_ERROR (measured, not theorised: the install probe hit exactly that).
      Importing the sibling through the package this file was loaded into works in
      both shapes because the installer keeps the whole package flat — one
      directory holding ``__init__.py``, ``cli.py``, ``config.py``, ... — so every
      intra-package import is relative.

    A bare-script launch (``python memory_fabric/cli.py``) has no package at all;
    the siblings still sit next to this file, so root a throwaway package here.
    """
    package = __package__ or ""
    if package:
        return importlib.import_module(f"{package}.{name}")
    module = sys.modules.get(_STANDALONE_PACKAGE)
    if module is None:
        module = types.ModuleType(_STANDALONE_PACKAGE)
        module.__path__ = [str(Path(__file__).resolve().parent)]  # type: ignore[attr-defined]
        sys.modules[_STANDALONE_PACKAGE] = module
    return importlib.import_module(f"{_STANDALONE_PACKAGE}.{name}")


def make_provider(
    profile: str, config_root: Optional[str], enabled: bool = True
) -> Any:
    """Construct the provider for one profile. No ``initialize()``: that mounts T0."""
    controller = _sibling("controller")  # lazy: agent runtime

    return controller.MemoryFabricProvider(
        profile=profile, config_root=config_root, enabled=enabled
    )


def _resolve_profile(args: argparse.Namespace, settings: Mapping[str, Any]) -> str:
    profile = (
        getattr(args, "profile", None) or settings.get("profile") or DEFAULT_PROFILE
    )
    return str(profile)


def _resolve_root(args: argparse.Namespace) -> Optional[str]:
    explicit = getattr(args, "config_root", None)
    return str(explicit) if explicit else None


def _config_paths(profile: str, config_root: Optional[str]) -> Dict[str, Any]:
    """Live paths for one profile — pure path math, no file read, no network."""
    config_mod = _sibling("config")  # lazy: provider package

    root = config_mod.resolve_config_root(config_root)
    return {
        "config_root": root,
        "config_path": config_mod.profile_path(profile, config_root),
        "template_path": config_mod.shipped_template_path(profile),
    }


# ---------------------------------------------------------------------------
# output
# ---------------------------------------------------------------------------


def _emit(out: Any, payload: Mapping[str, Any], code: int = 0) -> int:
    out.write(json.dumps(payload, indent=2, default=str) + "\n")
    return code


def _dispatch(args: argparse.Namespace, out: Any) -> int:
    command = getattr(args, "command", None)
    try:
        # The tag-arrival branch must sit INSIDE this try: a malformed --memory-tags
        # entry raises CliRefusal from _cmd_tag_arrival, and short-circuiting before
        # the handler below let that refusal escape as a raw traceback (exit 1).
        if command == "tag-arrival" or getattr(args, "memory_tags", None):
            return _cmd_tag_arrival(args, out)
        if command == "status":
            return _cmd_status(args, out)
        if command == "config":
            return _cmd_config(args, out)
        if command == "receipt":
            return _cmd_receipt(args, out)
        raise CliRefusal(
            "USAGE",
            f"unknown or missing subcommand {command!r}",
            hint=f"hermes {PROVIDER} [--fabric-profile P] [--config-root DIR] status|config|receipt",
        )
    except CliRefusal as refusal:
        return _emit(out, refusal.payload(), refusal.exit_code)
    except Exception as exc:  # no exception leak: one typed object, never a traceback
        return _emit(
            out,
            {
                "status": "error",
                "ok": False,
                "provider": PROVIDER,
                "code": "INTERNAL_ERROR",
                "reason": f"{type(exc).__name__}: {exc}",
            },
            1,
        )


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------


def _cmd_status(args: argparse.Namespace, out: Any) -> int:
    settings = effective_settings(_store_for(args))
    profile = _resolve_profile(args, settings)
    root = _resolve_root(args)
    notice = parked_notice()
    enabled = bool(settings.get("enabled", True)) and not notice

    if not enabled:
        # Deterministic parked shape: nothing is constructed and no provider I/O happens.
        payload: Dict[str, Any] = {
            "status": "parked",
            "ok": True,
            "provider": PROVIDER,
            "reason": "plugin disabled",
        }
        if notice:
            payload["notice"] = notice
        return _emit(out, payload)

    paths = _config_paths(profile, root)
    provider = make_provider(profile, root, enabled=True)
    available = bool(provider.is_available())  # network-free by contract
    state = provider.get_status_config()
    api_key_env = str(settings.get("api_key_env") or DEFAULT_API_KEY_ENV)
    payload = {
        "status": "ok",
        "ok": True,
        "provider": PROVIDER,
        "name": PROVIDER,
        "profile": profile,
        "config_root": paths["config_root"],
        "config_path": paths["config_path"],
        "enabled": True,
        "available": available,
        "unavailable_reason": "" if available else provider.unavailable_reason(),
        # initialize() performs the T0 mounts through the wire, so status never calls it.
        "initialized": False,
        "note": "status is read-only: initialize() mounts T0 through the wire and is left to the session",
        "settings": {
            "base_url": mask_setting(
                "base_url", str(settings.get("base_url") or DEFAULT_BASE_URL)
            ),
            "api_key_env": mask_setting("api_key_env", api_key_env),
            "api_key_set": bool(os.environ.get(api_key_env)),
            "settings_source": settings.get("settings_source", "manifest-defaults"),
        },
        "stats": provider.stats(),
        "state": state,
    }
    return _emit(out, payload)


# ---------------------------------------------------------------------------
# config show / set
# ---------------------------------------------------------------------------


def _cmd_config(args: argparse.Namespace, out: Any) -> int:
    action = getattr(args, "action", None)
    if action == "show":
        return _cmd_config_show(args, out)
    if action == "set":
        return _cmd_config_set(args, out)
    raise CliRefusal(
        "USAGE",
        f"unknown or missing config action {action!r}",
        hint=f"hermes {PROVIDER} config show|set <key> <value>",
    )


def _cmd_config_show(args: argparse.Namespace, out: Any) -> int:
    settings = effective_settings(_store_for(args))
    profile = _resolve_profile(args, settings)
    root = _resolve_root(args)
    paths = _config_paths(profile, root)
    api_key_env = str(settings.get("api_key_env") or DEFAULT_API_KEY_ENV)

    provider = make_provider(profile, root, enabled=True)
    state = provider.get_status_config()
    payload: Dict[str, Any] = {
        "status": "ok",
        "ok": True,
        "provider": PROVIDER,
        "profile": profile,
        "config_root": paths["config_root"],
        "config_path": state["config_path"],
        "template_path": paths["template_path"],
        "backup_paths": list(state["backup_paths"]),
        "enabled": bool(settings.get("enabled", True)),
        "settings": {
            "base_url": mask_setting(
                "base_url", str(settings.get("base_url") or DEFAULT_BASE_URL)
            ),
            "api_key_env": mask_setting("api_key_env", api_key_env),
            # Presence only: the value is never read into the output.
            "api_key_set": bool(os.environ.get(api_key_env)),
            "settings_source": settings.get("settings_source", "manifest-defaults"),
        },
        "layers": [],
        "config_error": "",
    }

    config_mod = _sibling("config")  # lazy: provider package

    try:
        loaded = config_mod.load_profile(profile, root)
    except config_mod.ConfigError as exc:
        payload["config_error"] = str(exc)
        payload["setup_hint"] = (
            f"cp {paths['template_path']} {payload['config_path']}"
            "  # shipped template -> live profile; select the fabric config"
            " profile with --fabric-profile NAME (under `hermes`, --profile NAME"
            " selects the Hermes live profile in ~/.hermes/profiles instead)"
        )
        return _emit(out, payload)
    payload["layers"] = [
        {
            "id": layer.id,
            "source": layer.source,
            "uri": layer.uri,
            "ceiling": layer.ceiling,
            "floor": layer.floor,
            "pin": layer.pin,
            "rules": list(layer.rules),
        }
        for layer in loaded.layers
    ]
    return _emit(out, payload)


def _cmd_config_set(args: argparse.Namespace, out: Any) -> int:
    key = str(getattr(args, "key", "") or "").strip()
    raw = getattr(args, "value", None)
    if not key or raw is None:
        raise CliRefusal(
            "USAGE",
            "config set needs a key and a value",
            hint=f"hermes {PROVIDER} config set <key> <value>",
        )

    layer_match = LAYER_KEY_RE.match(key)
    if layer_match:
        return _set_layer_field(args, out, key, layer_match, raw)
    if key not in SETTING_KEYS:
        raise CliRefusal(
            "CONFIG_KEY_UNKNOWN",
            f"{key!r} is not a settable key",
            extra={
                "known": list(SETTING_KEYS),
                "layer_keys": ["layer.<id>.ceiling", "layer.<id>.floor"],
            },
        )

    value = _coerce_setting(key, raw)
    store = _store_for(args)
    if store is None:
        raise CliRefusal(
            "CONFIG_STORE_UNAVAILABLE",
            "no settings store is reachable here: Hermes core is not importable and no "
            "config root was requested",
            hint=(
                "request a file-backed store: "
                f"`hermes {PROVIDER} --config-root DIR config set {key} <value>` "
                "(or export MEMORY_FABRIC_CONFIG_ROOT=DIR); "
                f"inside a Hermes session run `hermes plugins settings {PROVIDER}`"
            ),
            detail="no profile-file or plugin-dir write is attempted instead",
        )
    try:
        store.write(key, value)
    except ValueError as exc:  # Hermes refuses unknown keys / type mismatches / secrets
        raise CliRefusal("CONFIG_WRITE_REFUSED", str(exc)) from None
    except PermissionError as exc:  # managed install / read-only config root
        if store.source == _HermesSettings.source:
            raise CliRefusal(
                "CONFIG_WRITE_REFUSED",
                f"Hermes refused to save {key!r}: {exc}",
                detail="managed installs keep settings read-only; edit config.yaml by hand",
            ) from None
        raise CliRefusal(
            "CONFIG_WRITE_REFUSED",
            f"cannot write the settings document: {exc}",
            hint="make the config root writable, or point --config-root at a writable dir",
        ) from None
    return _emit(
        out,
        {
            "status": "ok",
            "ok": True,
            "provider": PROVIDER,
            "changed": {key: value},
            "settings_source": store.source,
        },
    )


def _coerce_setting(key: str, raw: str) -> Any:
    """Validate/coerce one whitelisted setting. Secrets are refused, not stored."""
    text = str(raw).strip()
    if key == "enabled":
        if text.lower() not in _BOOL_WORDS:
            raise CliRefusal(
                "CONFIG_VALUE_INVALID",
                "enabled must be a boolean (true/false, 1/0, on/off)",
            )
        return _BOOL_WORDS[text.lower()]
    if key == "api_key_env":
        if text.lower().startswith(("sk-", "sk_")) or not _ENV_NAME_RE.match(text):
            raise CliRefusal(
                "CONFIG_VALUE_INVALID",
                "api_key_env must be the NAME of an environment variable, never the key",
                # The attempted value is deliberately NOT echoed: it may well be the key.
                hint=f"put the key itself in ~/.hermes/.env, e.g. {DEFAULT_API_KEY_ENV}=<key>",
                detail="this CLI never writes a secret value anywhere",
            )
        return text
    if key == "profile":
        if (
            not text
            or text != text.strip()
            or "/" in text
            or os.sep in text
            or text.startswith(".")
        ):
            raise CliRefusal(
                "CONFIG_VALUE_INVALID",
                f"{text!r} is not a valid profile name",
                detail="profile names are bare stems: no path separators, no leading dot",
            )
        return text
    if key == "base_url":
        # MFP-040: parse, never prefix-match. ``http://`` (and ``http://:3000``,
        # ``http:///path``) pass a startswith check but have no hostname, and
        # ``rstrip('/')`` silently turns them into ``http:`` — a value that
        # later fails every wire call as an opaque connection error.
        try:
            parsed = urllib.parse.urlsplit(text)
        except ValueError:
            parsed = None
        if (
            parsed is None
            or parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or " " in text
            or parsed.fragment
        ):
            raise CliRefusal(
                "CONFIG_VALUE_INVALID",
                "base_url must be an http(s) URL with a non-empty hostname",
                hint="e.g. http://127.0.0.1:3000",
                detail="scheme-only or hostless values are refused, never normalized",
            )
        return text.rstrip("/")
    raise CliRefusal(
        "CONFIG_KEY_UNKNOWN", f"{key!r} is not a settable key"
    )  # pragma: no cover


def _set_layer_field(
    args: argparse.Namespace,
    out: Any,
    key: str,
    match: "re.Match[str]",
    raw: str,
) -> int:
    """Rewrite one layer budget in the LIVE profile config (validated before it lands)."""
    field = match.group("field")
    layer_id = match.group("layer")
    try:
        value = int(str(raw).strip())
    except ValueError:
        raise CliRefusal(
            "CONFIG_VALUE_INVALID", f"{key} must be an integer (got {raw!r})"
        ) from None
    minimum = 1 if field == "ceiling" else 0
    if value < minimum:
        raise CliRefusal(
            "CONFIG_VALUE_INVALID", f"{key} must be >= {minimum} (got {value})"
        )

    settings = effective_settings(_store_for(args))
    profile = _resolve_profile(args, settings)
    root = _resolve_root(args)
    paths = _config_paths(profile, root)
    path = paths["config_path"]
    if not os.path.isfile(path):
        raise CliRefusal(
            "CONFIG_NOT_FOUND",
            f"live profile config not found: {path}",
            hint=(
                f"cp {paths['template_path']} {path}"
                "  # or select another fabric config profile: --fabric-profile NAME"
                " (under `hermes`, --profile NAME is the Hermes live profile at"
                " ~/.hermes/profiles, never this file)"
            ),
            detail="the plugin never edits its own shipped template",
        )

    try:
        with open(path, "r", encoding="utf-8") as handle:
            original = handle.read()
    except OSError as exc:
        raise CliRefusal("CONFIG_UNREADABLE", f"cannot read {path}: {exc}") from None

    updated = _rewrite_layer_scalar(original, layer_id, field, value)
    _validate_candidate(updated, profile, path)
    _atomic_write(path, updated)
    return _emit(
        out,
        {
            "status": "ok",
            "ok": True,
            "provider": PROVIDER,
            "profile": profile,
            "config_path": path,
            "changed": {key: value},
            "note": "validated through the profile loader before the write",
        },
    )


def _rewrite_layer_scalar(text: str, layer_id: str, field: str, value: int) -> str:
    """Text-safe rewrite of ``layers[i].<field>`` (comments and layout preserved)."""
    newline_at_end = text.endswith("\n")
    lines = text.splitlines()
    start: Optional[int] = None
    item_indent = 0
    known: List[str] = []
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("- "):
            continue
        head = stripped[2:].strip()
        name_match = re.match(r"^id\s*:\s*['\"]?(?P<name>[^'\"#\s]+)", head)
        if not name_match:
            continue
        name = name_match.group("name")
        known.append(name)
        if name == layer_id:
            start = index
            item_indent = len(line) - len(line.lstrip())
            if head.startswith("{"):
                raise CliRefusal(
                    "REWRITE_UNSUPPORTED",
                    f"layer {layer_id!r} is written in flow style ({{...}})",
                    detail="rewrite it as a block mapping first; this CLI edits block style only",
                )
            break
    if start is None:
        raise CliRefusal(
            "LAYER_NOT_FOUND",
            f"layer {layer_id!r} is not in the live profile",
            extra={"known_layers": known},
        )

    end = len(lines)
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if not line.strip():
            continue
        if len(line) - len(line.lstrip()) <= item_indent:
            end = index
            break

    key_indent = item_indent + 2
    key_line_re = re.compile(r"^(?P<indent>\s*)" + field + r"\s*:")
    target: Optional[int] = None
    last_key_line = start
    for index in range(start + 1, end):
        line = lines[index]
        if line.strip() and len(line) - len(line.lstrip()) == key_indent:
            last_key_line = index
        if key_line_re.match(line):
            if line.lstrip().startswith(field + ":"):
                target = index
                break
    if target is None:
        # Absent key: append it after the block's LAST scalar, so the mapping keeps the
        # template's key order instead of landing between ``- id:`` and ``source:``.
        lines.insert(last_key_line + 1, f"{' ' * key_indent}{field}: {value}")
    else:
        lines[target] = _replace_scalar(lines[target], field, value)

    updated = "\n".join(lines)
    if newline_at_end:
        updated += "\n"
    _structural_check(updated, layer_id, field, value)
    return updated


def _replace_scalar(line: str, field: str, value: int) -> str:
    """Replace one ``field: <scalar>`` value, keeping indentation and the comment COLUMN.

    Budget tables in a profile are aligned (``ceiling: 1200                # chars; floor: 0``),
    so the replacement keeps ``#`` where it was whenever the new token still fits: a
    byte-diff review then shows one changed number, not a reflowed table.
    """
    code, separator, comment = line.partition("#")
    prefix, _, _old = code.partition(":")
    rebuilt = f"{prefix}: {value}"
    if separator:
        hash_column = len(
            code
        )  # ``code`` is everything left of '#' (trailing spaces included)
        rebuilt += " " * max(1, hash_column - len(rebuilt)) + f"#{comment}"
    return rebuilt


def _structural_check(updated: str, layer_id: str, field: str, value: int) -> None:
    """The rewritten text must still parse AND carry the new value; else refuse."""
    try:
        import yaml  # lazy

        doc = yaml.safe_load(updated)
    except Exception as exc:
        raise CliRefusal(
            "REWRITE_FAILED", f"rewritten config does not parse: {exc}"
        ) from None
    layers = doc.get("layers") if isinstance(doc, Mapping) else None
    for layer in layers or ():
        if isinstance(layer, Mapping) and layer.get("id") == layer_id:
            if layer.get(field) != value:
                raise CliRefusal(
                    "REWRITE_FAILED",
                    f"rewrite did not take effect for layer {layer_id!r} {field}",
                )
            return
    raise CliRefusal("REWRITE_FAILED", f"rewritten config lost layer {layer_id!r}")


def _validate_candidate(text: str, profile: str, path: str) -> None:
    """Validate the candidate through the profile loader in a throwaway dir (fail-closed)."""
    import tempfile

    config_mod = _sibling("config")  # lazy
    candidate = ""

    try:
        with tempfile.TemporaryDirectory(prefix="memory-fabric-validate-") as tmp:
            candidate = os.path.join(tmp, f"{profile}.yaml")
            with open(candidate, "w", encoding="utf-8") as handle:
                handle.write(text)
            config_mod.load_profile(profile, tmp)
    except config_mod.ConfigError as exc:
        # Re-anchor the loader's message on the LIVE path: the temp file it names is
        # an implementation detail an operator would chase for nothing.
        raise CliRefusal(
            "CONFIG_INVALID",
            f"refusing to write {path}: {str(exc).replace(candidate, path)}",
            detail="the live profile is unchanged",
        ) from None


def _atomic_write(path: str, text: str) -> None:
    """Same-directory temp file + ``os.replace`` — never a half-written profile."""
    import tempfile

    directory = os.path.dirname(path) or "."
    descriptor, temp_path = tempfile.mkstemp(
        dir=directory, prefix=".memory-fabric-", suffix=".yaml"
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temp_path, path)
    except BaseException:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------------------
# receipt (day-one audit view — typed unavailable, never fabricated)
# ---------------------------------------------------------------------------


def _cmd_receipt(args: argparse.Namespace, out: Any) -> int:
    settings = effective_settings(_store_for(args))
    profile = _resolve_profile(args, settings)
    paths = _config_paths(profile, _resolve_root(args))
    return _emit(
        out,
        {
            "status": "unavailable",
            "ok": False,
            "provider": PROVIDER,
            "profile": profile,
            "config_path": paths["config_path"],
            "source": "none",
            "code": "NO_RECEIPT_SOURCE",
            "reason": "no durable receipt source configured",
            "detail": (
                "fabric receipts are a DuckBrain family appended over the wire "
                "(POST /api/fabric/v1/receipts); this plugin keeps no local ledger and "
                "prints nothing it did not read (two-system law)"
            ),
            "hint": f"hermes {PROVIDER} status  # is the wire configured for this profile?",
        },
        1,
    )


def _cmd_tag_arrival(args: argparse.Namespace, out: Any) -> int:
    raw = getattr(args, "memory_tags", None)
    if not raw:
        raise CliRefusal("USAGE", "memory-tags requires KEY=VALUE[,..]")
    tags: Dict[str, str] = {}
    for chunk in str(raw).split(","):
        chunk = chunk.strip()
        if not chunk:
            # MFP-035 AC2: an empty KEY=VALUE chunk (``a=b,,c=d``, a trailing
            # comma) is malformed. Silently skipping it would coerce a typo
            # into a different declaration — refuse the whole argument.
            raise CliRefusal(
                "USAGE",
                f"empty tag entry in {raw!r} (expected KEY=VALUE[,..])",
            )
        if "=" not in chunk:
            raise CliRefusal("USAGE", f"bad tag entry {chunk!r} (expected KEY=VALUE)")
        key, _, value = chunk.partition("=")
        key, value = key.strip(), value.strip()
        if not key or not value:
            raise CliRefusal("USAGE", f"bad tag entry {chunk!r}")
        tags[key] = value
    root = _resolve_root(args)
    try:
        ta = _sibling("tag_arrival")
        config_root = root if root else None
        nonce = ta.write_pending_nonce(tags, config_root)
    except Exception as exc:  # type: ignore
        raise CliRefusal("INTERNAL_ERROR", str(exc)) from None
    return _emit(out, {"status": "ok", "ok": True, "nonce": nonce, "tags": tags}, 0)


# ---------------------------------------------------------------------------


def _build_parser(parser: argparse.ArgumentParser) -> None:
    """Attach the ``memory-fabric`` tree to *parser* (shared by the seam and ``main``)."""
    # ``SUPPRESS`` on the shared copy matters: a subparser's default is applied even when
    # the group parser already set the attribute, so a plain ``default=None`` here would
    # silently drop ``hermes memory-fabric --config-root DIR status`` back to the live
    # default. With SUPPRESS the subparser never touches an already-parsed value, so the
    # options work in BOTH positions (before and after the subcommand).
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--fabric-profile",
        dest="profile",
        default=argparse.SUPPRESS,
        metavar="NAME",
        help=_FABRIC_PROFILE_HELP,
    )
    common.add_argument(
        "--profile",
        dest="profile",
        default=argparse.SUPPRESS,
        metavar="NAME",
        help=_PROFILE_ALIAS_HELP,
    )
    common.add_argument(
        "--config-root",
        default=argparse.SUPPRESS,
        metavar="DIR",
        help="profile config dir (default: $MEMORY_FABRIC_CONFIG_ROOT or ~/.hermes/memory-fabric)",
    )
    parser.add_argument(
        "--fabric-profile",
        dest="profile",
        default=None,
        metavar="NAME",
        help=_FABRIC_PROFILE_HELP,
    )
    parser.add_argument(
        "--profile",
        dest="profile",
        default=None,
        metavar="NAME",
        help=_PROFILE_ALIAS_HELP,
    )
    parser.add_argument(
        "--config-root",
        default=None,
        metavar="DIR",
        help="profile config dir (default: $MEMORY_FABRIC_CONFIG_ROOT or ~/.hermes/memory-fabric)",
    )

    parser.add_argument(
        "--memory-tags",
        default=None,
        metavar="KEY=VALUE[,..]",
        help="write a pending tag declaration file (single-use, 300s TTL) and print its nonce",
    )

    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser(
        "status",
        parents=[common],
        help="JSON status: availability, parked state, stats (network-free)",
    )

    config = subparsers.add_parser(
        "config", help="show effective settings, or set one whitelisted key"
    )
    config_subs = config.add_subparsers(dest="action")
    config_subs.add_parser(
        "show",
        parents=[common],
        help="live profile path, layers, and the non-secret effective settings",
    )
    setter = config_subs.add_parser(
        "set",
        parents=[common],
        help="set base_url|api_key_env|profile|enabled, or layer.<id>.ceiling|.floor",
    )
    setter.add_argument(
        "key", help="whitelisted setting key, or layer.<id>.ceiling|.floor"
    )
    setter.add_argument(
        "value", help="new value (secrets are refused: api_key_env is a NAME)"
    )

    subparsers.add_parser(
        "receipt",
        parents=[common],
        help="audit view of the receipt source (typed 'unavailable' until one exists)",
    )


def register_cli(subparser: argparse.ArgumentParser) -> None:
    """Hermes memory-provider CLI seam: ``setup_fn`` for ``hermes memory-fabric``.

    Sets ``func`` itself because the provider name is not a Python identifier, so the
    loader's ``<provider>_command`` handler lookup can never match (see module docstring).
    """
    _build_parser(subparser)
    subparser.set_defaults(func=main_from_namespace)


def main_from_namespace(args: argparse.Namespace, out: Any = None) -> int:
    """``func`` target the Hermes parser dispatches to (``args.func(args)``)."""
    return _dispatch(args, out if out is not None else sys.stdout)


def main(argv: Optional[Sequence[str]] = None, out: Any = None) -> int:
    """Standalone entry point: ``python -m memory_fabric.cli status``."""
    parser = argparse.ArgumentParser(
        prog=f"hermes {PROVIDER}",
        description="Memory Fabric install/grant/audit CLI (JSON output).",
    )
    _build_parser(parser)
    args = parser.parse_args(list(argv) if argv is not None else None)
    return main_from_namespace(args, out)


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    raise SystemExit(main())
