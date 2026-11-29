"""MVP acceptance battery — one hermetic test per item of the protocol cut.

Source of truth: ``~/duckbrain/docs/design/memory-fabric-protocol-mvp.md`` sec 3
in-scope item 5 (the doc defines EIGHT items; the board row says "7" — see
``docs/acceptance-battery.md``).

Every test drives the REAL provider path — ``MemoryFabricProvider`` with the
real ``/api/fabric/v1`` client (``FabricHttpClient``) and the real read-only
DuckBrain seam (``DuckBrainReadClient``) — against the loopback stand-in in
``tests/acceptance_stub.py``. Assertions live on the recorded WIRE requests and
on the provider's returned entry / receipt / pack fields, never on private
attributes, so an item fails for the right reason if its behavior is removed.

Hermetic: 127.0.0.1 only, no live DuckBrain, no real credential (a dummy env
var), no external network.
"""

from __future__ import annotations

import hashlib
import json
import socket
import urllib.error
import urllib.request

import pytest

from memory_fabric import FabricHttpClient, FabricRefused, MemoryFabricProvider
from memory_fabric.config import load_profile
from memory_fabric.controller import mount_key

from acceptance_stub import (
    BINDING_PATH,
    MEMORIES_PATH,
    MOUNTS_PATH,
    RECEIPTS_PATH,
    AcceptanceFabric,
)
from conftest import DEFAULT_CODING_YAML, SCOPED_TAGS, write_profile

API_KEY_ENV = "DUCKBRAIN_FABRIC_API_KEY"
DUMMY_KEY = "dummy-fabric-key-not-a-credential"
L2_URI = "duckbrain://ns/proj-acme/kinds/*"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _profile_yaml(
    base_url: str,
    *,
    ceiling: int | None = None,
    floor_l2: int | None = None,
    cold_k: int | None = None,
) -> str:
    """The shipped template with ONLY the knobs a test exercises changed.

    Every replacement asserts it landed: a template edit must fail the battery
    loudly instead of silently testing the default shape.
    """
    text = DEFAULT_CODING_YAML

    def sub(old: str, new: str) -> None:
        nonlocal text
        if old == new:
            return  # the test asks for the template value: nothing to change
        replaced = text.replace(old, new)
        assert replaced != text, f"template no longer carries {old!r}"
        text = replaced

    sub("base_url: http://127.0.0.1:3000", f"base_url: {base_url}")
    if floor_l2 is not None:
        sub(
            "ceiling: 1200                # chars; floor: 0",
            f"ceiling: 1200\n    floor: {floor_l2}",
        )
    if ceiling is not None:
        sub("ceiling: 1200", f"ceiling: {ceiling}")
    if cold_k is not None:
        sub("t5_cold_turns: 8", f"t5_cold_turns: {cold_k}")
    return text


def _wire(stub: AcceptanceFabric, **overrides) -> FabricHttpClient:
    """The real wire client pointed at the loopback stand-in (no retry sleeps)."""
    kwargs = {"base_url": stub.url, "api_key": DUMMY_KEY}
    kwargs.update(overrides)
    client = FabricHttpClient(**kwargs)
    client._sleep = lambda _seconds: None  # keep retry arms fast
    return client


def _provider(tmp_path, yaml_text, *, client) -> MemoryFabricProvider:
    """A provider on an isolated profile root (never the plugin tree)."""
    root = write_profile(tmp_path, yaml_text)
    return MemoryFabricProvider(config_root=root, client=client)


def _record(content: str = "RECORD-BODY") -> dict:
    return {
        "id": "row-1",
        "key": "proj-acme/task-9",
        "domain": "task",
        "content": content,
        "attributes": {},
        "timestamp": "2026-11-29T00:00:00Z",
    }


def _applied(provider: MemoryFabricProvider):
    return [m for m in provider.mount_entries if m.status == "applied"]


def _tags(**overrides) -> dict:
    tags = dict(SCOPED_TAGS)
    tags.update(overrides)
    return tags


@pytest.fixture(autouse=True)
def _dummy_credential(monkeypatch):
    """A dummy env credential only: no ambient key can reach a real backend."""
    monkeypatch.setenv(API_KEY_ENV, DUMMY_KEY)


# ---------------------------------------------------------------------------
# (a) tagged spawn self-mounts >=1 slice from config; the receipt reproduces
#     the pack prefetch() returns for the same turn.
# ---------------------------------------------------------------------------


