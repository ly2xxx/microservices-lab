"""AWS assist front-end piece 3: the tutor and its store hold up (docs/aws-assist-frontend.md#piece-3)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))
import app  # noqa: E402,F401
import graph  # noqa: E402,F401
import mcptools  # noqa: E402
import store  # noqa: E402,F401
import tutor  # noqa: E402


# ---------------------------------------------------------------- phase 1: tool plans and MCP results

def test_parse_tool_plan_returns_empty_for_non_json(monkeypatch):
    monkeypatch.setattr(tutor, "_content", lambda response: "not json")
    plan = tutor._parse_tool_plan({})
    assert isinstance(plan, tutor.ToolPlan)
    assert plan.calls == []


def test_parse_tool_plan_returns_empty_for_calls_not_list(monkeypatch):
    monkeypatch.setattr(tutor, "_content", lambda response: '{"calls": {}}')
    assert tutor._parse_tool_plan({}).calls == []


@pytest.mark.parametrize("error", [ConnectionError("down"), TimeoutError("slow")])
def test_call_tool_raises_tool_unavailable_on_unreachable_or_timeout(monkeypatch, error):
    async def fake(url, name, args, request_id=None):
        raise error

    monkeypatch.setattr(mcptools, "_call_tool", fake)
    with pytest.raises(mcptools.ToolUnavailable):
        mcptools.call_tool("http://x", "tool", {})


@pytest.mark.parametrize("result, expected", [
    ({"isError": True, "content": [{"type": "text", "text": "x" * 250}]}, {"error": "x" * 200}),
    ({"content": []}, {"error": ""}),
    ({"content": [{"type": "text", "text": "not json"}]}, {"error": "not json"}),
])
def test_call_tool_returns_error_dict_for_error_results(monkeypatch, result, expected):
    async def fake(url, name, args, request_id=None):
        return result

    monkeypatch.setattr(mcptools, "_call_tool", fake)
    answer = mcptools.call_tool("http://x", "tool", {})  # no ToolUnavailable
    assert answer == expected
    assert len(answer["error"]) <= 200


def test_call_tool_returns_the_json_of_a_good_result(monkeypatch):
    async def fake(url, name, args, request_id=None):
        return {"isError": False, "content": [{"type": "text", "text": '{"node": "i-1"}'}]}

    monkeypatch.setattr(mcptools, "_call_tool", fake)
    assert mcptools.call_tool("http://x", "tool", {}) == {"node": "i-1"}


def test_execute_tool_plan_keeps_valid_evidence_when_one_call_errors():
    plan = tutor.ToolPlan(calls=[tutor.ToolPlanCall(tool="describe_node", args={}),
                                 tutor.ToolPlanCall(tool="pod_logs", args={})])

    def toolbox(name, args):
        return {"value": 1} if name == "describe_node" else {"error": "boom"}

    evidence, executed, unreachable = tutor._execute_tool_plan(plan, toolbox)
    assert unreachable is False
    assert executed == {"describe_node", "pod_logs"}
    assert len(evidence) == 2
    text = json.dumps(evidence)
    assert "value" in text and "boom" in text


def test_mcptools_docstring_documents_error_handling():
    doc = mcptools.__doc__ or ""
    for word in ("ToolUnavailable", "unreachable", "timeout", "error"):
        assert word in doc, word


# ---------------------------------------------------------------- phase 2: the ask lock and atomic quiz results

import threading  # noqa: E402
import time  # noqa: E402
import types  # noqa: E402
from contextlib import contextmanager  # noqa: E402


def _quiz_row(s, learner_id, domain="ec2", service="instances"):
    return s._progress[(learner_id, domain, service)]


def test_memory_add_quiz_result_new_and_existing_rows():
    s = store.MemoryStore()
    alice, _ = s.create_learner("alice")
    s.add_quiz_result(alice.id, "ec2", "instances", False)
    assert len(s.progress(alice.id)) == 1
    row = _quiz_row(s, alice.id)
    assert (row["quiz_total"], row["quiz_correct"]) == (1, 0)
    assert row["last_seen"] is not None
    s.add_quiz_result(alice.id, "ec2", "instances", True)
    s.add_quiz_result(alice.id, "ec2", "instances", True)
    row = _quiz_row(s, alice.id)
    assert (row["quiz_total"], row["quiz_correct"]) == (3, 2)
    bob, _ = s.create_learner("bob")
    s.add_quiz_result(bob.id, "ec2", "instances", True)
    row = _quiz_row(s, bob.id)
    assert (row["quiz_total"], row["quiz_correct"]) == (1, 1)


def test_memory_add_quiz_result_concurrent():
    s = store.MemoryStore()
    alice, _ = s.create_learner("alice")
    barrier = threading.Barrier(20)

    def answer(correct):
        barrier.wait()
        s.add_quiz_result(alice.id, "ec2", "instances", correct)

    threads = [threading.Thread(target=answer, args=(n < 10,)) for n in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    row = _quiz_row(s, alice.id)
    assert (row["quiz_total"], row["quiz_correct"]) == (20, 10)


def test_postgres_add_quiz_result_uses_atomic_upsert():
    calls = []

    class FakeCursor:
        def execute(self, sql, params=None):
            calls.append((sql, params))

    @contextmanager
    def fake_tx():
        yield FakeCursor()

    pg = object.__new__(store.PostgresStore)
    pg._tx = lambda learner_id, admin: fake_tx()
    pg.add_quiz_result(1, "d", "s", True)
    pg.add_quiz_result(1, "d", "s", False)
    assert [params for _, params in calls] == [(1, "d", "s", 1), (1, "d", "s", 0)]
    for sql, _ in calls:
        assert "ON CONFLICT (learner_id, domain, service)" in sql
        assert "quiz_total = progress.quiz_total + 1" in sql
        assert "quiz_correct = progress.quiz_correct + EXCLUDED.quiz_correct" in sql
        assert "last_seen = now()" in sql


def test_quiz_path_uses_add_quiz_result_only():
    text = (ROOT / "aws-assist-ui" / "app.py").read_text(encoding="utf-8")
    assert "add_quiz_result" in text
    assert "record_quiz" not in text


def test_ask_lock_is_per_learner_and_serializes():
    Handler = app.make_handler(types.SimpleNamespace(token="t"), "<html>", collect=lambda: {"graphs": []}, store=None)
    assert Handler._learner_lock(1) is Handler._learner_lock(1)
    assert Handler._learner_lock(1) is not Handler._learner_lock(2)
    state = {"count": 0, "inside": 0, "overlap": False}

    def work():
        with Handler._learner_lock(1):
            state["inside"] += 1
            state["overlap"] = state["overlap"] or state["inside"] > 1
            time.sleep(0.02)
            state["count"] += 1
            state["inside"] -= 1

    threads = [threading.Thread(target=work) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert state["count"] == 2
    assert state["overlap"] is False


def test_ask_delegates_to_ask_locked_under_lock():
    text = (ROOT / "aws-assist-ui" / "app.py").read_text(encoding="utf-8")
    assert "_ask_locked(learner, conversation, question)" in text
    assert "with lock:" in text
    assert "_learner_lock(learner.id)" in text


# ---------------------------------------------------------------- phase 3: the tutor's graph and missing interfaces

import xml.etree.ElementTree as ET  # noqa: E402

from graph import AwsError  # noqa: E402

GOOD = {"graphs": [{"id": "good"}]}
NEW = {"graphs": [{"id": "new"}]}


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(app.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(app.time, "time", lambda: now[0])
    return now


class Collector:
    """collect() for make_handler: returns or raises what `behaviour` says, counting calls."""

    def __init__(self, behaviour):
        self.behaviour, self.calls = behaviour, 0

    def __call__(self):
        self.calls += 1
        if isinstance(self.behaviour, Exception):
            raise self.behaviour
        return self.behaviour() if callable(self.behaviour) else self.behaviour


def _handler(collect):
    return app.make_handler(types.SimpleNamespace(token="t"), "<html>", collect=collect, store=None)


def test_get_graph_returns_cached_graph_without_collect(clock):
    collect = Collector(GOOD)
    Handler = _handler(collect)
    assert Handler.get_graph() == GOOD
    assert Handler.get_graph() == GOOD
    assert collect.calls == 1


def test_get_graph_failed_collect_returns_empty_until_retry_window(clock):
    collect = Collector(RuntimeError("boom"))
    Handler = _handler(collect)
    assert Handler.get_graph() == {"graphs": []}
    clock[0] += 1
    assert Handler.get_graph() == {"graphs": []}
    assert collect.calls == 1
    clock[0] += 31
    collect.behaviour = NEW
    assert Handler.get_graph() == NEW
    assert collect.calls == 2


def test_get_graph_failed_collect_returns_last_good_until_retry_window(clock):
    collect = Collector(GOOD)
    Handler = _handler(collect)
    assert Handler.get_graph() == GOOD
    clock[0] += 10**9
    collect.behaviour = RuntimeError("boom")
    assert Handler.get_graph() == GOOD
    assert collect.calls == 2
    clock[0] += 1
    assert Handler.get_graph() == GOOD
    assert collect.calls == 2  # failed_at remembered: no retry inside the window
    clock[0] += 31
    collect.behaviour = NEW
    assert Handler.get_graph() == NEW
    assert collect.calls == 3


def test_get_graph_does_not_block_when_collect_lock_held(clock):
    collect = Collector(GOOD)
    Handler = _handler(collect)
    assert Handler.get_graph() == GOOD
    clock[0] += 10**9
    started, release = threading.Event(), threading.Event()

    def slow():
        started.set()
        release.wait(5)
        return NEW

    collect.behaviour = slow
    results = []
    thread = threading.Thread(target=lambda: results.append(Handler.get_graph()))
    thread.start()
    assert started.wait(5)
    assert Handler.get_graph() == GOOD
    assert collect.calls == 2  # no second collect started
    release.set()
    thread.join(5)
    assert not thread.is_alive()
    assert results == [NEW]


# _query_ec2_pages returns parsed EC2 XML roots; addresses carry "network_interface_id".
EC2 = ' xmlns="http://ec2.amazonaws.com/doc/2016-11-15/"'
NOT_FOUND = "InvalidNetworkInterfaceID.NotFound"


def _root(*enis):
    items = "".join(f"<item><networkInterfaceId>{eni}</networkInterfaceId><description>ELB net/lb/1</description></item>"
                    for eni in enis)
    return ET.fromstring(f"<DescribeNetworkInterfacesResponse{EC2}><networkInterfaceSet>{items}</networkInterfaceSet>"
                         "</DescribeNetworkInterfacesResponse>")


def _fake_pages(monkeypatch, answers):
    """answers: tuple(ids) -> list of ids to return, or an AwsError to raise. Returns the recorded id lists."""
    requested = []

    def fake(client, region, action, extra=None):
        assert action == "DescribeNetworkInterfaces"
        ids = tuple(v for _, v in sorted((extra or {}).items()))
        requested.append(list(ids))
        answer = answers[ids]
        if isinstance(answer, Exception):
            raise answer
        return [_root(*answer)]

    monkeypatch.setattr(graph, "_query_ec2_pages", fake)
    return requested


def _addresses(*enis):
    return [{"network_interface_id": eni} for eni in enis]


def _recording_guarded(monkeypatch):
    markers = []
    real = graph._guarded

    def fake(errors, step, fetch):
        markers.append(step)
        return real(errors, step, fetch)

    monkeypatch.setattr(graph, "_guarded", fake)
    return markers


def test_fetch_network_interfaces_retries_missing_ids_one_by_one(monkeypatch):
    requested = _fake_pages(monkeypatch, {
        ("eni-1", "eni-missing"): AwsError(400, NOT_FOUND, "The networkInterface ID 'eni-missing' does not exist"),
        ("eni-1",): ["eni-1"],
        ("eni-missing",): AwsError(400, NOT_FOUND, "The networkInterface ID 'eni-missing' does not exist"),
    })
    errors = []
    found = graph._fetch_network_interfaces(None, "eu-west-1", _addresses("eni-1", "eni-missing"), errors)
    assert "eni-1" in found and "eni-missing" not in found
    assert requested[0] == ["eni-1", "eni-missing"]
    assert errors == []


def test_fetch_network_interfaces_sends_other_per_id_errors_to_guarded(monkeypatch):
    _fake_pages(monkeypatch, {
        ("eni-1", "eni-bad"): AwsError(400, NOT_FOUND, "missing"),
        ("eni-1",): ["eni-1"],
        ("eni-bad",): AwsError(403, "UnauthorizedOperation", "no"),
    })
    markers = _recording_guarded(monkeypatch)
    errors = []
    found = graph._fetch_network_interfaces(None, "eu-west-1", _addresses("eni-1", "eni-bad"), errors)
    assert len(markers) == 1
    assert "eni-1" in found and "eni-bad" not in found
    assert [e["step"] for e in errors] == ["DescribeNetworkInterfaces"]


def test_fetch_network_interfaces_sends_other_batch_errors_to_guarded(monkeypatch):
    requested = _fake_pages(monkeypatch, {("eni-1", "eni-2"): AwsError(403, "UnauthorizedOperation", "no")})
    markers = _recording_guarded(monkeypatch)
    errors = []
    found = graph._fetch_network_interfaces(None, "eu-west-1", _addresses("eni-1", "eni-2"), errors)
    assert len(requested) == 1  # no per-id retry
    assert len(markers) == 1
    assert found == {}
    assert len(errors) == 1


# ---------------------------------------------------------------- phase 4: memory and the Postgres account role

import re  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402


def test_deploy_memory_requests_and_limits():
    text = (ROOT / "aws-assist-ui" / "deploy" / "aws-assist-ui.yaml").read_text(encoding="utf-8")
    match = re.search(r"resources:\n(\s+)requests:\n((?:\1  .*\n)+)\1limits:\n((?:\1  .*\n)+)", text)
    assert match, "resources block"
    requests, limits = match.group(2), match.group(3)
    assert "memory: 96Mi" in requests and "cpu: 25m" in requests
    assert "memory: 256Mi" in limits
    assert "cpu:" not in limits


CREATED = datetime(2024, 1, 1, tzinfo=timezone.utc)


def _pg(rows):
    """A PostgresStore whose cursor's fetchone() answers `rows` in order (dict rows, as dict_row gives)."""
    queue = list(rows)

    class FakeCursor:
        def execute(self, sql, params=None):
            pass

        def fetchone(self):
            return queue.pop(0) if queue else None

    @contextmanager
    def fake_tx():
        yield FakeCursor()

    pg = object.__new__(store.PostgresStore)
    pg._tx = lambda learner_id, admin: fake_tx()
    return pg


