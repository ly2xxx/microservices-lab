"""AWS assist tutor, piece 3: the learner routes (conversations, questions) and search, with a MemoryStore, a temporary
corpus and a fake LiteLLM (app._litellm_post replaced). Offline: the server runs on 127.0.0.1.
"""
from __future__ import annotations

import base64
import importlib.util
import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("aws_assist_ui_app_tutor", ROOT / "aws-assist-ui" / "app.py")
app = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = app
_SPEC.loader.exec_module(app)

from models import TutorAnswer  # noqa: E402
from store import MemoryStore  # noqa: E402

ADMIN = ("any", "admin-secret")
NOTE = "# VPC Networking\n\nDomain: secure\n\n## VPC and Subnets\n\nA VPC has subnets in each availability zone.\n"
GRAPH = {"graphs": [{"region": "eu-west-1", "nodes": [{"id": "i:i-123", "kind": "instance", "label": "node", "flags": []}],
                     "edges": [], "errors": []}]}
CHUNK_ID = "aws-assist-ui/notes/vpc-networking.md#vpc-and-subnets"


def _answer(chunk_id=CHUNK_ID) -> dict:
    return {"schema_version": "1", "services": ["Amazon VPC"], "summary": "Subnets live in one AZ.",
            "key_concepts": ["subnet", "availability zone"], "in_this_cluster": [{"node_id": "i:i-123", "why": "A node."}],
            "architect_lens": {"reliability": "Use two AZs."}, "exam_domain": "resilient", "common_traps": [],
            "citations": [{"chunk_id": chunk_id, "source": "aws-assist-ui/notes/vpc-networking.md"}], "confidence": "high"}


class FakeLiteLLM:
    def __init__(self, answer=None):
        self.answer, self.calls = answer or _answer(), []

    def __call__(self, settings, learner_name, body):
        self.calls.append((learner_name, body))
        return {"choices": [{"message": {"content": json.dumps(self.answer)}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50}}


def _call(url, method="GET", auth=None, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if auth is not None:
        request.add_header("Authorization", "Basic " + base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode())
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode())


@pytest.fixture
def corpus_dir(tmp_path, monkeypatch):
    root = tmp_path / "corpus"
    note = root / "aws-assist-ui" / "notes" / "vpc-networking.md"
    note.parent.mkdir(parents=True)
    note.write_text(NOTE)
    monkeypatch.setattr(app, "APP_CORPUS", root)
    return root


@pytest.fixture
def server(corpus_dir):
    started = []

    def start(store=None, settings=None):
        settings = settings or app.Settings(port=0, token="admin-secret", regions=["eu-west-1"],
                                            litellm_url="http://litellm", litellm_api_key="key",
                                            tutor_model="summary", tutor_daily_limit=50)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(settings, "<html></html>", lambda: GRAPH, store=store))
        httpd.access_log = []
        thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        started.append((httpd, thread))
        return f"http://127.0.0.1:{httpd.server_address[1]}"

    yield start
    for httpd, thread in started:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


@pytest.fixture
def fake_llm(monkeypatch):
    fake = FakeLiteLLM()
    monkeypatch.setattr(app, "_litellm_post", fake)
    return fake


def _learner(store, name="alice"):
    _, token = store.create_learner(name)
    return (name, token)


def test_corpus_root_prefers_app_corpus_and_falls_back_to_repo_root(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "APP_CORPUS", tmp_path)
    assert app._corpus_root() == tmp_path
    monkeypatch.setattr(app, "APP_CORPUS", tmp_path / "missing")
    assert app._corpus_root() == ROOT


def test_load_settings_reads_tutor_settings():
    settings = app.load_settings({"LITELLM_URL": "http://l:4000", "LITELLM_API_KEY": "k", "TUTOR_MODEL": "m",
                                  "TUTOR_DAILY_LIMIT": "7"})
    assert (settings.litellm_url, settings.litellm_api_key, settings.tutor_model, settings.tutor_daily_limit) == (
        "http://l:4000", "k", "m", 7)
    defaults = app.load_settings({})
    assert (defaults.litellm_url, defaults.tutor_model, defaults.tutor_daily_limit) == ("", "summary", 50)