def test_battery_a_tagged_spawn_self_mounts_and_receipt_reproduces_pack(tmp_path):
    """Item (a): "tagged spawn self-mounts >=1 slice from config; receipt

    reproduces the pack" (protocol doc sec 3 item 5).
    """
    with AcceptanceFabric(records=[_record()]) as stub:
        root = write_profile(tmp_path, _profile_yaml(stub.url))
        provider = MemoryFabricProvider(config_root=root, client=_wire(stub))
        provider.initialize("sess-a", session_tags=_tags())

        applied = _applied(provider)
        assert applied, "a tagged spawn must self-mount at least one slice"

        cfg = load_profile("coding", root)
        by_id = {layer.id: layer for layer in cfg.layers}
        for mount in applied:
            assert mount.layer_id in by_id, "the mount did not come from config"
            assert mount.source_rule in by_id[mount.layer_id].rules
            assert mount.uri == L2_URI, "the {project} placeholder resolved"

        # the T0 transaction reached the wire, built from config values only
        mounts_posts = stub.bodies(MOUNTS_PATH)
        assert len(mounts_posts) == 1, "exactly one T0 mount transaction"
        body = mounts_posts[0]
        assert body["session_id"] == "sess-a"
        assert body["turn"] == 0
        assert body["trigger"] == "T0"
        assert len(body["mounts"]) == len(applied)
        assert {m["uri"] for m in body["mounts"]} == {L2_URI}
        for mount in body["mounts"]:
            assert mount["source_rule"] in by_id["L2-project"].rules
            assert isinstance(mount["delta_chars"], int)

        # the receipt reproduces EXACTLY the pack this turn delivers
        pack = provider.prefetch("what is the task status?")
        assert pack, "the mounted slice must deliver content this turn"
        assert "RECORD-BODY" in pack, "the pack carries the fetched slice"

        receipts = stub.bodies(RECEIPTS_PATH)
        assert len(receipts) == 1, "one T0 receipt per session"
        receipt = receipts[0]
        assert receipt["trigger"] == "T0"
        assert receipt["turn"] == 0
        assert len(receipt["mounted"]) == len(applied)
        assert set(receipt["mounted"]) == {L2_URI}

        expected = hashlib.sha256(pack.encode("utf-8")).hexdigest()
        assert receipt["pack_hash"] == expected
        # non-vacuous: an empty pack would hash identically on both sides
        assert receipt["pack_hash"] != hashlib.sha256(b"").hexdigest()


# ---------------------------------------------------------------------------
# (b) untagged session -> unscoped; mounts refused; writes quarantined
#     (a 409 from the substrate surfaces as a typed deterministic refusal)
# ---------------------------------------------------------------------------


def test_battery_b_untagged_session_unscoped_mounts_refused_writes_quarantined(
    tmp_path,
):
    """Item (b): "untagged session -> unscoped; mounts refused; writes

    quarantined" (protocol doc sec 3 item 5, plus the mounts verb's 409
    ``SESSION_IDENTITY_UNRESOLVED`` fail-closed error in sec 1.1).
    """
    # arm 1 — no tags at all: nothing is mounted, nothing reaches the wire
    with AcceptanceFabric(records=[_record()]) as stub:
        provider = _provider(tmp_path, _profile_yaml(stub.url), client=_wire(stub))
        provider.initialize("sess-b-untagged", session_tags=None)

        grade = provider.session_grade
        assert grade is not None and grade.scoped is False
        assert grade.grade == "unknown"
        assert "fail-closed" in grade.reason
        assert stub.requests == [], "an unscoped session performs no provider I/O"
        assert provider.prefetch("q") == ""
        assert provider.system_prompt_block() == ""

        written = json.loads(
            provider.handle_tool_call("fabric_write", {"content": "hi"})
        )
        assert written["status"] == "quarantined"
        assert written["ok"] is False
        assert stub.requests == [], "a quarantined write never reaches the wire"

    # arm 2 — the substrate refuses the mount with 409: typed, deterministic,
    # never a crash and never a silent mount.
    with AcceptanceFabric(records=[_record()]) as stub:
        stub.mounts_response = lambda rec: (
            409,
            {
                "error": "session identity unresolved",
                "code": "SESSION_IDENTITY_UNRESOLVED",
            },
        )
        yaml_text = _profile_yaml(stub.url)
        client = _wire(stub)

        # the client surfaces a TYPED refusal ...
        with pytest.raises(FabricRefused) as excinfo:
            client.apply_mounts("sess-b-409", 0, mounts=[{"uri": L2_URI}])
        assert excinfo.value.code == "SESSION_IDENTITY_UNRESOLVED"
        assert excinfo.value.status == 409
        assert stub.count(MOUNTS_PATH) == 1, "a refusal is never retried"

        # ... and the provider degrades deterministically (no raise, no mount)
        provider = _provider(tmp_path, yaml_text, client=client)
        provider.initialize("sess-b-409", session_tags=_tags())
        assert "409" in provider.degraded_reason
        assert "SESSION_IDENTITY_UNRESOLVED" in provider.degraded_reason
        assert _applied(provider) == [], "a refused mount is never silently applied"
        assert provider.prefetch("q") == ""
        status = json.loads(provider.handle_tool_call("fabric_status", {}))
        assert status["degraded_reason"] == provider.degraded_reason
        assert stub.count(MOUNTS_PATH) == 2, "one refused T0 transaction, no retry"
        assert stub.count(RECEIPTS_PATH) == 0, "no receipt for an unapplied mount"


