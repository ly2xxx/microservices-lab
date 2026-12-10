"""AWS assist tutor, piece 3: tutor.ask builds the request, validates the answer against the retrieved chunks and the
graph, retries once with the errors, then gives up. The model is a fake callable; offline.
"""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))

from corpus import Chunk  # noqa: E402
from models import TutorAnswer  # noqa: E402
from tutor import TutorInvalid, ask  # noqa: E402

CHUNK = Chunk("c1", "aws-assist-ui/notes/vpc-networking.md", "VPC text")


def _graph(n=151):
    nodes = [{"id": "i-123", "kind": "instance", "label": "node-a", "flags": []}]
    nodes += [{"id": f"n{i}", "kind": "volume", "label": f"v{i}"} for i in range(1, n - 1)]
    nodes += [{"id": "n-last", "kind": "volume", "label": "last"}]
    return {"graphs": [{"region": "eu-west-1", "nodes": nodes, "edges": [], "errors": []}]}


def _answer(chunk_id="c1", node_id="i-123", source="aws-assist-ui/notes/vpc-networking.md") -> dict:
    return {"schema_version": "1", "services": ["Amazon VPC"], "summary": "Subnets live in one AZ.",
            "key_concepts": ["subnet", "route table"], "in_this_cluster": [{"node_id": node_id, "why": "It is a node."}],
            "architect_lens": {"reliability": "Spread subnets across AZs."}, "exam_domain": "resilient",
            "common_traps": ["A subnet cannot span AZs."], "citations": [{"chunk_id": chunk_id, "source": source}],
            "confidence": "high"}


def _response(answer, usage=None):
    return {"choices": [{"message": {"content": json.dumps(answer) if isinstance(answer, dict) else answer}}],
            "usage": usage or {"prompt_tokens": 11, "completion_tokens": 22}}


class FakeLLM:
    def __init__(self, *responses):
        self.responses, self.bodies = list(responses), []

    def __call__(self, body):
        self.bodies.append(body)
        return self.responses.pop(0)


def test_ask_builds_body_and_returns_valid_answer():
    history = [types.SimpleNamespace(question=f"question {i}", answer={"summary": f"summary {i}"}) for i in range(8)]
    llm = FakeLLM(_response(_answer(), {"prompt_tokens": 5, "completion_tokens": 7}))
    answer, usage = ask("What is a subnet?", "learn", history, [CHUNK], _graph(), llm)
    assert len(llm.bodies) == 1
    body = llm.bodies[0]
    assert body["temperature"] == 0
    assert body["response_format"] == {"type": "json_schema", "json_schema": {"name": "TutorAnswer",
                                                                              "schema": TutorAnswer.model_json_schema()}}
    system = body["messages"][0]
    assert system["role"] == "system" and "aws-assist-tutor-v1" in system["content"] and "c1" in system["content"]
    assert "Mode: learn" in system["content"]
    contents = [m["content"] for m in body["messages"][1:]]
    assert [c for c in contents if c.startswith("question ")] == [f"question {i}" for i in range(2, 8)]  # the last six
    assert "summary 7" in contents and "summary 1" not in contents
    assert contents[-1] == "What is a subnet?"
    assert '"i-123"' in system["content"] and "n-last" not in system["content"]  # at most 150 nodes in the prompt
    assert answer == TutorAnswer.model_validate(_answer()) and usage == {"prompt_tokens": 5, "completion_tokens": 7}


def test_ask_accepts_a_node_beyond_the_prompt_cap():
    llm = FakeLLM(_response(_answer(node_id="n-last")))
    answer, _ = ask("q", "learn", [], [CHUNK], _graph(), llm)
    assert answer.in_this_cluster[0].node_id == "n-last"  # validated against the whole graph


def test_ask_retries_once_with_validation_errors():
    llm = FakeLLM(_response(_answer(chunk_id="made-up#chunk")), _response(_answer(), {"prompt_tokens": 1, "completion_tokens": 2}))
    answer, usage = ask("q", "quiz", [], [CHUNK], _graph(), llm)
    assert len(llm.bodies) == 2
    retry = llm.bodies[1]["messages"]
    assert retry[-1]["role"] == "user" and retry[-1]["content"].startswith("Validation failed")
    assert "made-up#chunk" in retry[-1]["content"] and retry[-2]["role"] == "assistant"
    assert answer.citations[0].chunk_id == "c1" and usage == {"prompt_tokens": 1, "completion_tokens": 2}


@pytest.mark.parametrize("bad", [
    _answer(chunk_id="nope"), _answer(source="docs/other.md"), _answer(node_id="i-unknown"),
    {"summary": "missing everything"}, "not json at all",
])
def test_ask_raises_tutor_invalid_after_two_invalid_answers(bad):
    llm = FakeLLM(_response(bad), _response(bad))
    with pytest.raises(TutorInvalid):
        ask("q", "learn", [], [CHUNK], _graph(), llm)
    assert len(llm.bodies) == 2


def test_ask_handles_a_response_without_choices():
    llm = FakeLLM({"error": "x"}, {"error": "y"})
    with pytest.raises(TutorInvalid):
        ask("q", "learn", [], [CHUNK], {"graphs": []}, llm)
