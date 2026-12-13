"""AWS assist companion, piece 5: the tutor's tool plan, evidence and tool citations, with a fake model and a fake
toolbox. No network."""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))

import mcptools  # noqa: E402
import tutor  # noqa: E402


class Chunk:
    def __init__(self, chunk_id="c1", source="notes.md", text="notes"):
        self.chunk_id, self.source, self.text = chunk_id, source, text


class FakeLLM:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.bodies = []

    def __call__(self, body):
        self.bodies.append(body)
        return self.responses.pop(0)


class RecordingToolbox:
    def __init__(self, results=None):
        self.calls = []
        self.results = results or {}

    def __call__(self, name, args):
        self.calls.append((name, args))
        return self.results.get(name, {"ok": True})


def _response(payload) -> dict:
    content = payload if isinstance(payload, str) else json.dumps(payload)
    return {"choices": [{"message": {"content": content}}], "usage": {"total_tokens": 1}}


def _answer(**overrides) -> dict:
    payload = {"schema_version": "1", "services": ["EKS"], "summary": "ok", "key_concepts": ["pods", "nodes"],
               "in_this_cluster": [], "citations": [{"chunk_id": "c1", "source": "notes.md"}],
               "confidence": "medium"}
    payload.update(overrides)
    return payload


def _plan(*calls) -> dict:
    return {"calls": [{"tool": tool, "args": args} for tool, args in calls]}


def _evidence(body) -> str:
    for message in body["messages"]:
        if message["role"] == "system" and message["content"].startswith("Tool evidence:\n"):
            return message["content"]
    raise AssertionError("the answer call carried no tool evidence")


GRAPH = {"graphs": []}
CHUNK = Chunk()
TOOL_CITATION = {"chunk_id": "", "source": "pod_logs", "tool": "pod_logs"}


def _ask(llm, toolbox=None):
    return tutor.ask(question="what is this?", mode="learn", history=[], chunks=[CHUNK], graph=GRAPH, llm=llm,
                     toolbox=toolbox)


# Phase 2: the tool plan, the evidence and tool citations.

def test_ask_without_toolbox_makes_one_llm_call():
    llm = FakeLLM(_response(_answer()))
    answer, _ = _ask(llm)
    assert answer.summary == "ok"
    assert len(llm.bodies) == 1
    assert tutor.TOOL_PLAN_PROMPT not in json.dumps(llm.bodies[0]["messages"])


def test_ask_caps_tool_plan_to_first_three_calls():
    plan = _plan(("pod_logs", {"pod": "a"}), ("cost_report", {}), ("describe_node", {"node_id": "i-1"}),
                 ("pod_logs", {"pod": "b"}))
    llm = FakeLLM(_response(plan), _response(_answer(citations=[TOOL_CITATION])))
    toolbox = RecordingToolbox()
    _ask(llm, toolbox)
    assert toolbox.calls == [("pod_logs", {"pod": "a"}), ("cost_report", {}), ("describe_node", {"node_id": "i-1"})]


def test_ask_skips_unknown_tool_name():
    llm = FakeLLM(_response(_plan(("delete_pod", {"pod": "a"}), ("pod_logs", {"pod": "b"}))),
                  _response(_answer(citations=[TOOL_CITATION])))
    toolbox = RecordingToolbox()
    _ask(llm, toolbox)
    assert toolbox.calls == [("pod_logs", {"pod": "b"})]


def test_ask_passes_trimmed_evidence_in_plan_order():
    plan = _plan(("pod_logs", {"pod": "a"}), ("cost_report", {}))
    llm = FakeLLM(_response(plan), _response(_answer(citations=[TOOL_CITATION])))
    toolbox = RecordingToolbox({"pod_logs": {"log": "a"}, "cost_report": {"blob": "x" * 5000}})
    _ask(llm, toolbox)
    evidence = _evidence(llm.bodies[1])
    small = tutor._evidence_text({"log": "a"})
    large = tutor._evidence_text({"blob": "x" * 5000})
    assert small in evidence
    assert large in evidence
    assert evidence.index(small) < evidence.index(large)
    assert len(large) == 4000


def test_ask_turns_tool_exception_into_error_evidence():
    def toolbox(name, args):
        raise ValueError("boom")

    llm = FakeLLM(_response(_plan(("pod_logs", {"pod": "a"}))), _response(_answer(citations=[TOOL_CITATION])))
    answer, _ = _ask(llm, toolbox)
    assert answer.summary == "ok"
    assert tutor._evidence_text({"error": "boom"}) in _evidence(llm.bodies[1])


def test_ask_falls_back_when_toolbox_raises_tool_unavailable():
    def toolbox(name, args):
        raise mcptools.ToolUnavailable("down")

    llm = FakeLLM(_response(_plan(("pod_logs", {"pod": "a"}))), _response(_answer()))
    answer, _ = _ask(llm, toolbox)
    assert answer.summary == "ok"
    assert all(not message["content"].startswith("Tool evidence:")
               for message in llm.bodies[1]["messages"] if message["role"] == "system")


def test_validate_accepts_citations_for_executed_tools():
    content = _answer(citations=[{"chunk_id": "", "source": "pod_logs", "tool": "pod_logs"},
                                 {"chunk_id": "", "source": "cost_report", "tool": "cost_report"}])
    answer, errors = tutor._validate(content, [CHUNK], set(), allowed_tools={"pod_logs", "cost_report"})
    assert errors == []
    assert answer is not None


def test_validate_rejects_uncalled_and_unknown_tools():
    content = _answer(citations=[{"chunk_id": "", "source": "describe_node", "tool": "describe_node"},
                                 {"chunk_id": "", "source": "delete_pod", "tool": "delete_pod"}])
    answer, errors = tutor._validate(content, [CHUNK], set(), allowed_tools={"pod_logs"})
    assert answer is None
    assert any("describe_node" in error and "was not called" in error for error in errors)
    assert any("delete_pod" in error and "read-only tools" in error for error in errors)


def test_validate_keeps_chunk_validation_without_tool():
    content = _answer(citations=[{"chunk_id": "missing", "source": "notes.md"}])
    answer, errors = tutor._validate(content, [CHUNK], set(), allowed_tools={"pod_logs"})
    assert answer is None
    assert any("not one of the retrieved chunks" in error for error in errors)


def test_ask_retries_then_raises_for_uncalled_tool_citation():
    uncalled = _answer(citations=[{"chunk_id": "", "source": "describe_node", "tool": "describe_node"}])
    llm = FakeLLM(_response(_plan(("pod_logs", {"pod": "a"}))), _response(uncalled), _response(uncalled))
    with pytest.raises(tutor.TutorInvalid):
        _ask(llm, RecordingToolbox())
    assert len(llm.bodies) == 3
