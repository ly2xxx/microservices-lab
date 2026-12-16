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
