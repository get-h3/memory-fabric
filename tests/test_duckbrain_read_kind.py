import json
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

from memory_fabric.client import (
    DuckBrainReadClient,
    DuckBrainReadSettings,
    build_read_query,
)


URI = "duckbrain://ns/example/kinds/*"


def _client(items):
    settings = DuckBrainReadSettings("http://127.0.0.1:1", "TEST", "token", 1, 50)
    client = DuckBrainReadClient(settings)
    calls = []

    class Response(BytesIO):
        def getcode(self):
            return 200

    def open_request(request, timeout):
        calls.append(request)
        return Response(json.dumps({"items": items}).encode())

    client._urlopen = open_request
    return client, calls


def test_completed_window_filters_and_preserves_order():
    items = [
        {"content": json.dumps({"kind": kind, "id": name})}
        for kind, name in [
            ("lesson", "lesson"),
            ("completed", "first"),
            ("probe", "probe"),
            ("completed", "second"),
            ("completed", "third"),
        ]
    ] + [{"content": "not json"}, {"content": "[]"}]
    client, calls = _client(items)
    result = client.fetch_slice(URI, "last_n_completed:2")
    assert [json.loads(line)["id"] for line in result.content.splitlines() if line] == [
        "first",
        "second",
    ]
    assert result.records == 2
    assert "window=7, matched kind=completed 3, kept 2, limit=2" in result.detail
    assert len(calls) == 1 and calls[0].get_method() == "GET"
    assert parse_qs(urlsplit(calls[0].full_url).query) == {
        "namespace": ["example"],
        "limit": ["32"],
    }


def test_completed_window_empty_is_not_padded():
    client, calls = _client([{"content": '{"kind":"lesson"}'}, {"content": "bad"}])
    result = client.fetch_slice(URI, "last_n_completed:5")
    assert result.content == "" and result.records == 0
    assert "kind-filtered empty" in result.detail
    assert "window=2, matched kind=completed 0, kept 0, limit=5" in result.detail
    assert len(calls) == 1


def test_query_metadata_is_local_and_window_is_capped():
    settings = DuckBrainReadSettings("http://127.0.0.1:1", "TEST", "token", 1, 10)
    query = build_read_query(URI, "last_n_completed:5", settings)
    assert query == {"namespace": "example", "limit": "10"}
    assert query.completed_limit == 5
    domain = build_read_query(URI, "kind:lesson", settings)
    assert domain == {"namespace": "example", "domain": "lesson", "limit": "10"}
    assert domain.completed_limit is None