def _account(role):
    return {"id": 1, "name": "alice", "disabled": False, "created_at": CREATED, "role": role}


@pytest.mark.parametrize("role", ["admin", "learner"])
def test_postgres_verify_token_returns_role(role):
    pg = _pg([{**_account(role), "token_sha256": store._hash("token")}])
    assert pg.verify_token("alice", "token").role == role


@pytest.mark.parametrize("role", ["admin", "learner"])
def test_postgres_disable_learner_returns_role(role):
    assert _pg([{**_account(role), "disabled": True}]).disable_learner("alice").role == role


@pytest.mark.parametrize("role", ["admin", "learner"])
def test_postgres_reset_token_returns_role(role):
    learner, token = _pg([_account(role)]).reset_token("alice")
    assert learner.role == role and token


@pytest.mark.parametrize("role, admin", [("admin", True), ("learner", False)])
def test_postgres_session_returns_role(role, admin):
    session_row = {"learner_id": 1, "admin": admin, "expires_at": datetime.now(timezone.utc) + timedelta(hours=1)}
    learner, is_admin = _pg([session_row, _account(role)]).session("token")
    assert learner.role == role
    assert is_admin is admin


@pytest.mark.parametrize("call", [lambda pg: pg.verify_token("alice", "token"), lambda pg: pg.disable_learner("alice"),
                                  lambda pg: pg.reset_token("alice"), lambda pg: pg.session("token")],
                         ids=["verify_token", "disable_learner", "reset_token", "session"])
def test_postgres_role_methods_return_none_without_row(call):
    assert call(_pg([])) is None
