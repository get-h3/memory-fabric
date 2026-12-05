# Tag arrival — how a session gets its `project` / `mode` / `grade`

Every `MemoryFabricProvider.initialize()` call has to answer one question: **which project is this
session, and how sure are we?** The plugin never guesses. It merges five *arrival layers*, per key,
highest precedence first, and a lower layer only **fills** a key the higher layers did not supply.

Decisions live in `memory_fabric/tag_arrival.py::resolve_init_tags_ex`; the wire client, rules and
budgets consume the merged result. This page documents behaviour, not intent — every example below
was run against this tree.

## The five layers and their precedence

| Layer | Source | Precedence | Where it is read from |
|---|---|---|---|
| **D** | Runtime self-declaration — the host relays `session_tags` at `initialize` | 1 (highest) | the calling session (`session_tags={...}`) |
| **B** | Pending nonce — `--memory-tags KEY=VALUE` | 2 | `<config-root>/pending-tags/<nonce>.json` |
| **E** | Lane environment — `MEMORY_FABRIC_TAGS=project=<p>,mode=<m>,grade=<g>` (MFH-011) | 3 | the process environment (emitted by the scheduler's spawn hook) |
| **C** | Declaration file — `.memory-fabric.tags` | 4 | nearest file walking up from cwd, else `<config-root>/session-tags.json` |
| **A** | cwd registry lookup | 5 (lowest, `project` only) | `~/.hermes/scheduler/projects.jsonl` (`workdir` / `path` fields) |

Precedence is **per key, not per layer**: layer D can supply `grade` and `chat_id` while layer A
still contributes `project` from the cwd. Merged sources are reported back as a `+`-joined string
(`session_tags+env+cwd_lookup`). Host session tags outrank env tags.

## Layer E — `MEMORY_FABRIC_TAGS` (scheduler lanes, MFH-011)

The scheduler's spawn hook emits one environment variable for a lane wake (producer leg:
SCHED-TAG-001, cross-repo); this plugin is its consumer. Wire form:

```console
$ export MEMORY_FABRIC_TAGS='project=memory-fabric,mode=lane,grade=declared'
```

Comma-joined `key=value` segments over the closed key set `project`, `mode`, `grade`,
`declared_projects` (namespaces joined by `+` inside the value — the comma is the segment
separator). Parsing is strict and fail-closed: an empty segment, a segment without `=`, an empty
key or value, an unknown key, or a duplicate key refuses the WHOLE value with a typed reason naming
the malformed field (`MEMORY_FABRIC_TAGS refused (fail-closed): duplicate key 'project'`). A refused
env declaration is never backfilled by the declaration file or the cwd registry — the session grades
unscoped with that typed reason unless a higher layer (host `session_tags`, pending nonce) already
scopes it on its own.

A syntactically valid value is not proof of scope: chat sessions still grade through
`grade_session_tags` (which requires `chat_id` + `thread_id`), while a lane wake grades through
`grade_lane_scope` — project anchor + declared/verified grade only, because the api_server DM
population carries `thread_id` NULL. `scripts/probe_lane_scope.py <project>` prints the lane grade
as one JSON object and always exits 0 on a typed result.

## Layer D — runtime self-declaration

The host (or a test double) passes tags straight into `initialize`:

```python
provider.initialize(
    "sess-1",
    session_tags={
        "project": "memory-fabric",
        "grade": "declared",
        "chat_id": "chat-1",
        "thread_id": "thread-1",
    },
)
```

`grade_session_tags` (`memory_fabric/controller.py`) requires a `grade` of `declared` (or `verified`)
**and both `chat_id` and `thread_id`**. A tag set missing either identity key grades `UNSCOPED` with
`identity incomplete, missing chat_id, thread_id — session unscoped (fail-closed)`: zero mounts, and
`fabric_remember`/`fabric_write` quarantine every write. Project-only tags are not enough for a chat
session.

This is the only layer a running session can set without touching the filesystem. It wins over every
other layer for the keys it supplies.

## Layer B — `--memory-tags` (single-use nonce, 300s TTL)

```console
$ python -m memory_fabric.cli --memory-tags project=memory-fabric,mode=foreman,grade=declared status
{
  "status": "ok",
  "ok": true,
  "nonce": "fc5eeac9231c4784b56a3cbd317ae87b",
  "tags": {
    "project": "memory-fabric",
    "mode": "foreman",
    "grade": "declared"
  }
}
```

Under the `hermes` launcher the same flag is registered on the provider CLI:

