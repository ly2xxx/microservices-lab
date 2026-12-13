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
from tutor import SYSTEM_PROMPT_VERSION, ask, focus_node  # noqa: E402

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
