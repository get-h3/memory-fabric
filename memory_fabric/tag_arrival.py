"""Tag-arrival layer helpers (MFP-035). See module docstring."""

from __future__ import annotations

import json
import os
import time
import uuid
from typing import Dict, Optional, Tuple

PENDING_SUBDIR = "pending-tags"
DECLARATION_FILENAME = ".memory-fabric.tags"
PENDING_TTL_SECONDS = 300
DEFAULT_PROJECTS_PATH = os.path.join(
    os.path.expanduser("~"), ".hermes", "scheduler", "projects.jsonl"
)


def resolve_config_root(config_root: Optional[str] = None) -> str:
    root = config_root or os.environ.get("MEMORY_FABRIC_CONFIG_ROOT")
    if not root:
        root = os.path.join("~", ".hermes", "memory-fabric")
    return os.path.expanduser(root)


def parse_tag_line(line: str) -> Optional[Tuple[str, str]]:
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if "=" not in line:
        return None
    key, _, value = line.partition("=")
    key, value = key.strip(), value.strip()
    if not key or not value:
        return None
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
                for key in ("workdir", "path", "repo_path", "cwd"):
                    v = row.get(key)
                    if isinstance(v, str) and v.strip():
                        paths.append(v.strip())
                project = row.get("project") or row.get("name") or row.get("id")
                if not isinstance(project, str) or not project.strip():
                    continue
                for p in paths:
                    try:
                        p_real = os.path.realpath(os.path.expanduser(p))
                    except OSError:
                        continue
                    if cwd_real == p_real or cwd_real.startswith(p_real + os.sep):
                        if len(p_real) > best_len:
                            best_len = len(p_real)
                            best_project = project.strip()
                            ambiguous = False
                        elif len(p_real) == best_len:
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
    for line in lines:
        parsed = parse_tag_line(line)
        if parsed is not None:
            out[parsed[0]] = parsed[1]
    return out or None


def _parse_json_file(path: str) -> Optional[Dict[str, str]]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    out: Dict[str, str] = {}
    for k, v in data.items():
        if isinstance(k, str) and isinstance(v, str) and k.strip() and v.strip():
            out[k.strip()] = v.strip()
    return out or None


def read_declaration_file(start_dir: Optional[str] = None) -> Optional[Dict[str, str]]:
    if start_dir is None:
        try:
            start_dir = os.getcwd()
        except OSError:
            return None
    try:
        cur = os.path.realpath(start_dir)
    except OSError:
        cur = start_dir
    while True:
        candidate = os.path.join(cur, DECLARATION_FILENAME)
        if os.path.isfile(candidate):
            parsed = _parse_text_file(candidate)
            if parsed is not None:
                return parsed
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    global_path = os.path.join(
        os.path.expanduser("~"), ".hermes", "memory-fabric", "session-tags.json"
    )
    if os.path.isfile(global_path):
        return _parse_json_file(global_path)
    return None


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
            pass
        out = {}
        for k, v in (tags or {}).items():
            if isinstance(k, str) and isinstance(v, str) and k.strip() and v.strip():
                out[k.strip()] = v.strip()
        return out or None
    return None


def write_pending_nonce(tags: Dict[str, str], config_root: Optional[str] = None) -> str:
    root = resolve_config_root(config_root)
    pending_dir = os.path.join(root, PENDING_SUBDIR)
    os.makedirs(pending_dir, mode=0o700, exist_ok=True)
    nonce = uuid.uuid4().hex
    path = os.path.join(pending_dir, f"{nonce}.json")
    payload = {"_created": time.time(), "tags": dict(tags or {})}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return nonce


def resolve_init_tags(
    kwargs: dict, config_root: Optional[str] = None
) -> Tuple[Optional[Dict[str, str]], str]:
    # 1. session_tags metadata
    st = kwargs.get("session_tags")
    if isinstance(st, dict) and st:
        out = {
            k: v
            for k, v in st.items()
            if isinstance(k, str) and isinstance(v, str) and k.strip() and v.strip()
        }
        if out:
            return out, "session_tags"
    # 2. pending nonce
    cn = consume_pending_nonce(config_root)
    if cn:
        return cn, "pending_nonce"
    # 3. declaration file
    cwd = kwargs.get("cwd")
    if not isinstance(cwd, str) or not cwd:
        try:
            cwd = os.getcwd()
        except OSError:
            cwd = None
    decl = read_declaration_file(start_dir=cwd if isinstance(cwd, str) else None)
    if decl:
        return decl, "declaration_file"
    # 4. cwd registry
    projects_path = kwargs.get("projects_path")
    ptags = parse_cwd_tags(
        cwd=cwd if isinstance(cwd, str) else None, projects_path=projects_path
    )
    if ptags:
        return ptags, "cwd_lookup"
    return None, "none"
