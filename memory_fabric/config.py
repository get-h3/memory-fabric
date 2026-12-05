"""Profile config loading for the Memory Fabric plugin.

Config authority: ``~/.hermes/memory-fabric/<profile>.yaml`` (git-backed user
config — protocol doc sec 2). The plugin NEVER reads config from its own
package tree: the Hermes plugin manager can clobber or move plugin-tree files
on update. The package ships only defaults/templates (``defaults/coding.yaml``),
and :meth:`ProfileConfig.backup_paths` returns the live profile paths so
``hermes backup`` covers them.

FAIL-CLOSED LAW: malformed config is a hard :class:`ConfigError`. The
controller converts that into a deterministic fail-closed session (unscoped,
no mounts, deterministic-only turn) — it never guesses a repair. Validation
is deliberately minimal but closed where the protocol defines a closed set:

* top-level keys: profile, layers, rules, engines, hold, triggers (unknown
  key = fail-closed; a silently dropped typo'd budget key is exactly the
  silent-loss class this law exists to prevent),
* layer sources: duckbrain | file | connector:auger | builtin,
* trigger knobs: the sec-2 example keys; ints >= 1,
* rule values are mappings; a layer may only reference rules that exist.

Nested rule/engines content stays open (it belongs to the rule registry
domain); only the shapes above are enforced.
"""

from __future__ import annotations

import os
import re
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Optional, Tuple

try:
    import yaml  # type: ignore

    _YAML_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only on stripped installs
    yaml = None
    _YAML_AVAILABLE = False

DEFAULT_PROFILE = "coding"
# Protocol doc sec 2: config lives OUTSIDE the plugin tree, git-backed.
DEFAULT_CONFIG_ROOT = os.path.join("~", ".hermes", "memory-fabric")

LAYER_SOURCES = ("duckbrain", "file", "connector:auger", "builtin")
TOP_LEVEL_KEYS = (
    "profile",
    "layers",
    "rules",
    "engines",
    "hold",
    "triggers",
    "tag_sources",
    "projects",
)
TRIGGER_KEYS = ("t2_every_n_user_msgs", "t3_token_floor_pct", "t5_cold_turns")
TAG_SOURCE_KEYS = ("projects_path",)
# Lane -> namespace canonicalisation. A scheduler lane id names a ROW
# ("9router-foreman"); the memory lives under the project FAMILY namespace
# ("9router"). The map is explicit profile data: nothing is inferred from the
# id, the workdir, or the lane name, and an unmapped id keeps its own value.
PROJECT_NS_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")


class ConfigError(Exception):
    """Profile config is missing, unreadable, or malformed (fail-closed)."""


def resolve_config_root(config_root: Optional[str] = None) -> str:
    """Absolute config dir: explicit arg > env override > ~/.hermes/memory-fabric."""
    root = (
        config_root
        or os.environ.get("MEMORY_FABRIC_CONFIG_ROOT")
        or DEFAULT_CONFIG_ROOT
    )
    return os.path.expanduser(root)


def profile_path(profile: str, config_root: Optional[str] = None) -> str:
    return os.path.join(resolve_config_root(config_root), f"{profile}.yaml")


def shipped_template_path(profile: str = DEFAULT_PROFILE) -> str:
    """Path of the template the package SHIPS (never auto-read as config).

    Humans and the install/grant UX (MFP-010) copy this into the live profile
    dir; the plugin itself never loads it (plugin tree is not config).
    """
    return os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "defaults", f"{profile}.yaml"
    )


@dataclass(frozen=True)
class LayerConfig:
    id: str
    source: str
    uri: str
    ceiling: Optional[int]  # chars; None = uncapped
    floor: int
    rules: Tuple[str, ...]
    pin: Optional[str]


@dataclass(frozen=True)
class ProfileConfig:
    profile: str
    layers: Tuple[LayerConfig, ...]
    rules: Mapping[str, Mapping[str, Any]]
    engines: Mapping[str, Any]
    hold: Mapping[str, Any]
    triggers: Mapping[str, Any]
    tag_sources: Mapping[str, str]
    projects: Mapping[str, str]
    source_path: str

    def backup_paths(self) -> Tuple[str, ...]:
        return (self.source_path,)


# ---------------------------------------------------------------------------
# parsing helpers
# ---------------------------------------------------------------------------


def _norm_key(key: Any) -> str:
    """Config mapping keys are strings; PyYAML 1.1 resolves bare ``on``/``off``
    to booleans (the doc example uses bare ``on:``), so map exactly those back
    and fail-closed on every other non-string key."""
    if isinstance(key, bool):
        return "on" if key else "off"
    if isinstance(key, str):
        return key
    raise ConfigError(
        f"config keys must be strings, got {type(key).__name__} ({key!r})"
    )