```console
hermes memory-fabric --memory-tags project=memory-fabric,mode=foreman,grade=declared
hermes memory-fabric --memory-tags project=memory-fabric status   # a subcommand may follow
```

The flag alone is enough — **no subcommand is required** for the declaration to be written. The
command writes one declaration file and prints its nonce:

```console
$ ls -l /tmp/mfp/pending-tags/
-rw------- 1 kara kara 110 Dec  3 05:53 fc5eeac9231c4784b56a3cbd317ae87b.json

$ stat -c '%a %n' /tmp/mfp/pending-tags/*.json
600 /tmp/mfp/pending-tags/fc5eeac9231c4784b56a3cbd317ae87b.json

$ cat /tmp/mfp/pending-tags/fc5eeac9231c4784b56a3cbd317ae87b.json
{"_created": 1796295232.9817894, "tags": {"project": "memory-fabric", "mode": "foreman", "grade": "declared"}}
```

Contract, in the order the code enforces it:

- **0600 file, 0700 directory** — set at creation (`os.open(..., 0o600)`), never chmod-after-open.
- **300s TTL** — `PENDING_TTL_SECONDS = 300`; a file older than that is discarded, not consumed.
- **single use** — the file is removed by the first `initialize` that consumes it:

  ```console
  $ python -c "from memory_fabric import tag_arrival as ta; print(ta.consume_pending_nonce('/tmp/mfp')); print(ta.consume_pending_nonce('/tmp/mfp'))"
  {'project': 'memory-fabric', 'mode': 'foreman', 'grade': 'declared'}
  None
  ```

- **fail-closed parsing** — a malformed entry (`project`, `=x`) is a typed refusal, never a guess:

  ```console
  $ python -m memory_fabric.cli --memory-tags project status
  {
    "status": "error",
    "ok": false,
    "provider": "memory-fabric",
    "code": "USAGE",
    "reason": "bad tag entry 'project' (expected KEY=VALUE)"
  }
  $ echo $?
  2
  ```

  No pending file is written on a refusal. (Before the MFP-036 fix this path leaked a Python
  traceback with exit 1.)

## Layer C — declaration file

Repo-local first, nearest wins:

```console
$ cat .memory-fabric.tags
project=memory-fabric
mode=foreman
```

Lines are `KEY=VALUE`; blank lines and `#` comments are ignored. The lookup walks **up** from the
cwd, so a tag file at the repo root covers every subdirectory. With no file in the tree the plugin
falls back to one global JSON file: `<config-root>/session-tags.json`
(`~/.hermes/memory-fabric/session-tags.json` by default), shaped `{"project": "memory-fabric"}`.

Fail-closed rules for this layer:

- A **present but malformed** nearest file refuses the *whole file* — a typo is never trimmed into a
  different declaration — and it blocks the layers below it. There is no fall-through to a farther
  or global file.
- A declaration that names `project` with a **blank value** likewise blocks the cwd lookup: the
  operator declared something, so letting layer A scope the session to a different project would be
  the cross-project guess the fail-closed law forbids.
- Either case is receipted as `declaration_refused` in the merged source string while the session
  stays unscoped (or stays scoped only by a higher layer's keys).

## Layer A — cwd registry lookup

The lowest layer reads the scheduler's project registry and matches **this** cwd against a row:

```console
$ head -1 ~/.hermes/scheduler/projects.jsonl
{"id": "memory-fabric", "workdir": "/home/kara/memory-fabric-plugin", ...}
```

Only two registry fields may name a cwd: `workdir` and `path`. Other path-ish fields (`repo_path`,
`cwd`) are deliberately excluded — a row carrying only those is not a cwd-matchable row, and the
plugin does not treat it as an invitation to guess. Layer A contributes **`project` only**; it never
sets `mode`, `grade` or any other key, and it is skipped entirely when `project` is already known or
when layer C refused.

The lookup path is profile data, not a hard-coded host path — `tag_sources.projects_path` in the
fabric profile (the shipped `coding` profile points at `~/.hermes/scheduler/projects.jsonl`). The
key set is closed: a typo'd `tag_sources` key is a typed config error rather than a silent layer-A
disable. Clear the setting to run without a cwd registry.

## When nothing arrives

No layer supplies anything → the session stays **unscoped** and the merge returns `none`. The plugin
reports that state instead of inventing a project; `mode` / `grade` / mounts degrade to the
project-less behaviour described in the layer rules. Unscoped is a first-class answer, not an error.

## Related

- `README.md` → CLI, for the command surface and exit-code contract.
- `docs/monitoring.md` → what the watchdog reports about these decisions.