def test_create_list_get_conversation_and_messages_oldest_first(server, fake_llm):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    status, conversation = _call(f"{base}/api/conversations", "POST", alice, {"mode": "learn", "title": "VPC"})
    assert status == 201 and conversation["mode"] == "learn" and conversation["title"] == "VPC"
    assert _call(f"{base}/api/conversations", auth=alice) == (200, [conversation])
    url = f"{base}/api/conversations/{conversation['id']}"
    for question in ("What is a subnet?", "And an availability zone?"):
        status, body = _call(f"{url}/messages", "POST", alice, {"question": question})
        assert status == 201, body
        message = body["message"]
        assert message["answer"] == TutorAnswer.model_validate(_answer()).model_dump(mode="json")
        assert message["schema_version"] == 1 and message["model"] == "summary"
        assert (message["prompt_tokens"], message["completion_tokens"]) == (100, 50)
    status, body = _call(url, auth=alice)
    assert status == 200 and body["conversation"] == conversation
    assert [m["question"] for m in body["messages"]] == ["What is a subnet?", "And an availability zone?"]
    assert [name for name, _ in fake_llm.calls] == ["alice", "alice"]
    second_body = fake_llm.calls[1][1]
    assert "What is a subnet?" in [m["content"] for m in second_body["messages"]]  # history goes along
    assert CHUNK_ID in second_body["messages"][0]["content"]


def test_other_learners_conversation_returns_404_and_admin_403(server, fake_llm):
    store = MemoryStore()
    base, alice, bob = server(store), _learner(store, "alice"), _learner(store, "bob")
    _, conversation = _call(f"{base}/api/conversations", "POST", alice, {"mode": "quiz"})
    url = f"{base}/api/conversations/{conversation['id']}"
    assert _call(url, auth=bob)[0] == 404
    assert _call(f"{url}/messages", "POST", bob, {"question": "q"})[0] == 404
    assert _call(f"{base}/api/conversations/00000000-0000-0000-0000-000000000000", auth=alice)[0] == 404
    assert _call(f"{base}/api/conversations", auth=bob) == (200, [])
    for method, path, body in (("POST", "/api/conversations", {"mode": "learn"}),
                               ("POST", f"/api/conversations/{conversation['id']}/messages", {"question": "q"})):
        assert _call(f"{base}{path}", method, ADMIN, body)[0] == 403, path
    # The admin's reads are view-as (docs/aws-assist-accounts.md, piece 2): they need ?learner=<name>.
    for path in ("/api/conversations", f"/api/conversations/{conversation['id']}"):
        assert _call(f"{base}{path}", "GET", ADMIN) == (400, {"error": "learner is required"}), path
    assert _call(f"{base}/api/conversations")[0] == 401
    assert fake_llm.calls == []


def test_missing_store_returns_503(server):
    base = server(store=None)
    for method, path in (("POST", "/api/conversations"), ("GET", "/api/conversations"),
                         ("GET", "/api/conversations/00000000-0000-0000-0000-000000000000"),
                         ("POST", "/api/conversations/00000000-0000-0000-0000-000000000000/messages")):
        assert _call(f"{base}{path}", method, ("alice", "x"), {} if method == "POST" else None)[0] == 503, path