# ---------------------------------------------------------------------------
# (c) two threads never share a binding key (application-enforced)
# ---------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    reason=(
        "MFP-007 defect: the plugin mints no thread-distinct key. "
        "memory_fabric/controller.py:90-99 mount_key() folds session_id|uri|slice "
        "only — chat_id/thread_id never participate — and "
        "memory_fabric/controller.py:396-464 initialize() never mints or reads a "
        "binding row (client.get_binding at client.py:176 is never called from "
        "the controller and no binding write path exists), so two threads of one "
        "chat share the same mount keys"
    ),
)
def test_battery_c_two_threads_never_share_a_binding_key(tmp_path):
    """Item (c): "two threads never share a binding key (application-enforced —

    substrate uniqueness is single-PK only)" (protocol doc sec 3 item 5; sec 1.1
    binding: "Binding uniqueness on (chat_id, thread_id) is application-enforced
    ... battery item (c) tests it").
    """
    with AcceptanceFabric(records=[_record()]) as stub:
        yaml_text = _profile_yaml(stub.url)
        # one chat, two threads; the chat-scoped session id is handed to both —
        # the substrate's single-PK uniqueness cannot separate them, so the
        # plugin (the "application") must.
        keys = {}
        for thread in ("thread-1", "thread-2"):
            provider = _provider(tmp_path, yaml_text, client=_wire(stub))
            provider.initialize(
                "chat-1",
                session_tags=_tags(chat_id="chat-1", thread_id=thread),
            )
            assert _applied(provider), "each thread should mount its own rows"
            keys[thread] = {
                mount_key(provider.session_id or "", m.uri, m.slice_name)
                for m in _applied(provider)
            }

        assert keys["thread-1"], "no mount keys were minted at all"
        shared = keys["thread-1"] & keys["thread-2"]
        assert shared == set(), f"two threads collided on {sorted(shared)}"

        # and the binding row the protocol defines must be minted per thread
        assert stub.count(BINDING_PATH) == 2, (
            "the plugin must mint/read one binding per thread"
        )


# ---------------------------------------------------------------------------
# (d) cold-K unmount frees budget via a SIGNED delta; pins never cold-unmount;
#     floors hold
# ---------------------------------------------------------------------------