def _norm_mapping(value: Any, what: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ConfigError(f"{what} must be a mapping, got {type(value).__name__}")
    return {_norm_key(k): v for k, v in value.items()}


def _int_field(value: Any, what: str, *, minimum: int, path: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{what} must be an integer in {path}")
    if value < minimum:
        raise ConfigError(f"{what} must be >= {minimum} in {path} (got {value})")
    return value


def _yaml_module() -> Any:
    """The optional module alias, narrowed only for the available parser path."""
    if not _YAML_AVAILABLE or yaml is None:
        raise ConfigError(
            "yaml parser unavailable; config cannot be read (fail-closed)"
        )
    return yaml


def _load_yaml(path: str) -> Any:
    parser = _yaml_module()
    if not os.path.isfile(path):
        raise ConfigError(f"profile config not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return parser.safe_load(fh)
    except OSError as exc:
        raise ConfigError(f"profile config unreadable: {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"profile config is not valid UTF-8: {path}: {exc}") from exc
    except parser.YAMLError as exc:
        raise ConfigError(f"profile config malformed YAML: {path}: {exc}") from exc


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------


def _validate_wire_base_url(value: Any, path: str) -> None:
    """MFP-040: engine wire base_url must be an http(s) URL WITH a hostname.

    Fail-closed: a scheme-only or hostless value (``http:``, ``http://:3000``,
    ``http:///path``) is refused here so availability and status never read
    healthy over a URL that cannot reach the wire.
    """
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(
            f"engines.duckbrain_wire.base_url must be a non-empty string in {path}"
        )
    try:
        parsed = urllib.parse.urlsplit(value.strip())
    except ValueError as exc:
        raise ConfigError(
            f"engines.duckbrain_wire.base_url is not a valid URL in {path}: {exc}"
        ) from exc
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ConfigError(
            "engines.duckbrain_wire.base_url must be an absolute http(s) URL with "
            f"a non-empty hostname in {path} (fail-closed: no host is guessed)"
        )


def _validate_profile(raw: Any, profile: str, path: str) -> ProfileConfig:
    doc = _norm_mapping(raw, f"profile config {path!r}")
    for key in doc:
        if key not in TOP_LEVEL_KEYS:
            raise ConfigError(
                f"unknown top-level config key {key!r} in {path} "
                f"(closed schema: {TOP_LEVEL_KEYS}; fail-closed)"
            )

    got_profile = doc.get("profile", profile)
    if not isinstance(got_profile, str) or got_profile != profile:
        raise ConfigError(
            f"config profile {got_profile!r} does not match requested profile "
            f"{profile!r} in {path}"
        )

    # rules first: layers reference them and the reference must resolve.
    rules_raw = _norm_mapping(doc.get("rules", {}), f"rules in {path}")
    rules: dict = {}
    for name, value in rules_raw.items():
        rules[name] = dict(_norm_mapping(value, f"rule {name!r} in {path}"))

    layers_raw = doc.get("layers", [])
    if not isinstance(layers_raw, list):
        raise ConfigError(f"layers must be a list in {path}")
    layers: list = []
    seen_ids: set = set()
    for i, item in enumerate(layers_raw):
        lraw = _norm_mapping(item, f"layers[{i}] in {path}")
        lid = lraw.get("id")
        if not isinstance(lid, str) or not lid.strip():
            raise ConfigError(f"layers[{i}].id must be a non-empty string in {path}")
        if lid in seen_ids:
            raise ConfigError(
                f"duplicate layer id {lid!r} in {path} "
                f"(fail-closed: ambiguous layer identity)"
            )
        seen_ids.add(lid)
        source = lraw.get("source")
        if source not in LAYER_SOURCES:
            raise ConfigError(
                f"layer {lid!r} source {source!r} not in {LAYER_SOURCES} in {path}"
            )
        uri = lraw.get("uri")
        if not isinstance(uri, str) or not uri.strip():
            raise ConfigError(f"layer {lid!r} uri must be a non-empty string in {path}")
        raw_ceiling = lraw.get("ceiling")
        ceiling = (
            None
            if raw_ceiling is None
            else _int_field(raw_ceiling, f"layer {lid!r} ceiling", minimum=1, path=path)
        )
        floor = (
            0
            if lraw.get("floor") is None
            else _int_field(lraw["floor"], f"layer {lid!r} floor", minimum=0, path=path)
        )
        if ceiling is not None and floor > ceiling:
            raise ConfigError(
                f"layer {lid!r} floor {floor} > ceiling {ceiling} in {path}"
            )
        pin = lraw.get("pin")
        if pin is not None and (not isinstance(pin, str) or not pin.strip()):
            raise ConfigError(f"layer {lid!r} pin must be a non-empty string in {path}")
        lrules = lraw.get("rules", [])
        if not isinstance(lrules, list) or any(
            not isinstance(r, str) or not r.strip() for r in lrules
        ):
            raise ConfigError(
                f"layer {lid!r} rules must be a list of rule names in {path}"
            )
        for rname in lrules:
            if rname not in rules:
                raise ConfigError(
                    f"layer {lid!r} references undefined rule {rname!r} in {path}"
                )
        layers.append(
            LayerConfig(
                id=lid,
                source=source,
                uri=uri,
                ceiling=ceiling,
                floor=floor,
                rules=tuple(lrules),
                pin=pin or None,
            )
        )

    engines = _norm_mapping(doc.get("engines", {}), f"engines in {path}")
    for key, value in engines.items():
        if not isinstance(value, (str, bool, int, float, Mapping)):
            raise ConfigError(f"engines.{key} must be a scalar or a mapping in {path}")
    # MFP-040 AC3: a stored hostless base_url must fail config validation, so
    # is_available() reports unavailable with a reason naming base_url instead
    # of a healthy status over a value that can never reach the wire.
    wire_raw = engines.get("duckbrain_wire")
    if isinstance(wire_raw, Mapping) and "base_url" in wire_raw:
        _validate_wire_base_url(wire_raw.get("base_url"), path)

    hold = _norm_mapping(doc.get("hold", {}), f"hold in {path}")
    if "soft_ms" in hold:
        _int_field(hold["soft_ms"], "hold.soft_ms", minimum=0, path=path)
    if "hard_skip" in hold and not isinstance(hold["hard_skip"], bool):
        raise ConfigError(f"hold.hard_skip must be a boolean in {path}")

    trig = _norm_mapping(doc.get("triggers", {}), f"triggers in {path}")
    for key, value in trig.items():
        if key not in TRIGGER_KEYS:
            raise ConfigError(
                f"unknown trigger {key!r} in {path} (known: {TRIGGER_KEYS})"
            )
        _int_field(value, f"trigger {key!r}", minimum=1, path=path)

    # MFP-035 AC1: the cwd-registry path is profile data, not a hard-coded
    # host path. The set is CLOSED so a typo'd key fails closed instead of
    # silently disabling layer A.
    tag_sources_raw = _norm_mapping(
        doc.get("tag_sources", {}), f"tag_sources in {path}"
    )
    tag_sources: dict = {}
    for key, value in tag_sources_raw.items():
        if key not in TAG_SOURCE_KEYS:
            raise ConfigError(
                f"unknown tag_sources key {key!r} in {path} (known: {TAG_SOURCE_KEYS})"
            )
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"tag_sources.{key} must be a non-empty string in {path}")
        tag_sources[key] = value.strip()

    # Lane -> namespace canonicalisation (explicit, never inferred). A bad
    # target (path-shaped, empty, or outside the namespace grammar) refuses the
    # WHOLE profile: a half-applied alias map would mount some lanes into the
    # wrong project's memory.
    projects_raw = _norm_mapping(doc.get("projects", {}), f"projects in {path}")
    projects: dict = {}
    for lane, target in projects_raw.items():
        if not isinstance(lane, str) or not lane.strip():
            raise ConfigError(f"projects key must be a non-empty string in {path}")
        if not isinstance(target, str) or not target.strip():
            raise ConfigError(
                f"projects[{lane!r}] must be a non-empty string in {path}"
            )
        value = target.strip()
        if not PROJECT_NS_PATTERN.match(value):
            raise ConfigError(
                f"projects[{lane!r}] target {value!r} is not a namespace "
                f"(expected {PROJECT_NS_PATTERN.pattern}) in {path}"
            )
        if lane in projects:
            raise ConfigError(f"duplicate projects key {lane!r} in {path}")
        projects[lane] = value

    return ProfileConfig(
        profile=profile,
        layers=tuple(layers),
        rules=MappingProxyType({k: MappingProxyType(v) for k, v in rules.items()}),
        engines=MappingProxyType(dict(engines)),
        hold=MappingProxyType(dict(hold)),
        triggers=MappingProxyType(dict(trig)),
        tag_sources=MappingProxyType(dict(tag_sources)),
        projects=MappingProxyType(dict(projects)),
        source_path=os.path.abspath(path),
    )


def load_profile(
    profile: str = DEFAULT_PROFILE, config_root: Optional[str] = None
) -> ProfileConfig:
    """Load and validate ``<config_root>/<profile>.yaml``. Raises
    :class:`ConfigError` on anything missing or malformed — the caller
    (controller) owns the fail-closed degradation, this function never
    guesses."""
    if (
        not isinstance(profile, str)
        or not profile.strip()
        or profile != profile.strip()
        or "/" in profile
        or profile.startswith(".")
    ):
        raise ConfigError(f"invalid profile name {profile!r}")
    path = profile_path(profile, config_root)
    return _validate_profile(_load_yaml(path), profile, path)