def test_create_conversation_validates_mode_and_title(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    assert _call(f"{base}/api/conversations", "POST", alice, {"mode": "chat"})[0] == 400
    assert _call(f"{base}/api/conversations", "POST", alice, {"mode": 1})[0] == 400
    assert _call(f"{base}/api/conversations", "POST", alice, {"mode": "learn", "title": 5})[0] == 400
    status, conversation = _call(f"{base}/api/conversations", "POST", alice, {"mode": "explain", "node_id": "i:i-123"})
    assert status == 201 and conversation["title"] == "" and conversation["node_id"] == "i:i-123"


def test_question_length_validation_returns_400_and_stores_nothing(server, fake_llm):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    _, conversation = _call(f"{base}/api/conversations", "POST", alice, {"mode": "learn"})
    url = f"{base}/api/conversations/{conversation['id']}/messages"
    for bad in ("", "x" * 2001, "   ", 7, None):
        assert _call(url, "POST", alice, {"question": bad})[0] == 400, bad
    assert store._messages == [] and fake_llm.calls == []


def test_daily_limit_returns_429_without_llm(server, fake_llm, monkeypatch):
    store = MemoryStore()
    settings = app.Settings(port=0, token="admin-secret", regions=["eu-west-1"], litellm_url="http://litellm",
                            tutor_daily_limit=1)
    base, alice = server(store, settings), _learner(store)
    _, conversation = _call(f"{base}/api/conversations", "POST", alice, {"mode": "learn"})
    monkeypatch.setattr(store, "questions_today", lambda learner_id: 1)
    assert _call(f"{base}/api/conversations/{conversation['id']}/messages", "POST", alice, {"question": "q"})[0] == 429
    assert fake_llm.calls == [] and store._messages == []


def test_unreachable_llm_returns_502_and_stores_nothing(server, monkeypatch):
    def unreachable(settings, learner_name, body):
        raise app.TutorUnavailable("down")

    monkeypatch.setattr(app, "_litellm_post", unreachable)
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    _, conversation = _call(f"{base}/api/conversations", "POST", alice, {"mode": "learn"})
    assert _call(f"{base}/api/conversations/{conversation['id']}/messages", "POST", alice, {"question": "q"}) == (
        502, {"error": "the tutor is unavailable"})
    assert store._messages == []


def test_litellm_post_without_url_is_unavailable():
    with pytest.raises(app.TutorUnavailable):
        app._litellm_post(app.Settings(port=0, token="", regions=["eu-west-1"]), "alice", {"messages": []})


def test_invalid_tutor_answer_returns_502_specific_error(server, monkeypatch):
    fake = FakeLiteLLM(_answer(chunk_id="invented#chunk"))
    monkeypatch.setattr(app, "_litellm_post", fake)
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    _, conversation = _call(f"{base}/api/conversations", "POST", alice, {"mode": "learn"})
    assert _call(f"{base}/api/conversations/{conversation['id']}/messages", "POST", alice, {"question": "subnet?"}) == (
        502, {"error": "the tutor's answer did not validate"})
    assert len(fake.calls) == 2 and store._messages == []


def test_search_works_for_learner_and_admin(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    for auth in (alice, ADMIN):
        status, body = _call(f"{base}/api/search?q=vpc+subnets", auth=auth)
        assert status == 200 and body["results"][0]["chunk_id"] == CHUNK_ID
    assert _call(f"{base}/api/search?q=%21%21", auth=alice) == (200, {"results": []})
    assert _call(f"{base}/api/search?q=vpc&k=x", auth=alice)[0] == 400
    assert _call(f"{base}/api/search?q=vpc")[0] == 401


def test_malformed_conversation_id_returns_404(server, fake_llm):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    for bad in ("-" * 36, "0" * 36, "0123456789abcdef-" * 2 + "01"):  # 36 chars the route accepts, not UUIDs
        assert _call(f"{base}/api/conversations/{bad}", auth=alice)[0] in (404,), bad
        assert _call(f"{base}/api/conversations/{bad}/messages", "POST", alice, {"question": "q"})[0] in (404,), bad
    assert fake_llm.calls == []


def test_search_caps_k_at_twenty(server, monkeypatch):
    seen = []
    monkeypatch.setattr(app.corpus, "search", lambda chunks, q, k=6: seen.append(k) or [])
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    for asked, used in (("50", 20), ("3", 3), ("-1", 0)):
        assert _call(f"{base}/api/search?q=vpc&k={asked}", auth=alice) == (200, {"results": []})
        assert seen[-1] == used


# ---------------------------------------------------------------- piece 4: quiz answers and progress

def _quiz_message(store, learner_name="alice", check=True, domain="secure", service="s3"):
    learner = store.learner_by_name(learner_name)
    conversation = store.create_conversation(learner.id, "quiz", "Q")
    answer = {"exam_domain": domain, "services": [service],
              "check": {"question": "Q?", "options": ["a", "b", "c", "d"], "answer_index": 1, "explanation": "because"}
              if check else None}
    return store.add_message(learner.id, conversation.id, "q", answer, 1, "summary", 0, 0, 0)


def test_quiz_route_success_returns_check_and_records_progress(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    message = _quiz_message(store)
    assert _call(f"{base}/api/messages/{message.id}/quiz", "POST", alice, {"choice": 1}) == (
        200, {"correct": True, "answer_index": 1, "explanation": "because"})
    learner = store.learner_by_name("alice")
    assert store.progress(learner.id) == [{"domain": "secure", "service": "s3", "quiz_correct": 1, "quiz_total": 1}]
    second = _quiz_message(store)
    assert _call(f"{base}/api/messages/{second.id}/quiz", "POST", alice, {"choice": 1})[0] == 200
    assert store.progress(learner.id)[0]["quiz_total"] == 2  # adds up across questions


def test_quiz_route_wrong_choice_records_total_only(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    message = _quiz_message(store)
    status, body = _call(f"{base}/api/messages/{message.id}/quiz", "POST", alice, {"choice": 0})
    assert status == 200 and body["correct"] is False
    assert store.progress(store.learner_by_name("alice").id)[0] == {
        "domain": "secure", "service": "s3", "quiz_correct": 0, "quiz_total": 1}


def test_quiz_route_404_other_learner_and_no_check(server):
    store = MemoryStore()
    base, _, bob = server(store), _learner(store, "alice"), _learner(store, "bob")
    message = _quiz_message(store, "alice")
    assert _call(f"{base}/api/messages/{message.id}/quiz", "POST", bob, {"choice": 1})[0] == 404
    assert store.get_message(store.learner_by_name("alice").id, message.id).quiz_choice is None
    assert _call(f"{base}/api/messages/999999/quiz", "POST", bob, {"choice": 1})[0] == 404


def test_quiz_route_404_when_own_message_has_no_check(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    message = _quiz_message(store, check=False)
    assert _call(f"{base}/api/messages/{message.id}/quiz", "POST", alice, {"choice": 1})[0] == 404
    assert store.get_message(store.learner_by_name("alice").id, message.id).quiz_choice is None


def test_quiz_route_409_when_already_answered(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    message = _quiz_message(store)
    assert _call(f"{base}/api/messages/{message.id}/quiz", "POST", alice, {"choice": 1})[0] == 200
    assert _call(f"{base}/api/messages/{message.id}/quiz", "POST", alice, {"choice": 2})[0] == 409
    assert store.progress(store.learner_by_name("alice").id)[0]["quiz_total"] == 1


def test_quiz_route_400_bad_choice(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    message = _quiz_message(store)
    for body in ({}, {"choice": "1"}, {"choice": -1}, {"choice": 4}, {"choice": True}, {"choice": 1.0}):
        assert _call(f"{base}/api/messages/{message.id}/quiz", "POST", alice, body)[0] == 400, body
    assert store.get_message(store.learner_by_name("alice").id, message.id).quiz_choice is None


def test_quiz_route_403_admin_and_401_no_login(server):
    store = MemoryStore()
    base, _ = server(store), _learner(store)
    message = _quiz_message(store)
    assert _call(f"{base}/api/messages/{message.id}/quiz", "POST", ADMIN, {"choice": 1})[0] == 403
    assert _call(f"{base}/api/messages/{message.id}/quiz", "POST", None, {"choice": 1})[0] == 401


def test_progress_route_returns_four_domains_in_order(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    learner = store.learner_by_name("alice")
    store.record_quiz(learner.id, "secure", "iam", 2, 3)
    store.record_quiz(learner.id, "secure", "s3", 1, 1)
    store.record_quiz(learner.id, "cost", "ec2", 0, 2)
    _quiz_message(store, domain="secure")
    _quiz_message(store, domain="performant")
    _quiz_message(store, domain="performant")
    assert _call(f"{base}/api/progress", auth=alice) == (200, {"domains": [
        {"domain": "secure", "weight": 30, "quiz_correct": 3, "quiz_total": 4, "topics_seen": 1},
        {"domain": "resilient", "weight": 26, "quiz_correct": 0, "quiz_total": 0, "topics_seen": 0},
        {"domain": "performant", "weight": 24, "quiz_correct": 0, "quiz_total": 0, "topics_seen": 2},
        {"domain": "cost", "weight": 20, "quiz_correct": 0, "quiz_total": 2, "topics_seen": 0}]})


def test_progress_route_empty_learner_zeros(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    status, body = _call(f"{base}/api/progress", auth=alice)
    assert status == 200 and [d["domain"] for d in body["domains"]] == ["secure", "resilient", "performant", "cost"]
    assert all(d["quiz_correct"] == d["quiz_total"] == d["topics_seen"] == 0 for d in body["domains"])


def test_progress_route_admin_named_learner_and_404_unknown(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    store.record_quiz(store.learner_by_name("alice").id, "cost", "ec2", 1, 1)
    assert _call(f"{base}/api/progress?learner=alice", auth=ADMIN) == _call(f"{base}/api/progress", auth=alice)
    assert _call(f"{base}/api/progress?learner=nobody", auth=ADMIN)[0] == 404
    assert _call(f"{base}/api/progress", auth=ADMIN)[0] == 400
    assert _call(f"{base}/api/progress")[0] == 401
    store.disable_learner("alice")
    assert _call(f"{base}/api/progress?learner=alice", auth=ADMIN)[0] == 200  # a disabled learner's progress still shows


def test_quiz_route_404_before_storing_when_the_answer_lacks_domain_or_services(server):
    store = MemoryStore()
    base, alice = server(store), _learner(store)
    learner = store.learner_by_name("alice")
    conversation = store.create_conversation(learner.id, "quiz", "Q")
    check = {"question": "Q?", "options": ["a", "b", "c", "d"], "answer_index": 1, "explanation": "E"}
    for answer in ({"check": check, "services": ["s3"]}, {"check": check, "exam_domain": "secure"},
                   {"check": check, "exam_domain": "secure", "services": []}, {"check": {"question": "no index"},
                                                                             "exam_domain": "secure", "services": ["s3"]}):
        message = store.add_message(learner.id, conversation.id, "q", answer, 1, "summary", 0, 0, 0)
        assert _call(f"{base}/api/messages/{message.id}/quiz", "POST", alice, {"choice": 1})[0] == 404, answer
        assert store.get_message(learner.id, message.id).quiz_choice is None  # nothing stored, so a retry is not 409
