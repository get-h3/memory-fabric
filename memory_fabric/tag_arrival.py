"""Tag-arrival layer helpers (MFP-035, MFH-011). See module docstring.

Arrival layers merge PER KEY, highest precedence first:

1. ``session_tags`` — host-relayed runtime self-declaration (highest);
2. pending nonce — the single-use ``--memory-tags`` declaration;
3. ``MEMORY_FABRIC_TAGS`` — the scheduler-lane environment declaration
   (MFH-011; consumed here, produced by the scheduler's spawn hook);
4. declaration file — ``.memory-fabric.tags`` (nearest) then the global
   ``session-tags.json``;
5. cwd registry lookup (lowest; contributes ``project`` only).

A lower layer only FILLS a key the higher layers did not supply. Host session
tags therefore outrank env tags. A present-but-malformed env declaration is
refused WHOLE (:class:`EnvTagError` names the malformed field) and no lower
layer may backfill over it — the session grades unscoped with a typed reason.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any, Dict, Optional, Tuple

PENDING_SUBDIR = "pending-tags"
DECLARATION_FILENAME = ".memory-fabric.tags"
PENDING_TTL_SECONDS = 300
# Closed set: only these registry fields may name a cwd. ``repo_path``/``cwd``
# are deliberately excluded (MFP-035 contract) — a row carrying only those is
# not a cwd-matchable row, not an invitation to guess.
CWD_PATH_FIELDS = ("workdir", "path")
DEFAULT_PROJECTS_PATH = os.path.join(
    os.path.expanduser("~"), ".hermes", "scheduler", "projects.jsonl"
)


class TagParseError(ValueError):
    """One non-comment tag line is malformed; the whole file is refused."""


def resolve_config_root(config_root: Optional[str] = None) -> str:
    root = config_root or os.environ.get("MEMORY_FABRIC_CONFIG_ROOT")
    if not root:
        root = os.path.join("~", ".hermes", "memory-fabric")
    return os.path.expanduser(root)


def parse_tag_line(line: str) -> Optional[Tuple[str, str]]:
    """Parse one KEY=VALUE line; blank/comment -> None, malformed -> raise.

    MFP-035 AC3: a malformed non-comment line REFUSES the whole file. Silent
    trimming would turn a typo into a different declaration, which is exactly
    the identity guess the fail-closed law forbids.
    """
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if "=" not in line:
        raise TagParseError(f"malformed tag line {line!r} (expected KEY=VALUE)")
    key, _, value = line.partition("=")
    key, value = key.strip(), value.strip()
    if not key:
        raise TagParseError(f"malformed tag line {line!r} (empty key)")
    # AC4: an EMPTY VALUE is a SUPPLIED-BLANK declaration, not garbage: the
    # operator named this key and left it unset. It is retained (as "") so the
    # merge stops here and grading refuses the blank — a lower layer (cwd
    # registry) must never backfill a different project over it.
    return key, value


def parse_cwd_tags(
    cwd: Optional[str] = None, projects_path: Optional[str] = None
) -> Optional[Dict[str, str]]:
    if projects_path is None:
        projects_path = os.environ.get(
            "MEMORY_FABRIC_PROJECTS_PATH", DEFAULT_PROJECTS_PATH
        )
    try:
        projects_path = os.path.expanduser(projects_path)
    except (TypeError, ValueError):
        return None
    if not projects_path or not os.path.isfile(projects_path):
        return None
    if cwd is None:
        try:
            cwd = os.getcwd()
        except OSError:
            return None
    try:
        cwd_real = os.path.realpath(cwd)
    except OSError:
        return None
    best_project = None
    best_len = -1
    ambiguous = False
    try:
        with open(projects_path, "r", encoding="utf-8") as fh:
            for raw in fh:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    row = json.loads(raw)
                except (json.JSONDecodeError, ValueError):
                    continue
                if not isinstance(row, dict):
                    continue
                paths = []
                for key in CWD_PATH_FIELDS:
                    v = row.get(key)
                    if isinstance(v, str) and v.strip():
                        paths.append(v.strip())
                # Scheduler registry rows name the project with ``id``; keep
                # the older spellings as read-only fallbacks for fixture
                # compatibility, but never infer a project from a path.
                project = row.get("id") or row.get("project") or row.get("name")
                if not isinstance(project, str) or not project.strip():
                    continue
                for p in paths:
                    try:
                        p_real = os.path.realpath(os.path.expanduser(p))
                    except OSError:
                        continue
                    # Longest-prefix contract: a registry entry for the
                    # filesystem ROOT ("/") must match descendant cwds too —
                    # don't build "//" as the descendant prefix.
                    prefix = p_real if p_real.endswith(os.sep) else p_real + os.sep
                    if cwd_real == p_real or cwd_real.startswith(prefix):
                        if len(p_real) > best_len:
                            best_len = len(p_real)
                            best_project = project.strip()
                            ambiguous = False
                        elif len(p_real) == best_len:
                            # A row may carry the same path under both
                            # ``workdir`` and ``path``. That is ONE row naming
                            # one project, not an ambiguity; only two distinct
                            # projects at the same depth are refused.
                            if project.strip() != best_project:
                                ambiguous = True
    except OSError:
        return None
    if ambiguous or best_project is None:
        return None
    return {"project": best_project}


def _parse_text_file(path: str) -> Optional[Dict[str, str]]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except (OSError, UnicodeDecodeError):
        return None
    out: Dict[str, str] = {}
    try:
        for line in lines:
            parsed = parse_tag_line(line)
            if parsed is not None:
                out[parsed[0]] = parsed[1]
    except TagParseError:
        # AC3: one malformed non-comment line refuses the WHOLE file. The
        # nearest-file rule below then returns absent — it never drifts to a
        # farther/global file whose content the user did not select.
        return None
    return out or None


def _parse_json_file(path: str) -> Optional[Dict[str, str]]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    out: Dict[str, Any] = {}
    for k, v in data.items():
        if isinstance(k, str) and k.strip():
            # AC4: a SUPPLIED key is kept even when its value is blank — a
            # blank stops the merge (grading refuses it) instead of letting a
            # lower layer backfill the key silently.
            out[k.strip()] = v.strip() if isinstance(v, str) else v
    return out or None


DECLARATION_REFUSED = "declaration_refused"


# ---------------------------------------------------------------------------
# MEMORY_FABRIC_TAGS — the scheduler-lane env declaration (MFH-011)
# ---------------------------------------------------------------------------

#: The environment variable the scheduler's spawn hook emits for a lane wake
#: (producer leg: SCHED-TAG-001, cross-repo). THIS module is the consumer.
ENV_TAGS_VAR = "MEMORY_FABRIC_TAGS"

#: The closed key set of the env wire form. ``declared_projects`` carries its
#: namespaces joined by ``+`` inside the env value (the comma is the segment
#: separator here; the controller's declaration grammar accepts both).
ENV_TAG_KEYS = ("project", "mode", "grade", "declared_projects")

#: Merge-source stamp used when the env declaration is present but refused.
ENV_REFUSED = "env_refused"


class EnvTagError(ValueError):
    """``MEMORY_FABRIC_TAGS`` is present but malformed; the whole value refuses.

    The message always names the malformed field/segment — a typed reason the
    grading path can surface verbatim instead of the generic no-tags string.
    """


def parse_env_tags(raw: str) -> Dict[str, str]:
    """Strictly parse the ``MEMORY_FABRIC_TAGS`` wire form.

    Wire form: ``project=<p>,mode=<m>,grade=<g>`` — comma-joined ``key=value``
    segments over the closed :data:`ENV_TAG_KEYS` set. Fail-closed: an empty
    value, an empty segment, a segment without ``=``, an empty key, an empty
    value, an unknown key, or a duplicate key raises :class:`EnvTagError`
    naming the malformed field. Nothing is trimmed into a different
    declaration and no key is ever inferred. A syntactically valid value is
    NOT proof of scope — grading (:func:`memory_fabric.controller.grade_session_tags`
    / ``grade_lane_scope``) decides that.
    """
    text = str(raw or "").strip()
    if not text:
        raise EnvTagError("empty value (expected key=value joined by ',')")
    out: Dict[str, str] = {}
    for segment in text.split(","):
        seg = segment.strip()
        if not seg:
            raise EnvTagError(
                f"empty segment in {text!r} (a declaration is key=value joined by ',')"
            )
        if "=" not in seg:
            raise EnvTagError(f"segment {seg!r} is not key=value")
        key, _, value = seg.partition("=")
        key, value = key.strip(), value.strip()
        if not key:
            raise EnvTagError(f"segment {seg!r} has an empty key")
        if key not in ENV_TAG_KEYS:
            raise EnvTagError(
                f"unknown key {key!r} (declared keys: {', '.join(ENV_TAG_KEYS)})"
            )
        if not value:
            raise EnvTagError(f"key {key!r} has an empty value")
        if key in out:
            raise EnvTagError(f"duplicate key {key!r}")
        out[key] = value
    return out


def read_declaration_file(
    start_dir: Optional[str] = None, config_root: Optional[str] = None
) -> Optional[Dict[str, str]]:
    tags, _refused = read_declaration_file_ex(start_dir, config_root)
    return tags


def read_declaration_file_ex(
    start_dir: Optional[str] = None, config_root: Optional[str] = None
) -> Tuple[Optional[Dict[str, str]], bool]:
    """Nearest-wins declaration lookup. Returns (tags, refused).

    ``refused=True`` means a declaration file is PRESENT but unusable (a
    malformed nearest file, or an unreadable/unparseable global file). The
    operator declared something here; silently letting a lower layer (cwd
    registry) scope the session to a different project would be exactly the
    cross-project guess the fail-closed law forbids — so the caller must NOT
    backfill from lower layers when refused.
    """
    if start_dir is None:
        try:
            start_dir = os.getcwd()
        except OSError:
            return None, False
    try:
        cur = os.path.realpath(start_dir)
    except OSError:
        cur = start_dir
    while True:
        candidate = os.path.join(cur, DECLARATION_FILENAME)
        if os.path.isfile(candidate):
            # NEAREST WINS. A present-but-refused nearest file BLOCKS: no
            # fallthrough to a farther/global file, and no cwd backfill.
            parsed = _parse_text_file(candidate)
            if parsed is None:
                return None, True
            return parsed, False
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    global_path = os.path.join(resolve_config_root(config_root), "session-tags.json")
    if os.path.isfile(global_path):
        parsed = _parse_json_file(global_path)
        if parsed is None:
            return None, True
        return parsed, False
    return None, False


def consume_pending_nonce(
    config_root: Optional[str] = None,
) -> Optional[Dict[str, str]]:
    root = resolve_config_root(config_root)
    pending_dir = os.path.join(root, PENDING_SUBDIR)
    if not os.path.isdir(pending_dir):
        return None
    now = time.time()
    try:
        candidates = sorted(
            os.path.join(pending_dir, n)
            for n in os.listdir(pending_dir)
            if n.endswith(".json")
        )
    except OSError:
        return None
    for path in candidates:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
            try:
                os.remove(path)
            except OSError:
                pass
            continue
        if not isinstance(data, dict):
            try:
                os.remove(path)
            except OSError:
                pass
            continue
        created = data.get("_created")
        try:
            created_ts = float(created) if created is not None else 0.0
        except (TypeError, ValueError):
            created_ts = 0.0
        if (now - created_ts) > PENDING_TTL_SECONDS:
            try:
                os.remove(path)
            except OSError:
                pass
            continue
        tags = data.get("tags")
        if not isinstance(tags, dict):
            tags = {
                k: v for k, v in data.items() if k != "_created" and isinstance(v, str)
            }
        try:
            os.remove(path)
        except OSError:
            # AC2 single-use: a nonce we cannot delete must NOT be usable.
            # Returning it would let the same declaration be replayed on the
            # next initialize — the exact reuse the TTL/single-use rule bans.
            return None
        out = {}
        for k, v in (tags or {}).items():
            if isinstance(k, str) and k.strip():
                # AC4: keep supplied-but-blank values so they stop the merge.
                out[k.strip()] = v.strip() if isinstance(v, str) else v
        return out or None
    return None


def write_pending_nonce(tags: Dict[str, str], config_root: Optional[str] = None) -> str:
    root = resolve_config_root(config_root)
    pending_dir = os.path.join(root, PENDING_SUBDIR)
    os.makedirs(pending_dir, mode=0o700, exist_ok=True)
    # AC2: an existing dir may carry a laxer mode (umask, an older tool, or a
    # hand-created tree). The nonce dir holds declaration material, so re-assert
    # 0700 instead of trusting makedirs' mode (which only applies on create).
    try:
        os.chmod(pending_dir, 0o700)
    except OSError as exc:
        raise OSError(f"cannot secure pending-tag dir {pending_dir}: {exc}") from exc
    nonce = uuid.uuid4().hex
    path = os.path.join(pending_dir, f"{nonce}.json")
    payload = {"_created": time.time(), "tags": dict(tags or {})}
    # Create 0600 atomically: chmod-after-open leaves a window where another
    # user could open the file, and it silently keeps a lax mode on failure.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    return nonce


def _clean_tags(raw: Any) -> Dict[str, Any]:
    """Normalize host-relayed tags WITHOUT discarding malformed values.

    A container/mapping value is kept verbatim so ``grade_session_tags`` can
    refuse it (ambiguous or malformed). Dropping it here would silently
    promote a lower layer's value — exactly the guess the law forbids.
    """
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, Any] = {}
    for k, v in raw.items():
        if not isinstance(k, str) or not k.strip():
            continue
        # AC4: a key the host SUPPLIED is kept even when its value is blank or
        # None. Dropping it here would let a lower-precedence layer fill the key
        # in — a silent fallback the fail-closed law forbids. Grading then
        # refuses the blank value (unscoped) instead of guessing.
        out[k.strip()] = v.strip() if isinstance(v, str) else v
    return out


def resolve_init_tags(
    kwargs: dict,
    config_root: Optional[str] = None,
    projects_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Two-tuple compatibility wrapper over :func:`resolve_init_tags_ex`."""
    tags, source, _refusal = resolve_init_tags_ex(kwargs, config_root, projects_path)
    return tags, source


