"""kind=FILE slices: file:// only, root-confined, read-once, never forked.

Authority: protocol doc sec 2 (``source: file``, ``uri: file://{workspace}/...``,
load-on-rule) and sec 3 item 4 ("served by location + window, never forked into
storage"). Everything here is hermetic: ``tmp_path`` only, no network, no
fixture outside the test's own directory.
"""

from __future__ import annotations

import dataclasses
import inspect
import os
from pathlib import Path

import pytest

from memory_fabric.file_slices import (
    SLICE_HEAD,
    SLICE_WHOLE,
    FileSlice,
    FileSliceError,
    load_file_slice,
)

MEMORY_TEXT = "line-1\nline-2\nline-3\n"


def _write(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.write_text(text, encoding=encoding)
    return path


def _uri(path: Path) -> str:
    """Absolute file:// URI for a local path (``file:///abs/path``)."""
    return "file://" + str(path)


# -- module contract --------------------------------------------------------


def test_module_exposes_the_pinned_contract():
    assert issubclass(FileSliceError, Exception)
    assert dataclasses.is_dataclass(FileSlice)
    assert [f.name for f in dataclasses.fields(FileSlice)] == [
        "location",
        "content",
        "window",
        "truncated",
    ]
    signature = inspect.signature(load_file_slice)
    params = list(signature.parameters.values())
    assert [p.name for p in params] == ["uri", "slice_name", "max_chars", "workspace"]
    assert params[1].default == SLICE_WHOLE
    assert params[2].kind is inspect.Parameter.KEYWORD_ONLY
    assert params[2].default is None
    assert params[3].kind is inspect.Parameter.KEYWORD_ONLY
    assert params[3].default is None


def test_slice_is_immutable(tmp_path):
    path = _write(tmp_path / "MEMORY.md", "abc")
    result = load_file_slice(_uri(path), SLICE_WHOLE)
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.content = "other"  # type: ignore[misc]


def test_module_holds_no_storage_imports():
    source = Path(
        inspect.getsourcefile(load_file_slice)  # type: ignore[arg-type]
    ).read_text(encoding="utf-8")
    for banned in ("sqlite3", "shelve", "pickle", "socket", "requests", "duckdb"):
        assert banned not in source, f"file slices must not touch {banned}"


# -- whole / head / tail shapes ---------------------------------------------


def test_whole_returns_full_text_with_full_window(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), "whole")
    assert result.content == MEMORY_TEXT
    assert result.window == (0, len(MEMORY_TEXT))
    assert result.truncated is False
    assert result.location == str(path.resolve())


def test_whole_defaults_to_the_whole_slice(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    assert load_file_slice(_uri(path)).content == MEMORY_TEXT


def test_whole_with_cap_trims_the_tail_and_marks_truncated(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), "whole", max_chars=7)
    assert result.content == MEMORY_TEXT[:7]
    assert result.window == (0, 7)
    assert result.truncated is True


def test_whole_at_exact_length_is_not_truncated(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), "whole", max_chars=len(MEMORY_TEXT))
    assert result.content == MEMORY_TEXT
    assert result.window == (0, len(MEMORY_TEXT))
    assert result.truncated is False


def test_whole_cap_larger_than_file_is_not_truncated(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), "whole", max_chars=len(MEMORY_TEXT) + 50)
    assert result.content == MEMORY_TEXT
    assert result.truncated is False


def test_head_returns_first_max_chars(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), "head", max_chars=6)
    assert result.content == MEMORY_TEXT[:6]
    assert result.window == (0, 6)
    assert result.truncated is True


def test_head_without_cap_is_the_whole_file(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), "head")
    assert result.content == MEMORY_TEXT
    assert result.window == (0, len(MEMORY_TEXT))
    assert result.truncated is False


def test_named_slice_is_a_tail_window(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), "tail", max_chars=8)
    assert result.content == MEMORY_TEXT[-8:]
    assert result.window == (len(MEMORY_TEXT) - 8, len(MEMORY_TEXT))
    assert result.truncated is True


