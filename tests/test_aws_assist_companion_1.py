"""AWS assist companion, piece 1: the selected diagram box reaches the answer (the focus record, the focused system
prompt, and the route that seeds retrieval from the box). The model and the corpus are fakes; offline.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))

from corpus import Chunk  # noqa: E402
from store import MemoryStore  # noqa: E402
from test_aws_assist_ui_tutor_routes import CHUNK_ID, GRAPH, _call, app, corpus_dir, server  # noqa: E402
from test_aws_assist_ui_tutor_routes import _answer as _route_answer  # noqa: E402
from tutor import SYSTEM_PROMPT_VERSION, ask, focus_node  # noqa: E402

import tutor  # noqa: E402  (the module app.py calls; the focus keyword is recorded on it)

RULE = ("The learner is looking at this box; ground the answer in it and its links, "
        "and claim nothing about it beyond this record.")
CHUNK = Chunk("c1", "aws-assist-ui/notes/vpc-networking.md", "VPC text")
FOCUS_GRAPH = {"graphs": [
    {"region": "eu-west-1", "errors": [],
     "nodes": [{"id": "i-a", "kind": "instance", "label": "A", "detail": "A detail", "flags": ["warning"]},
               {"id": "lb-b", "kind": "load_balancer", "label": "B", "detail": {}, "flags": []},
               {"id": "svc-c", "kind": "k8s_service", "label": "C", "detail": {}, "flags": []}],
     "edges": [{"from": "i-a", "to": "lb-b", "label": "routes to"},
               {"from": "svc-c", "to": "i-a", "label": "calls"}]},
    {"region": "us-east-1", "errors": [],
     "nodes": [{"id": "vol-d", "kind": "volume", "label": "D", "detail": {}, "flags": []},
               {"id": "eip-e", "kind": "eip", "label": "E", "detail": {}, "flags": []}],
     "edges": [{"from": "i-a", "to": "vol-d", "label": "attached"},
               {"from": "eip-e", "to": "i-a", "label": "maps"}]}]}


def _chat_response(answer):
    return {"choices": [{"message": {"content": json.dumps(answer)}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 2}}


class FakeLLM:
    def __init__(self, *responses):
        self.responses, self.bodies = list(responses), []

    def __call__(self, body):
        self.bodies.append(body)
        return self.responses.pop(0)


def _answer() -> dict:
    return {"schema_version": "1", "services": ["Amazon VPC"], "summary": "Ground the answer in the box.",
            "key_concepts": ["instance", "load balancer"],
            "in_this_cluster": [{"node_id": "i-a", "why": "It is the selected box."}],
            "architect_lens": {"operational-excellence": "Name it.", "security": "Scope it.",
                               "reliability": "Spread two AZs.", "performance-efficiency": "Right size it.",
                               "cost-optimization": "Stop it when idle.", "sustainability": "Use fewer boxes."},
            "exam_domain": "resilient", "common_traps": ["A box is one resource."],
            "citations": [{"chunk_id": "c1", "source": "aws-assist-ui/notes/vpc-networking.md"}],
            "confidence": "high"}


def test_focus_node_returns_node_and_links_in_graph_order():
    assert focus_node(FOCUS_GRAPH, "i-a") == {
        "id": "i-a", "kind": "instance", "label": "A", "detail": "A detail", "flags": ["warning"],
        "links": [
            {"label": "routes to", "direction": "out",
             "node": {"id": "lb-b", "kind": "load_balancer", "label": "B"}},
            {"label": "calls", "direction": "in",
             "node": {"id": "svc-c", "kind": "k8s_service", "label": "C"}},
            {"label": "attached", "direction": "out",
             "node": {"id": "vol-d", "kind": "volume", "label": "D"}},
            {"label": "maps", "direction": "in",
             "node": {"id": "eip-e", "kind": "eip", "label": "E"}},
        ]}


@pytest.mark.parametrize("node_id", [None, "", "missing"])
def test_focus_node_returns_none_for_missing_empty_or_unknown_id(node_id):
    assert focus_node(FOCUS_GRAPH, node_id) is None
    assert focus_node({"graphs": []}, "i-a") is None


def test_ask_focus_adds_focus_line_rule_and_v2():
    focus = focus_node(FOCUS_GRAPH, "i-a")
    llm = FakeLLM(_chat_response(_answer()))
    ask("What is this?", "learn", [], [CHUNK], FOCUS_GRAPH, llm, focus=focus)
    system = llm.bodies[0]["messages"][0]["content"]
    assert SYSTEM_PROMPT_VERSION == "aws-assist-tutor-v2"
    assert "aws-assist-tutor-v2" in system
    assert f"Focus node: {json.dumps(focus)}" in system
    assert RULE in system


def test_ask_without_focus_omits_focus_line_but_uses_v2():
    llm = FakeLLM(_chat_response(_answer()))
    ask("What is this?", "learn", [], [CHUNK], FOCUS_GRAPH, llm, focus=None)
    system = llm.bodies[0]["messages"][0]["content"]
    assert "Focus node:" not in system
    assert "aws-assist-tutor-v2" in system


# ---------------------------------------------------------------- the route (phase 2)


def _record(monkeypatch):
    """The retrieval queries, the focus each ask received, the LiteLLM bodies the route sent, and each ask's toolbox."""
    queries, focuses, bodies, toolboxes = [], [], [], []
    citation = _route_answer()["citations"][0]

    def search(chunks, query, k=6):
        queries.append(query)
        return [{"chunk_id": CHUNK_ID, "source": citation["source"], "text": "chunk", "score": 1.0}]

    def post(settings, learner_name, body):
        bodies.append(body)
        return {"choices": [{"message": {"content": json.dumps(_route_answer())}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 2}}

    real_ask = tutor.ask

    def recording_ask(question, mode, history, chunks, graph, llm, focus=None, toolbox=None):
        focuses.append(focus)
        toolboxes.append(toolbox)
        return real_ask(question, mode, history, chunks, graph, llm, focus=focus, toolbox=toolbox)

    monkeypatch.setattr(app.corpus, "search", search)
    monkeypatch.setattr(app, "_litellm_post", post)
    monkeypatch.setattr(app.tutor, "ask", recording_ask)
    return queries, focuses, bodies, toolboxes


def _ask_route(base, conversation, token, question="What is this?"):
    return _call(f"{base}/api/conversations/{conversation.id}/messages", "POST", ("alice", token),
                 {"question": question})


def test_route_question_with_node_id_uses_focus_for_query_and_tutor(monkeypatch, server):
    store = MemoryStore()
    learner, token = store.create_learner("alice")
    node = GRAPH["graphs"][0]["nodes"][0]
    conversation = store.create_conversation(learner.id, "learn", "Focus title", node_id=node["id"])
    queries, focuses, bodies, toolboxes = _record(monkeypatch)
    status, body = _ask_route(server(store=store), conversation, token)
    assert status == 201, body  # the route's own status for a created message (the plan said 200)
    assert queries == [f"{conversation.title} {node['label']} {node['kind']} What is this?"]
    assert focuses == [tutor.focus_node(GRAPH, node["id"])]
    assert toolboxes == [None]  # no ASSIST_TOOLS_URL in this test's settings
    system = bodies[0]["messages"][0]["content"]
    assert "Focus node:" in system and node["id"] in system and "aws-assist-tutor-v2" in system


@pytest.mark.parametrize("node_id", [None, "missing"])
def test_route_question_without_matching_node_id_keeps_old_query_and_no_focus(monkeypatch, server, node_id):
    store = MemoryStore()
    learner, token = store.create_learner("alice")
    conversation = store.create_conversation(learner.id, "learn", "Plain title", node_id=node_id)
    queries, focuses, bodies, toolboxes = _record(monkeypatch)
    status, body = _ask_route(server(store=store), conversation, token)
    assert status == 201, body
    assert queries == [f"{conversation.title} What is this?"]
    assert focuses == [None]
    system = bodies[0]["messages"][0]["content"]
    assert "Focus node:" not in system and "aws-assist-tutor-v2" in system