def resolve_init_tags_ex(
    kwargs: dict,
    config_root: Optional[str] = None,
    projects_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], str, str]:
    """Merge the arrival layers in binding precedence (per key, not per dict).

    ``session_tags`` > pending nonce > ``MEMORY_FABRIC_TAGS`` env >
    declaration file > cwd registry. A lower layer only FILLS a key the higher
    layers did not supply; it never overwrites one. This is what lets a host
    relay ``grade``/``chat_id``/``thread_id`` and still let the env var or
    layer A contribute the project. Host session tags outrank env tags.

    Returns ``(tags, source, refusal)``. ``refusal`` is non-empty ONLY when a
    present-but-malformed ``MEMORY_FABRIC_TAGS`` refused the merge: the env
    declaration then contributes nothing, NO lower layer (declaration file,
    cwd registry) may backfill over it, and the caller must grade the session
    unscoped with ``refusal`` as the reason when the higher layers alone do
    not already scope it. The reason names the malformed field.
    """
    merged: Dict[str, Any] = {}
    sources: list[str] = []

    def add(tags: Optional[Dict[str, Any]], source: str) -> None:
        supplied = False
        for key, value in (tags or {}).items():
            if key not in merged:
                merged[key] = value
                supplied = True
        if supplied:
            sources.append(source)

    # 1. session_tags metadata (highest)
    add(_clean_tags(kwargs.get("session_tags")), "session_tags")
    # 2. pending nonce (consumed even when higher tags already cover a key:
    #    the declaration is single-use by contract)
    add(consume_pending_nonce(config_root), "pending_nonce")
    # 3. MEMORY_FABRIC_TAGS env (MFH-011): the scheduler-lane declaration.
    #    Strict parse; a malformed value refuses WHOLE and blocks every lower
    #    layer — a refused env declaration must never be backfilled into a
    #    (possibly different) project by the declaration file or the cwd
    #    registry.
    env_raw = os.environ.get(ENV_TAGS_VAR)
    if env_raw is not None and env_raw.strip():
        try:
            add(parse_env_tags(env_raw), "env")
        except EnvTagError as exc:
            refusal = f"{ENV_TAGS_VAR} refused (fail-closed): {exc}"
            if not merged:
                return None, ENV_REFUSED, refusal
            # Higher layers stand (they outrank env), but nothing below the
            # env layer may fill what the refused declaration was meant to
            # declare. The caller grades unscoped with this reason unless the
            # higher layers already scope the session on their own.
            sources.append(ENV_REFUSED)
            return merged, "+".join(sources), refusal
    # 4. declaration file (repo-local nearest, then global)
    cwd = kwargs.get("cwd")
    if not isinstance(cwd, str) or not cwd:
        try:
            cwd = os.getcwd()
        except OSError:
            cwd = None
    decl, refused = read_declaration_file_ex(
        start_dir=cwd if isinstance(cwd, str) else None,
        config_root=config_root,
    )
    if refused and not merged:
        # A declaration file is PRESENT but unusable, and no higher layer
        # supplied tags: block the lower layers instead of letting the cwd
        # registry pick a (possibly different) project. The session stays
        # unscoped and the receipt names the refusal.
        return None, DECLARATION_REFUSED, ""
    # A worktree declaration is writable by the worktree's occupants and is
    # not an authenticated channel identity. It may name a project, but must
    # never manufacture or complete chat/thread credentials for grading.
    # This applies equally to the global JSON fallback.
    if decl is not None:
        decl = {k: v for k, v in decl.items() if k not in ("chat_id", "thread_id")}
    add(decl, "declaration_file")
    # A present-but-unusable declaration — a refused file, or one that
    # SUPPLIED a blank project — blocks the cwd registry entirely even when a
    # higher layer supplied other keys: with identity-only session_tags and a
    # matching registry entry, layer A would otherwise scope the session to a
    # project the operator's declaration did not name (the cross-project
    # guess MFP-019 forbids).
    declaration_unusable = refused or (
        decl is not None
        and "project" in decl
        and not str(decl.get("project") or "").strip()
    )
    # 5. cwd registry (lowest; only fills a missing project)
    if "project" not in merged and not declaration_unusable:
        ptags = parse_cwd_tags(
            cwd=cwd if isinstance(cwd, str) else None,
            projects_path=projects_path,
        )
        add(ptags, "cwd_lookup")
    if refused or declaration_unusable:
        # receipt the refusal even when a higher layer kept the session scoped
        # (refused file, or a declaration that supplied a blank project)
        sources.append(DECLARATION_REFUSED)
    if not merged:
        return None, "none", ""
    return merged, "+".join(sources), ""
