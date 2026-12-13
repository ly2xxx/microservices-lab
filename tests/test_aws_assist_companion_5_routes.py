"""AWS assist companion, piece 5: the question route hands the tutor a toolbox. The real app handler runs on 127.0.0.1
with a MemoryStore and a fixed graph; `app.tutor.ask` is replaced by a fake teacher, so no LiteLLM, MCP server, AWS or
Kubernetes is involved."""
from __future__ import annotations

import base64
import contextlib
import http.server
import importlib.util
import json
import pathlib
import sys
import threading
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))
_SPEC = importlib.util.spec_from_file_location("aws_assist_ui_app_routes5", ROOT / "aws-assist-ui" / "app.py")
app = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = app
_SPEC.loader.exec_module(app)

import store as store_module  # noqa: E402
from models import Citation, TutorAnswer  # noqa: E402

GRAPH = {"graphs": [{"region": "eu-west-1",
                     "nodes": [{"id": "i-1", "kind": "instance", "label": "web", "detail": {}, "flags": []}],
                     "edges": [], "errors": []}]}

ANSWER = TutorAnswer(schema_version="1", services=["EKS"], summary="ok", key_concepts=["pods", "nodes"],
                     in_this_cluster=[], citations=[Citation(chunk_id="c1", source="notes.md")],
                     confidence="medium")


class FakeTeacher:
    def __init__(self):
        self.focuses = []
        self.toolboxes = []
        self.requests = []

    def __call__(self, question, mode, history, chunks, graph, llm, focus=None, toolbox=None):
        self.focuses.append(focus)
        self.toolboxes.append(toolbox)
        self.requests.append({"focus": focus, "tools": [], "question": question})
        return ANSWER, {}


@contextlib.contextmanager
def call(store, settings):
    handler = app.make_handler(settings, "<html></html>", collect=lambda: GRAPH, store=store)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}", store
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _basic(user: str, token: str) -> str:
    return "Basic " + base64.b64encode(f"{user}:{token}".encode("utf-8")).decode("ascii")


def _ask(base: str, conversation, user: str, token: str, question: str = "What is this?"):
    request = urllib.request.Request(
        f"{base}/api/conversations/{conversation.id}/messages",
        data=json.dumps({"question": question}).encode("utf-8"), method="POST",
        headers={"Authorization": _basic(user, token), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


@pytest.fixture
def teacher(monkeypatch):
    fake = FakeTeacher()
    monkeypatch.setattr(app.tutor, "ask", fake)
    return fake


# Phase 3: the route's toolbox.

def test_route_question_hands_a_toolbox_when_assist_tools_url_is_set(teacher):
    settings = app.load_settings({"ASSIST_UI_TOKEN": "tok", "ASSIST_TOOLS_URL": "http://127.0.0.1:9/mcp"})
    with call(store_module.MemoryStore(), settings) as (base, store):
        learner, token = store.create_learner("alice")
        conversation = store.create_conversation(learner.id, "learn", "Title")
        status, body = _ask(base, conversation, "alice", token)
    assert status == 201, body
    assert len(teacher.toolboxes) == 1
    assert callable(teacher.toolboxes[0])
    assert teacher.focuses == [None]
    assert teacher.requests and teacher.requests[0]["tools"] == []


def test_route_question_without_assist_tools_url_keeps_toolbox_none(teacher):
    settings = app.load_settings({"ASSIST_UI_TOKEN": "tok"})
    with call(store_module.MemoryStore(), settings) as (base, store):
        learner, token = store.create_learner("alice")
        conversation = store.create_conversation(learner.id, "learn", "Title")
        status, body = _ask(base, conversation, "alice", token)
    assert status == 201, body
    assert teacher.toolboxes == [None]
    assert teacher.requests and teacher.requests[0]["focus"] is None


def test_quiz_conversation_never_gets_a_toolbox(teacher):
    settings = app.load_settings({"ASSIST_UI_TOKEN": "tok", "ASSIST_TOOLS_URL": "http://127.0.0.1:9/mcp"})
    with call(store_module.MemoryStore(), settings) as (base, store):
        learner, token = store.create_learner("alice")
        conversation = store.create_conversation(learner.id, "quiz", "Quiz", node_id="i-1")
        status, body = _ask(base, conversation, "alice", token)
    assert status == 201, body
    assert teacher.toolboxes == [None]
    assert teacher.focuses[0]["id"] == "i-1"
