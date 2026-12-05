#!/usr/bin/env python3
"""Lane-scope probe (MFH-011): would this lane session grade scoped?

Usage::

    python3 scripts/probe_lane_scope.py <project>

Reads the SAME tag-grading path the plugin uses at ``initialize``
(:func:`memory_fabric.tag_arrival.parse_env_tags` +
:func:`memory_fabric.controller.grade_lane_scope`) and prints ONE JSON object
with ``scoped``, ``grade``, ``project``, ``mounts``/``mounted``,
``unscoped_reason`` and ``zero_mount_reason``.

Exit contract: exit 0 for EVERY typed result — a non-green answer is data,
not a crash. Only an unexpected exception is non-zero.

The probe performs NO network I/O and NEVER fabricates mounts: ``mounts`` is
always 0 here, and ``zero_mount_reason`` says why — naming BOTH the missing
tag source (``MEMORY_FABRIC_TAGS`` unset/malformed, no host session tags
relayed) and the missing namespace grant (unprovable from this probe while
MFH-009 is open) whenever either is why nothing is mounted.
"""

from __future__ import annotations

import json
import os
import sys

#: MFH-009: the shipped token's namespace grant is unverified, and this probe
#: never contacts the wire — so a grant is never provable from here.
GRANT_NOTE = (
    "missing grant: no fabric wire is contacted by this probe and the "
    "namespace grant is unverified while MFH-009 is open"
)


def _grading_path():
    """Import the plugin's grading path with the repo root on sys.path.

    The probe runs as a plain script from any cwd, so the repo root (the
    parent of ``scripts/``) is inserted before the package import. Imports
    live inside the function so the path bootstrap stays above them.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    from memory_fabric.controller import grade_lane_scope
    from memory_fabric.tag_arrival import (
        ENV_TAGS_VAR,
        EnvTagError,
        parse_env_tags,
    )

    return ENV_TAGS_VAR, EnvTagError, parse_env_tags, grade_lane_scope


def _emit(out: dict) -> int:
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


def main(argv: list) -> int:
    ENV_TAGS_VAR, EnvTagError, parse_env_tags, grade_lane_scope = _grading_path()
    project_arg = str(argv[1]).strip() if len(argv) > 1 else ""
    out = {
        "probe": "lane_scope",
        "project_arg": project_arg,
        "scoped": False,
        "grade": "unknown",
        "project": "",
        "mounts": 0,
        "mounted": 0,
        "unscoped_reason": None,
        "zero_mount_reason": None,
    }

    raw = os.environ.get(ENV_TAGS_VAR)
    if raw is None or not raw.strip():
        out["unscoped_reason"] = (
            f"no lane tags: {ENV_TAGS_VAR} is unset and no host session tags "
            "were relayed (missing tag source)"
        )
        out["zero_mount_reason"] = (
            f"missing tag source ({ENV_TAGS_VAR} unset, no host session tags "
            f"relayed) AND {GRANT_NOTE}"
        )
        return _emit(out)

    try:
        tags = parse_env_tags(raw)
    except EnvTagError as exc:
        out["unscoped_reason"] = f"{ENV_TAGS_VAR} refused (fail-closed): {exc}"
        out["zero_mount_reason"] = (
            f"missing tag source ({ENV_TAGS_VAR} present but malformed: {exc}) "
            f"AND {GRANT_NOTE}"
        )
        return _emit(out)

    lane = grade_lane_scope(tags)
    out["scoped"] = lane.scoped
    out["grade"] = lane.grade
    out["project"] = lane.project
    if not lane.scoped:
        out["unscoped_reason"] = lane.reason
    elif project_arg and lane.project != project_arg:
        # A probe asked for one project must never report another: refuse
        # rather than pick (fail-closed).
        out["scoped"] = False
        out["unscoped_reason"] = (
            f"project mismatch: {ENV_TAGS_VAR} declares {lane.project!r} but "
            f"the probe was asked for {project_arg!r} (fail-closed: refusing "
            "to pick one)"
        )

    if out["scoped"]:
        out["zero_mount_reason"] = (
            f"0 mounts: {GRANT_NOTE}; the probe never fabricates mounts"
        )
    else:
        out["zero_mount_reason"] = (
            f"missing tag source ({out['unscoped_reason']}) AND {GRANT_NOTE}"
        )
    return _emit(out)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as exc:  # only a crash is non-zero
        print(
            json.dumps(
                {"probe": "lane_scope", "crash": f"{type(exc).__name__}: {exc}"}
            ),
            file=sys.stderr,
        )
        sys.exit(1)