def test_slice_names_are_matched_exactly_and_case_sensitively(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    assert load_file_slice(_uri(path), SLICE_HEAD, max_chars=4).window == (0, 4)
    assert load_file_slice(_uri(path), SLICE_WHOLE, max_chars=4).window == (0, 4)
    # "Head" is not the pinned "head" name: it names a tail window instead of
    # being silently normalised onto the head shape.
    title_case = load_file_slice(_uri(path), "Head", max_chars=4)
    assert title_case.window == (len(MEMORY_TEXT) - 4, len(MEMORY_TEXT))
    assert title_case.content == MEMORY_TEXT[-4:]


@pytest.mark.parametrize("slice_name", ["task-packet", "recent", "L-file", "T0"])
def test_any_other_slice_name_is_the_tail_window(slice_name, tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), slice_name, max_chars=5)
    assert result.content == MEMORY_TEXT[-5:]
    assert result.window == (len(MEMORY_TEXT) - 5, len(MEMORY_TEXT))


def test_tail_without_cap_is_the_whole_file(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), "tail")
    assert result.content == MEMORY_TEXT
    assert result.window == (0, len(MEMORY_TEXT))
    assert result.truncated is False


def test_tail_cap_larger_than_file_is_not_truncated(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), "tail", max_chars=len(MEMORY_TEXT) * 3)
    assert result.content == MEMORY_TEXT
    assert result.window == (0, len(MEMORY_TEXT))
    assert result.truncated is False


# -- the cap counts decoded characters, not bytes ---------------------------


def test_cap_counts_characters_after_utf8_decode(tmp_path):
    text = "áéíóú"  # 5 characters, 10 UTF-8 bytes
    path = _write(tmp_path / "MEMORY.md", text)
    result = load_file_slice(_uri(path), "head", max_chars=3)
    assert result.content == "áéí"
    assert result.window == (0, 3)
    assert result.truncated is True


def test_whole_file_is_measured_in_characters(tmp_path):
    text = "áéíóú"
    path = _write(tmp_path / "MEMORY.md", text)
    result = load_file_slice(_uri(path), "whole")
    assert len(result.content) == 5
    assert result.window == (0, 5)


