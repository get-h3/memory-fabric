"""File-backed slices (kind=FILE) — layer logic only (two-system law).

Protocol authority: ``memory-fabric-protocol-mvp.md`` sec 2 (``source: file``
with ``uri: "file://{workspace}/MEMORY.md"``, load-on-rule) and sec 3 item 4:

    "File slices: kind=FILE load-on-rule/unmount (MEMORY.md class), served by
    location + window, never forked into storage."

That last clause is the law this module exists to keep: a file slice is
LOADED, never copied. :func:`load_file_slice` reads the configured file once
per call and returns the addressed character window together with the location
it came from. It does not create, modify, watch, lock, index or cache anything
— no store, no DB, no index, no cache file, no "storage backend" — and it never
appends the content anywhere. DuckBrain owns all storage; this module owns
layer logic (handbook HMF4 sec 7, table 7-1).

DETERMINISTIC MVP SLICE SEMANTICS (sec 3 item 4 names slices, not shapes; the
shapes are pinned here so a receipt reproduces the pack byte for byte):

* ``"whole"``  -> the full decoded text, still capped by ``max_chars``
  (the cap trims the tail).
* ``"head"``   -> the first ``max_chars`` characters.
* any OTHER slice name -> a TAIL window of the last ``max_chars`` characters.
  This is what makes a named slice such as ``"tail"`` or ``"task-packet"`` a
  reslice of the same file with no extra machinery: the mount row's ``slice``
  column is the only thing that changes (protocol doc sec 1.1 — slices COEXIST
  per uri; a reslice is a new row plus unmount of the old). Slice names are
  matched exactly and case-sensitively; no name is invented or stripped.
* ``max_chars=None`` means "no cap": whole, head and tail all return the full
  text (``window == (0, len(text))``, ``truncated is False``).
* The cap is HARD and counted in CHARACTERS AFTER UTF-8 DECODE, never bytes, so
  a multi-byte character never straddles a cut. ``max_chars=0`` is legal and
  yields empty content (``truncated`` reports whether anything was clipped).

URI FORMS ACCEPTED (everything else is :class:`FileSliceError`):

* ``file:///abs/path`` — local absolute path.
* ``file://{workspace}/relative/path`` — resolved against the ``workspace``
  kwarg (protocol doc sec 2's placeholder form; the kwarg is required).
* ``file:relative/path`` — resolved against the ``workspace`` kwarg.
* authority ``localhost`` (case-insensitive) is treated as local (RFC 8089).

The scheme is compared case-insensitively; a query or fragment is refused (it
names something this loader does not serve), as is any other authority (a
remote host would be network I/O — this module is network-free by contract).

SAFETY / FAIL-CLOSED (the plugin's config and grading law applied to paths):
every candidate is ``Path.resolve()``-d and checked to stay inside the root —
the ``workspace`` kwarg when given (both the placeholder and absolute forms),
otherwise the filesystem root, where nothing can escape. ``..`` segments that
resolve back inside the root are allowed; anything that resolves outside it is
refused. Symlinks are allowed only while their REAL path stays inside the root.
Missing, unreadable, non-regular, or non-UTF-8 files are refused. Nothing is
guessed and no empty slice is ever returned for a failure.

DETERMINISM: bytes are read once (``read_bytes``) and decoded as UTF-8 with no
newline translation and no BOM stripping, so the window offsets are stable
across platforms. No state is kept between calls; two calls see exactly what
the file says at each call.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import unquote, urlsplit

SCHEME = "file"
SLICE_WHOLE = "whole"
SLICE_HEAD = "head"
WORKSPACE_PLACEHOLDER = "workspace"
_LOCAL_AUTHORITIES = frozenset({"", "localhost"})


class FileSliceError(Exception):
    """A file slice could not be served deterministically (fail-closed).

    Raised for a non-``file`` scheme, an unsupported/remote authority, a
    placeholder without a workspace, a path or symlink that leaves the root,
    a missing/unreadable/non-regular file, and bytes that are not UTF-8.
    The caller (controller) turns this into a skipped/unmounted layer — never
    a session error and never an empty slice presented as content.
    """


@dataclass(frozen=True)
class FileSlice:
    """One addressed window of a local file (protocol doc sec 3 item 4).

    ``location`` is the resolved ABSOLUTE filesystem path the content was read
    from (symlinks resolved), not the original URI — the mount row already
    carries the uri, and location is what a receipt needs to prove what was
    mounted. ``window`` is the ``(start, end)`` character range of the decoded
    file text that ``content`` occupies; ``truncated`` is True if and only if
    the returned window clipped the text.
    """

    location: str
    content: str
    window: Tuple[int, int]
    truncated: bool


def load_file_slice(
    uri: str,
    slice_name: str = "whole",
    *,
    max_chars: Optional[int] = None,
    workspace: Optional[str] = None,
) -> FileSlice:
    """Load one slice of a local file named by a ``file://`` URI.

    Reads the file exactly once, returns the addressed character window, and
    stores nothing (see the module docstring for the slice semantics and the
    fail-closed rules). ``max_chars=None`` means no cap; a cap counts decoded
    characters, not bytes. ``workspace`` is the root a relative or
    ``{workspace}``-placeholder URI is expanded against, and, when given, the
    root an absolute path must also stay inside.
    """
    if not isinstance(slice_name, str):
        raise FileSliceError(
            f"slice_name must be a string, got {type(slice_name).__name__}"
        )
    cap = _validate_max_chars(max_chars)
    path = _resolve_file(uri, workspace)
    text = _read_text(path)
    content, window, truncated = _slice_window(text, slice_name, cap)
    return FileSlice(
        location=str(path), content=content, window=window, truncated=truncated
    )


# ---------------------------------------------------------------------------
# URI parsing / path resolution


def _validate_max_chars(max_chars: Optional[int]) -> Optional[int]:
    if max_chars is None:
        return None
    if isinstance(max_chars, bool) or not isinstance(max_chars, int):
        raise FileSliceError(
            f"max_chars must be an int or None, got {type(max_chars).__name__}"
        )
    if max_chars < 0:
        raise FileSliceError(f"max_chars must be >= 0, got {max_chars}")
    return max_chars


def _split_file_uri(uri: str) -> Tuple[str, str]:
    """Return ``(authority, decoded_path)`` or raise :class:`FileSliceError`."""
    if not isinstance(uri, str):
        raise FileSliceError(f"uri must be a string, got {type(uri).__name__}")
    text = uri.strip()
    if not text:
        raise FileSliceError("uri is empty; a file:// URI is required")
    try:
        parts = urlsplit(text)
    except ValueError as exc:  # malformed authority (e.g. bad IPv6 literal)
        raise FileSliceError(f"uri is not parseable: {text!r} ({exc})") from exc
    if parts.scheme.lower() != SCHEME:
        raise FileSliceError(
            f"unsupported URI scheme {parts.scheme!r}: file-backed slices accept "
            f"file:// only (got {text!r})"
        )
    if parts.query or parts.fragment:
        raise FileSliceError(
            f"file:// URI must not carry a query or fragment: {text!r}"
        )
    path = unquote(parts.path)
    if "\x00" in path:
        raise FileSliceError(f"file:// URI path contains a NUL byte: {text!r}")
    return parts.netloc, path


def _workspace_root(workspace: Optional[str]) -> Optional[Path]:
    """Resolved workspace root, or ``None`` when no workspace was supplied."""
    if workspace is None:
        return None
    raw = os.fspath(workspace)
    if not raw:
        raise FileSliceError("workspace is empty; omit it or pass a directory path")
    root = Path(raw)
    if not root.is_dir():
        raise FileSliceError(f"workspace root is not a directory: {raw}")
    return root.resolve()


def _relative_target(authority: str, path: str) -> Optional[Path]:
    """Workspace-relative path named by ``authority``, else ``None``.

    Returns ``None`` for the local-absolute forms, so the caller reads the
    authority only once and the routing stays explicit.
    """
    lowered = authority.lower()
    if lowered in _LOCAL_AUTHORITIES:
        return None
    if authority.startswith("{") and authority.endswith("}"):
        name = authority[1:-1].strip().lower()
    else:
        name = ""
    if name != WORKSPACE_PLACEHOLDER:
        raise FileSliceError(
            f"unsupported file:// authority {authority!r}: only "
            "'{workspace}' (with a workspace kwarg) and localhost are served, "
            "and this loader never reaches a remote host"
        )
    return Path(path.lstrip("/"))


def _resolve_file(uri: str, workspace: Optional[str]) -> Path:
    """Resolve ``uri`` to a real, existing, regular file inside the root."""
    authority, raw_path = _split_file_uri(uri)
    if not raw_path:
        raise FileSliceError(f"file:// URI names no path: {uri!r}")
    root = _workspace_root(workspace)

    relative = _relative_target(authority, raw_path)
    if relative is not None:
        if root is None:
            raise FileSliceError(
                f"file://{WORKSPACE_PLACEHOLDER} URI needs a workspace kwarg: {uri!r}"
            )
        candidate = root / relative
    else:
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            if root is None:
                raise FileSliceError(
                    f"relative file:// path needs a workspace kwarg: {uri!r}"
                )
            candidate = root / candidate

    resolved = candidate.resolve()
    if root is not None and not resolved.is_relative_to(root):
        raise FileSliceError(
            f"path escapes the workspace root: {uri!r} resolved to {str(resolved)!r}, "
            f"outside {str(root)!r}"
        )
    if not resolved.exists():
        raise FileSliceError(f"file does not exist: {str(resolved)!r}")
    if not resolved.is_file():
        raise FileSliceError(f"not a regular file: {str(resolved)!r}")
    return resolved


# ---------------------------------------------------------------------------
# read once, slice, return


def _read_text(path: Path) -> str:
    """Read the file once and decode UTF-8 (no newline translation, no BOM work)."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise FileSliceError(
            f"file is unreadable: {str(path)!r} ({type(exc).__name__}: {exc})"
        ) from exc
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise FileSliceError(
            f"file is not valid UTF-8 text: {str(path)!r} ({exc})"
        ) from exc


def _slice_window(
    text: str, slice_name: str, cap: Optional[int]
) -> Tuple[str, Tuple[int, int], bool]:
    """``(content, (start, end), truncated)`` for the MVP slice shapes."""
    if cap is None:
        cap = len(text)
    if slice_name == SLICE_HEAD or slice_name == SLICE_WHOLE:
        # MVP: "whole" and "head" share the prefix shape (the cap trims the
        # tail). They stay separate names because sec-2 rules select them
        # separately (take: whole vs take: head) and may diverge later.
        end = min(cap, len(text))
        return text[:end], (0, end), end < len(text)
    # Any other name is the tail window named by that slice.
    start = max(0, len(text) - cap)
    return text[start:], (start, len(text)), start > 0