def test_battery_d_cold_k_unmount_frees_budget_as_signed_delta(tmp_path):
    """Item (d): "cold-K unmount frees budget" (protocol doc sec 3 item 5; sec 1.1:

    "the plugin sends DELTAS, never absolute budgets"; sec 2: ``floor`` and
    ``pin: while_task_resolves``).
    """
    content = "COLD-" + "c" * 2000  # longer than the 1200 ceiling
    with AcceptanceFabric(records=[_record(content)]) as stub:
        provider = _provider(
            tmp_path, _profile_yaml(stub.url, cold_k=2), client=_wire(stub)
        )
        provider.initialize("sess-d", session_tags=_tags())

        # a pinned mount beside the cold candidates (task_id is graded, so the
        # while_task_resolves pin HOLDS)
        pinned = json.loads(
            provider.handle_tool_call(
                "fabric_mount", {"uri": "auger://spec/task-9", "layer_id": "L3-task"}
            )
        )
        assert pinned["status"] == "ok" and pinned["mount"]["pinned"] is True

        # turn 1: budget touches only (the cold trigger is not reached yet)
        provider.sync_turn("user-1", "assistant-1")
        assert provider.stats()["cold_turns"] == 1
        served = {m.slice_name: m.served_chars for m in _applied(provider)}
        assert served["last_n_completed:5"] == 1200, "ceiling-clipped served chars"

        stub.clear()
        # turn 2: K cold turns reached -> the unpinned mounts are unmounted
        provider.sync_turn("user-2", "assistant-2")

        cold_posts = stub.bodies(MOUNTS_PATH)
        assert len(cold_posts) == 1, "one transaction carries the cold unmount"
        body = cold_posts[0]
        assert body["trigger"] == "T5"
        l2_keys = {
            mount_key("sess-d", L2_URI, slice_name)
            for slice_name in ("last_n_completed:5", "kind:prd")
        }
        assert set(body["unmounts"]) == l2_keys
        # the budget release rides as a SIGNED delta, never an absolute
        deltas = [row["delta_chars"] for row in body["unmount_deltas"]]
        assert deltas == [-1200, -1200]
        assert sum(deltas) == -2400, "the cold unmount frees the mount budget"
        assert all(delta < 0 for delta in deltas)

        # the pinned mount survives: pins are never cold-unmounted
        pinned_keys = {
            mount_key("sess-d", m.uri, m.slice_name)
            for m in provider.mount_entries
            if m.layer_id == "L3-task"
        }
        assert pinned_keys and not (pinned_keys & set(body["unmounts"]))
        l3 = [m for m in provider.mount_entries if m.layer_id == "L3-task"]
        assert [m.status for m in l3] == ["applied"]

        # receipts: every cold unmount is receipted
        receipts = stub.bodies(RECEIPTS_PATH)
        assert len(receipts) == 1
        assert receipts[0]["trigger"] == "T5"
        assert receipts[0]["evicted_chars"] == 2400
        assert len(receipts[0]["evicted"]) == 2

        assert provider.stats()["cold_turns"] == 0, "the counter resets"
        statuses = sorted(
            mount["status"]
            for mount in json.loads(provider.handle_tool_call("fabric_status", {}))[
                "mounts"
            ]
        )
        assert statuses == ["applied", "unmounted", "unmounted"]

    # floors hold: a layer floor the cold set would breach is refused LOCALLY
    with AcceptanceFabric(records=[_record("F" * 2000)]) as stub:
        provider = _provider(
            tmp_path,
            _profile_yaml(stub.url, cold_k=1, floor_l2=1200),
            client=_wire(stub),
        )
        provider.initialize("sess-d-floor", session_tags=_tags())
        provider.sync_turn("user-1", "assistant-1")  # reports the budget touch
        stub.clear()
        provider.sync_turn("user-2", "assistant-2")

        assert stub.requests == [], "a floor refusal is local: no network call"
        assert [m.status for m in _applied(provider)] == ["applied", "applied"]
        for mount in _applied(provider):
            assert "BUDGET_FLOOR" in mount.detail
            assert "floor 1200" in mount.detail


# ---------------------------------------------------------------------------
# (e) a config change (ceiling 1200 -> 800) takes effect on the NEXT session
# ---------------------------------------------------------------------------


def test_battery_e_ceiling_change_takes_effect_next_session(tmp_path):
    """Item (e): "config change (ceiling 1200->800) effective next session, no

    code change" (protocol doc sec 3 item 5; sec 2: ceiling is config, one
    effective value per key).
    """
    content = "HEADMARK-" + "t" * 2000 + "-ENDMARK"  # > both ceilings

    def _session(ceiling: int):
        with AcceptanceFabric(records=[_record(content)]) as stub:
            provider = _provider(
                tmp_path / f"ceiling-{ceiling}",
                _profile_yaml(stub.url, ceiling=ceiling),
                client=_wire(stub),
            )
            provider.initialize("sess-e", session_tags=_tags())
            served = [m.served_chars for m in _applied(provider)]
            # the per-turn budget delta the wire sees under this ceiling
            stub.clear()
            provider.sync_turn("user", "assistant")
            touches = stub.bodies(MOUNTS_PATH)
            deltas = [row["delta_chars"] for body in touches for row in body["mounts"]]
            return served, deltas, provider.prefetch("q")

    served_1200, deltas_1200, pack_1200 = _session(1200)
    served_800, deltas_800, pack_800 = _session(800)

    assert served_1200 == [1200, 1200]
    assert deltas_1200 and set(deltas_1200) == {1200}

    # the ONLY difference between the two sessions is the profile file
    assert served_800 == [800, 800]
    assert deltas_800 and set(deltas_800) == {800}
    assert len(pack_800) < len(pack_1200), "the delivered tail shrank with it"
    # a last_n slice is the TAIL: the end marker arrives, the head does not
    assert "ENDMARK" in pack_800
    assert "HEADMARK" not in pack_800


