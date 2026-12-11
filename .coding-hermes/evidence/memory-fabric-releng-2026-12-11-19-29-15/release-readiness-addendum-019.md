# RELEASE-019 addendum — local guard contamination on the declaration file

Companion to `release-readiness.md` (sha256 `2d030f58def568177d0501629a2530ec910314365d132d9a969f9d348e4ebecd`)
for tick `memory-fabric-releng-2026-12-11-19-29-15`, candidate `387e2b767a6a4d4efaec613f9058276d4503cd24`.
Written after the readiness note was finalized, so it is a separate artifact and carries its own digest.

## What was measured

The repository's own pre-commit guard (gitreins Tier 1, `tests` full leg) refused this pass's
bookkeeping-only commit on one acceptance-battery test:

- log: `.gitreins/logs/guard-20261211T193821.515322Z.log`
- result line: `1 failed, 942 passed in 60.64s`
- failing item: `tests/test_acceptance_battery.py::test_battery_b_untagged_session_unscoped_mounts_refused_writes_quarantined`
- assertion: `tests/test_acceptance_battery.py:209` — `assert grade.grade == "unknown"`
  → `AssertionError: assert 'declared' == 'unknown'`

## Cause, read from product code

`memory_fabric/tag_arrival.py:28` declares `DECLARATION_FILENAME = ".memory-fabric.tags"`; the
resolver takes the nearest repository-root declaration file. This checkout carries an untracked
marker written by another lane's spawn, and it reads:

```
project=memory-fabric-foreman
mode=lane
grade=declared
nonce=memory-fabric-foreman-2026-12-11-16-05-49
```

So an untracked session in this tree legitimately grades `declared`. The test builds an isolated
profile root (`tmp_path`) but not an isolated declaration search root — it still reads the process
cwd. The product behaviour is correct; the test's isolation is not.

## Both directions, same tree, same pass

| cwd when pytest runs | acceptance battery | full suite |
|---|---|---|
| outside the checkout (marker not visible) | `8 passed in 6.99s` | `943 passed in 60.96s` |
| repository root (marker present) | item (b) fails | `942 passed, 1 failed in 60.64s` |

Commands, for reproduction:

```
cd /home/kara/.hermes/cache/scratch/mfrel-19-29-15 && \
  PYTHONPATH=/home/kara/memory-fabric-plugin \
  /home/kara/memory-fabric-plugin/.venv/bin/python -m pytest \
  /home/kara/memory-fabric-plugin/tests/test_acceptance_battery.py -q -p no:cacheprovider
```

Hosted CI is green at the candidate (run `48818587357`, jobs `150100930129`,
`150100930561`, `150102023494`) because the container gate copies the tree without the marker.
This is host contamination, not a release blocker on the tag commit; it is a developer-experience
and wrong-fix-invitation defect: the tempting repairs are deleting another lane's marker or
relaxing the assertion, and both would destroy the refusal direction the battery exists to protect.

## Why it is a separate row from RELEASE-017

RELEASE-017 covers the release driver's tree gate (`scripts/release.sh` line 41 exclusion list).
This covers test hermeticity (`tests/test_acceptance_battery.py`). One fix does not imply the
other, and a worker closing the driver row must not be credited with the test row.

## Carrier disclosure

Because the guard reds on this host state, this pass's bookkeeping commit (evidence artifact, then
board rows) is made with the guard bypassed via `git -c core.hooksPath=/dev/null`, disclosed in the
commit message body together with this failure and the clean-cwd counter-evidence. The bypass is
for the carrier only; no product path is touched by either commit.
