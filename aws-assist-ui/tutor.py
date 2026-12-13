"""The AWS assist tutor (docs/aws-assist-tutor.md): asks the model for one `TutorAnswer`, grounded in the retrieved
corpus chunks and this cluster's live graph, and returns it only once it validates.

`ask(question, mode, history, chunks, graph, llm)`: `llm(body) -> dict` sends a chat-completions request body and
returns the parsed response (app.py posts it to LiteLLM). An answer is valid when it parses as `TutorAnswer`, every
citation is one of the retrieved chunks (id and source), and every `in_this_cluster` node is in the graph. An invalid
answer gets one retry with the errors; a second invalid one raises `TutorInvalid`.
"""
from __future__ import annotations

import json
from typing import Callable

from pydantic import ValidationError

from models import TutorAnswer

SYSTEM_PROMPT_VERSION = "aws-assist-tutor-v2"
SYSTEM_PROMPT = (
    f"{SYSTEM_PROMPT_VERSION}: answer as a SAA-C03 tutor. Use only the retrieved chunks and cluster graph. "
    "Return TutorAnswer JSON.\n"
    "You teach junior developers preparing for the AWS Certified Solutions Architect - Associate exam (SAA-C03), "
    "using this lab's own EKS cluster as the example. Rules:\n"
    "- Answer only from the retrieved chunks below; if they do not cover the question, say so in the summary and set "
    "confidence to low.\n"
    "- Every citation is a chunk_id and its source exactly as listed in the retrieved chunks.\n"
    "- in_this_cluster names only node ids that appear in the graph nodes below, and says why each matters; leave it "
    "empty when none is relevant.\n"
    "- exam_domain is the SAA-C03 domain the question belongs to: secure, resilient, performant or cost.\n"
    "- architect_lens maps Well-Architected pillars (operational-excellence, security, reliability, "
    "performance-efficiency, cost-optimization, sustainability) to the trade-off this topic raises for that pillar.\n"
    "- in quiz mode include `check` and `exam_domain`; in learn, explain and compare mode leave both out and use "
    "`architect_lens` only for a pillar the question really raises. In quiz mode check is one exam-style question "
    "with exactly 4 options and the index of the right one."
)
MAX_GRAPH_NODES = 150
HISTORY_TURNS = 6


class TutorInvalid(Exception):
    """The model's answer did not validate twice in a row."""


def _nodes(graph: dict) -> list[dict]:
    return [node for region in graph.get("graphs", []) for node in region.get("nodes", [])]


FOCUS_RULE = ("The learner is looking at this box; ground the answer in it and its links, "
              "and claim nothing about it beyond this record.")


def focus_node(graph: dict, node_id: str | None) -> dict | None:
    """The box the learner opened the conversation from, with every edge touching it in graph order; None without it."""
    if not node_id:
        return None
    nodes = _nodes(graph)
    by_id = {node.get("id"): node for node in nodes if node.get("id")}
    selected = next((node for node in nodes if node.get("id") == node_id), None)
    if selected is None:
        return None
    links = []
    for region in graph.get("graphs", []):
        for edge in region.get("edges", []):
            if edge.get("from") == node_id:
                direction, other_id = "out", edge.get("to")
            elif edge.get("to") == node_id:
                direction, other_id = "in", edge.get("from")
            else:
                continue
            other = by_id.get(other_id)
            if other is None:
                continue
            links.append({"label": edge.get("label"), "direction": direction,
                          "node": {"id": other.get("id"), "kind": other.get("kind"), "label": other.get("label")}})
    return {"id": selected.get("id"), "kind": selected.get("kind"), "label": selected.get("label"),
            "detail": selected.get("detail"), "flags": selected.get("flags", []), "links": links}


def _summary(answer) -> str:
    if isinstance(answer, dict):
        return str(answer.get("summary", ""))
    return str(getattr(answer, "summary", ""))


def _content(response: dict):
    try:
        return response["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None


def _validate(content, chunks: list, node_ids: set) -> tuple[TutorAnswer | None, list[str]]:
    """(answer, []) when valid, else (None, the errors to show the model)."""
    try:
        data = json.loads(content) if isinstance(content, str) else content
        answer = TutorAnswer.model_validate(data)
    except (json.JSONDecodeError, TypeError, ValidationError) as exc:
        return None, [f"not valid TutorAnswer JSON: {exc}".replace("\n", " ")[:2000]]
    sources = {chunk.chunk_id: chunk.source for chunk in chunks}
    errors = []
    for citation in answer.citations:
        if citation.chunk_id not in sources:
            errors.append(f"citation {citation.chunk_id!r} is not one of the retrieved chunks")
        elif citation.source != sources[citation.chunk_id]:
            errors.append(f"citation {citation.chunk_id!r} has source {citation.source!r}, not {sources[citation.chunk_id]!r}")
    for evidence in answer.in_this_cluster:
        if evidence.node_id not in node_ids:
            errors.append(f"in_this_cluster node {evidence.node_id!r} is not in the cluster graph")
    return (answer, []) if not errors else (None, errors)


def ask(question: str, mode: str, history: list, chunks: list, graph: dict,
        llm: Callable[[dict], dict], focus: dict | None = None) -> tuple[TutorAnswer, dict]:
    all_nodes = _nodes(graph)
    node_ids = {node["id"] for node in all_nodes}
    nodes = [{"id": n["id"], "kind": n.get("kind", ""), "label": n.get("label", ""), "flags": n.get("flags", [])}
             for n in all_nodes[:MAX_GRAPH_NODES]]
    retrieved = [{"chunk_id": c.chunk_id, "source": c.source, "text": c.text} for c in chunks]
    system = (SYSTEM_PROMPT + "\nMode: " + mode + "\nRetrieved chunks:\n"
              + json.dumps(retrieved) + "\nGraph nodes:\n" + json.dumps(nodes))
    if focus is not None:
        system += f"\nFocus node: {json.dumps(focus)}\n{FOCUS_RULE}"
    messages = [{"role": "system", "content": system}]
    for turn in list(history)[-HISTORY_TURNS:]:
        messages.append({"role": "user", "content": turn.question})
        messages.append({"role": "assistant", "content": _summary(turn.answer)})
    messages.append({"role": "user", "content": question})
    schema = {"type": "json_schema", "json_schema": {"name": "TutorAnswer", "schema": TutorAnswer.model_json_schema()}}

    body = {"messages": messages, "temperature": 0, "response_format": schema}
    response = llm(body)
    content = _content(response)
    answer, errors = _validate(content, chunks, node_ids)
    if answer is not None:
        return answer, response.get("usage") or {}

    retry = {"messages": messages + [
        {"role": "assistant", "content": content if isinstance(content, str) else json.dumps(content)},
        {"role": "user", "content": "Validation failed:\n" + "\n".join(f"- {error}" for error in errors)},
    ], "temperature": 0, "response_format": schema}
    response = llm(retry)
    answer, _ = _validate(_content(response), chunks, node_ids)
    if answer is None:
        raise TutorInvalid("the tutor's answer did not validate")
    return answer, response.get("usage") or {}