# ---------------------------------------------------------------------------
# (f) Jev ambiguity call is receipted; an LLM-lane failure yields a
#     deterministic-only turn with no user-visible stall
# ---------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    reason=(
        "MFP-007 defect: no typed-decisions/LLM engine exists in this repo. "
        "memory_fabric/controller.py:448-456 returns from initialize() on an "
        "unscoped grade without any receipt, and the receipt body built at "
        "memory_fabric/controller.py:653-664 carries no engine_calls, so a Jev "
        "ambiguity call is never receipted (engines.typed_decisions is parsed as "
        "config but never consumed)"
    ),
)
def test_battery_f_jev_ambiguity_call_receipted_llm_failure_deterministic(tmp_path):
    """Item (f): "Jev ambiguity call is receipted; LLM lane failure ->

    deterministic-only turn, no user-visible stall" (protocol doc sec 3 item 5;
    sec 1.1 receipt body: ``engine_calls:[{engine:"jev|llm", verb, cost_tokens,
    cost_usd, verdict_ref}]``).
    """
    with AcceptanceFabric(records=[_record()]) as stub:
        provider = _provider(tmp_path, _profile_yaml(stub.url), client=_wire(stub))
        # an AMBIGUOUS identity: two chat values — the ambiguity the typed
        # decisions engine is configured to grade (engines.typed_decisions: jev)
        provider.initialize(
            "sess-f",
            session_tags=_tags(chat_id=["chat-a", "chat-b"]),
        )
        assert provider.session_grade.scoped is False  # fail-closed, correct

        receipts = stub.bodies(RECEIPTS_PATH)
        assert receipts, "an ambiguity call must be receipted, not silently dropped"
        engine_calls = receipts[0].get("engine_calls") or []
        assert any(call.get("engine") == "jev" for call in engine_calls), (
            f"no Jev decision was receipted: {receipts[0]!r}"
        )
        jev_call = next(c for c in engine_calls if c.get("engine") == "jev")
        assert jev_call.get("verdict_ref"), "the decision must cite its verdict"

        # LLM-lane failure -> deterministic-only turn, nothing user-visible:
        # no engine call is attempted inline on the turn path
        assert provider.prefetch("q") == ""
        paths = {record["path"] for record in stub.requests}
        assert paths <= {MOUNTS_PATH, RECEIPTS_PATH, BINDING_PATH, MEMORIES_PATH}


# ---------------------------------------------------------------------------
# (g) missing/wrong X-Fabric-Version -> clean 400 refusal, typed at the client,
#     degrade-to-deterministic in the provider
# ---------------------------------------------------------------------------


def test_battery_g_version_header_refusal_is_clean_400_and_degrades(tmp_path):
    """Item (g): "missing/wrong X-Fabric-Version -> clean 400 refusal"

    (protocol doc sec 3 item 5; sec 1: "a MISSING header is 400 fail-closed ...
    unknown major = 400 FABRIC_VERSION_UNSUPPORTED", house flat error envelope).
    """
    # arm 1 — the plugin always sends the header, so the gate passes
    with AcceptanceFabric(records=[_record()]) as stub:
        provider = _provider(tmp_path, _profile_yaml(stub.url), client=_wire(stub))
        provider.initialize("sess-g-ok", session_tags=_tags())
        assert _applied(provider), "a correct version header mounts normally"
        for record in stub.requests:
            if record["path"].startswith("/api/fabric/"):
                assert record["headers"]["x-fabric-version"] == "1"

    # the gate itself: a MISSING header is the doc's flat 400 refusal
    with AcceptanceFabric() as stub:
        request = urllib.request.Request(
            stub.url + MOUNTS_PATH,
            data=json.dumps({"session_id": "s", "mounts": []}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "x-api-key": DUMMY_KEY},
        )
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(request, timeout=5)
        assert excinfo.value.code == 400
        envelope = json.loads(excinfo.value.read())
        assert isinstance(envelope["error"], str) and envelope["error"]
        assert envelope["code"] == "FABRIC_VERSION_MISSING"

    # arm 2 — WRONG major: typed refusal at the client, degradation in the
    # provider, and never a raise out of initialize()
    with AcceptanceFabric(records=[_record()], required_version="2") as stub:
        yaml_text = _profile_yaml(stub.url)
        client = _wire(stub)

        with pytest.raises(FabricRefused) as excinfo:
            client.apply_mounts("sess-g-bad", 0, mounts=[{"uri": L2_URI}])
        assert excinfo.value.status == 400
        assert excinfo.value.code == "FABRIC_VERSION_UNSUPPORTED"
        assert stub.count(MOUNTS_PATH) == 1, "a 400 refusal is not retried"

        provider = _provider(tmp_path, yaml_text, client=client)
        provider.initialize("sess-g-bad", session_tags=_tags())  # must not raise
        assert "400" in provider.degraded_reason
        assert "FABRIC_VERSION_UNSUPPORTED" in provider.degraded_reason
        assert _applied(provider) == []
        assert provider.prefetch("q") == "", "deterministic-only turn"
        assert stub.count(MOUNTS_PATH) == 2
        assert stub.count(RECEIPTS_PATH) == 0