def test_zero_cap_yields_empty_windows(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    head = load_file_slice(_uri(path), "head", max_chars=0)
    assert (head.content, head.window, head.truncated) == ("", (0, 0), True)
    tail = load_file_slice(_uri(path), "tail", max_chars=0)
    assert (tail.content, tail.window, tail.truncated) == (
        "",
        (len(MEMORY_TEXT), len(MEMORY_TEXT)),
        True,
    )
    empty_file = _write(tmp_path / "EMPTY.md", "")
    whole = load_file_slice(_uri(empty_file), "whole", max_chars=0)
    assert (whole.content, whole.window, whole.truncated) == ("", (0, 0), False)


def test_newlines_are_not_translated(tmp_path):
    path = tmp_path / "MEMORY.md"
    path.write_bytes(b"a\r\nb")
    result = load_file_slice(_uri(path), "whole")
    assert result.content == "a\r\nb"
    assert result.window == (0, 4)


# -- URI forms --------------------------------------------------------------


def test_absolute_uri_form_is_served(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(f"file://{path}", "whole")
    assert result.content == MEMORY_TEXT


def test_workspace_relative_uri_is_expanded(tmp_path):
    _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(
        "file://{workspace}/MEMORY.md", "whole", workspace=str(tmp_path)
    )
    assert result.content == MEMORY_TEXT
    assert result.location == str((tmp_path / "MEMORY.md").resolve())


def test_workspace_relative_uri_accepts_nested_paths(tmp_path):
    nested = tmp_path / "docs"
    nested.mkdir()
    _write(nested / "brief.md", "brief")
    result = load_file_slice(
        "file://{workspace}/docs/brief.md", "whole", workspace=tmp_path
    )
    assert result.content == "brief"


def test_bare_relative_uri_needs_and_uses_workspace(tmp_path):
    _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice("file:MEMORY.md", "whole", workspace=str(tmp_path))
    assert result.content == MEMORY_TEXT
    with pytest.raises(FileSliceError, match="workspace"):
        load_file_slice("file:MEMORY.md", "whole")


def test_workspace_placeholder_without_workspace_fails_closed(tmp_path):
    _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    with pytest.raises(FileSliceError, match="workspace"):
        load_file_slice("file://{workspace}/MEMORY.md", "whole")


def test_percent_encoded_path_is_decoded(tmp_path):
    path = _write(tmp_path / "MEMORY NOTES.md", MEMORY_TEXT)
    result = load_file_slice(f"file://{tmp_path}/MEMORY%20NOTES.md", "whole")
    assert result.content == MEMORY_TEXT
    assert result.location == str(path.resolve())


def test_scheme_is_case_insensitive(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    assert load_file_slice(f"FILE://{path}", "whole").content == MEMORY_TEXT


def test_surrounding_whitespace_in_the_uri_is_ignored(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    assert load_file_slice(f"  {_uri(path)}\n", "whole").content == MEMORY_TEXT


# -- fail-closed URI refusals ----------------------------------------------


@pytest.mark.parametrize(
    "uri",
    [
        "https://example.com/MEMORY.md",
        "duckbrain://ns/proj-acme/kinds/prd",
        "auger://spec/task-1/*",
        "s3://bucket/MEMORY.md",
        "/tmp/MEMORY.md",
        "MEMORY.md",
        "",
        "   ",
        "file:///tmp/MEMORY.md?slice=head",
        "file:///tmp/MEMORY.md#frag",
        "file://example.com/MEMORY.md",
        "file://{project}/MEMORY.md",
        "file:///",
    ],
)
def test_unsupported_uris_fail_closed(uri, tmp_path):
    with pytest.raises(FileSliceError):
        load_file_slice(uri, "whole", workspace=str(tmp_path))


def test_nul_byte_in_path_is_refused(tmp_path):
    with pytest.raises(FileSliceError, match="NUL"):
        load_file_slice("file:///tmp/a%00b", "whole")


def test_non_string_uri_is_refused():
    with pytest.raises(FileSliceError, match="string"):
        load_file_slice(Path("/tmp/MEMORY.md"))  # type: ignore[arg-type]


# -- path resolution / confinement ----------------------------------------


def test_missing_file_fails_closed(tmp_path):
    with pytest.raises(FileSliceError, match="does not exist"):
        load_file_slice(_uri(tmp_path / "nope.md"), "whole")


def test_directory_is_not_a_slice(tmp_path):
    with pytest.raises(FileSliceError, match="not a regular file"):
        load_file_slice(_uri(tmp_path), "whole")


def test_workspace_root_must_exist(tmp_path):
    with pytest.raises(FileSliceError, match="workspace root"):
        load_file_slice(
            "file://{workspace}/MEMORY.md",
            "whole",
            workspace=str(tmp_path / "absent"),
        )


def test_traversal_outside_workspace_is_refused(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    outside = _write(tmp_path / "secret.md", "secret")
    assert outside.exists()  # it exists; the refusal is the point
    with pytest.raises(FileSliceError, match="escapes the workspace root"):
        load_file_slice("file://{workspace}/../secret.md", "whole", workspace=str(root))


def test_percent_encoded_traversal_is_refused(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    _write(tmp_path / "secret.md", "secret")
    with pytest.raises(FileSliceError, match="escapes the workspace root"):
        load_file_slice(
            "file://{workspace}/%2e%2e/secret.md", "whole", workspace=str(root)
        )


def test_absolute_path_outside_workspace_is_refused(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    outside = _write(tmp_path / "secret.md", "secret")
    with pytest.raises(FileSliceError, match="escapes the workspace root"):
        load_file_slice(_uri(outside), "whole", workspace=str(root))


def test_dotdot_that_stays_inside_the_root_is_served(tmp_path):
    root = tmp_path / "proj"
    (root / "docs").mkdir(parents=True)
    _write(root / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(
        "file://{workspace}/docs/../MEMORY.md", "whole", workspace=str(root)
    )
    assert result.content == MEMORY_TEXT


def test_absolute_path_without_workspace_has_no_root_to_escape(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(f"file://{tmp_path}/sub/../MEMORY.md", "whole")
    assert result.content == MEMORY_TEXT
    assert result.location == str(path.resolve())


def test_symlink_inside_the_root_is_allowed(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    target = _write(root / "MEMORY.md", MEMORY_TEXT)
    (root / "LINK.md").symlink_to(target)
    result = load_file_slice("file://{workspace}/LINK.md", "whole", workspace=str(root))
    assert result.content == MEMORY_TEXT
    assert result.location == str(target.resolve())


def test_symlink_escape_is_refused(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    secret = _write(tmp_path / "secret.md", "secret")
    (root / "ESCAPE.md").symlink_to(secret)
    with pytest.raises(FileSliceError, match="escapes the workspace root"):
        load_file_slice("file://{workspace}/ESCAPE.md", "whole", workspace=str(root))


def test_broken_symlink_fails_closed(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "DANGLING.md").symlink_to(root / "absent.md")
    with pytest.raises(FileSliceError, match="does not exist"):
        load_file_slice("file://{workspace}/DANGLING.md", "whole", workspace=str(root))


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads mode-000 files")
def test_unreadable_file_fails_closed(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    path.chmod(0o000)
    try:
        with pytest.raises(FileSliceError, match="unreadable"):
            load_file_slice(_uri(path), "whole")
    finally:
        path.chmod(0o600)


def test_non_utf8_file_fails_closed(tmp_path):
    path = tmp_path / "MEMORY.md"
    path.write_bytes(b"ok \xff\xfe not utf-8")
    with pytest.raises(FileSliceError, match="UTF-8"):
        load_file_slice(_uri(path), "whole")


# -- argument validation ----------------------------------------------------


@pytest.mark.parametrize("max_chars", [-1, -100])
def test_negative_cap_is_refused(max_chars, tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    with pytest.raises(FileSliceError, match="max_chars"):
        load_file_slice(_uri(path), "whole", max_chars=max_chars)


@pytest.mark.parametrize("max_chars", ["10", 1.5, True])
def test_non_int_cap_is_refused(max_chars, tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    with pytest.raises(FileSliceError, match="max_chars"):
        load_file_slice(_uri(path), "whole", max_chars=max_chars)


def test_non_string_slice_name_is_refused(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    with pytest.raises(FileSliceError, match="slice_name"):
        load_file_slice(_uri(path), None)  # type: ignore[arg-type]


# -- read-once, no cache, no writes ----------------------------------------


def test_reads_the_file_exactly_once_per_call(tmp_path, monkeypatch):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    calls = []
    real_read_bytes = Path.read_bytes

    def counting_read_bytes(self):
        calls.append(self)
        return real_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", counting_read_bytes)
    load_file_slice(_uri(path), "head", max_chars=5)
    assert len(calls) == 1


def test_no_cache_between_calls(tmp_path):
    path = _write(tmp_path / "MEMORY.md", "first")
    assert load_file_slice(_uri(path), "whole").content == "first"
    _write(path, "second-and-longer")
    assert load_file_slice(_uri(path), "whole").content == "second-and-longer"
    assert load_file_slice(_uri(path), "tail", max_chars=6).content == "longer"


def test_load_leaves_the_directory_untouched(tmp_path):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    before = {entry.name: entry.read_bytes() for entry in tmp_path.iterdir()}
    for name in ("whole", "head", "tail"):
        load_file_slice(_uri(path), name, max_chars=4)
    after = {entry.name: entry.read_bytes() for entry in tmp_path.iterdir()}
    assert after == before
    assert sorted(after) == ["MEMORY.md"]


def test_load_is_network_free(tmp_path, no_network):
    path = _write(tmp_path / "MEMORY.md", MEMORY_TEXT)
    result = load_file_slice(_uri(path), "whole")
    assert result.content == MEMORY_TEXT
    assert no_network.hits == []