# ---------------------------------------------------------------------------
# (h) backend down -> no activation flap, deterministic-only turn
# ---------------------------------------------------------------------------


def test_battery_h_backend_down_no_activation_flap_deterministic_only(tmp_path):
    """Item (h): "backend down -> no activation flap, deterministic-only turn"

    (protocol doc sec 3 item 5; sec 1: "Plugin retries x3 with jitter, then
    degrades to deterministic-only for the turn"; sec 3 item 3: a
    configured-but-unreachable backend is a NORMAL state).
    """
    # arm 1 — nothing is listening: bounded retries, then a deterministic turn
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    dead_port = probe.getsockname()[1]
    probe.close()

    sleeps: list = []
    attempts: list = []
    client = FabricHttpClient(
        base_url=f"http://127.0.0.1:{dead_port}", api_key=DUMMY_KEY
    )
    real_urlopen = client._urlopen

    def counting_urlopen(request, timeout=None):
        attempts.append(request)
        return real_urlopen(request, timeout=timeout)

    client._urlopen = counting_urlopen
    client._sleep = sleeps.append

    provider = _provider(
        tmp_path,
        _profile_yaml(f"http://127.0.0.1:{dead_port}"),
        client=client,
    )
    assert provider.is_available() is True  # availability is a LOCAL check

    provider.initialize("sess-h", session_tags=_tags())  # must not raise
    assert provider.is_available() is True, "no activation flap on backend loss"
    assert _applied(provider) == []
    assert all(m.status == "unapplied" for m in provider.mount_entries)
    assert "network error" in provider.degraded_reason
    assert len(attempts) == 3 and len(sleeps) == 2, "retries x3, then degrade"
    assert provider.prefetch("q") == "", "deterministic-only turn"

    # the system base is stable across a re-initialize (no flap, no churn)
    base = provider.system_prompt_block()
    assert base
    provider.initialize("sess-h2", session_tags=_tags())
    assert provider.system_prompt_block() == base

    # the status surface reports the outage
    status = json.loads(provider.handle_tool_call("fabric_status", {}))
    assert status["degraded_reason"] == provider.degraded_reason
    assert status["scoped"] is True

    # arm 2 — mounts land but the receipt leg is down: the gap is recorded,
    # never raised, and the surfaces report it
    with AcceptanceFabric(records=[_record()]) as stub:
        stub.receipts_response = lambda rec: (
            503,
            {"error": "busy", "code": "SERIALIZER_LOCKED"},
        )
        provider = _provider(
            tmp_path / "receipt-leg", _profile_yaml(stub.url), client=_wire(stub)
        )
        provider.initialize("sess-h3", session_tags=_tags())  # must not raise

        assert [m.status for m in provider.mount_entries] == ["applied", "applied"]
        assert provider.stats()["receipt_gaps"] == 1, "the receipt gap is recorded"
        assert "503" in provider.degraded_reason
        assert stub.count(RECEIPTS_PATH) == 3, "bounded retries, no storm"
        status = json.loads(provider.handle_tool_call("fabric_status", {}))
        assert status["degraded_reason"] == provider.degraded_reason
        # the turn still delivers what it legitimately mounted
        assert provider.prefetch("q")
