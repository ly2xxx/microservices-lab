"""aws-assist-ui's MCP client: the tutor's read-only tool calls against the in-cluster tools server
(docs/aws-assist-companion.md, piece 5).

`call_tool` speaks MCP over streamable HTTP, runs one call and returns the first result item's JSON text as a dict.
`ToolUnavailable` is raised only when the tools server is unreachable (it can't be reached, or the call hits its
timeout); the tutor treats that as "no tools" and answers without evidence. An MCP error result, missing content or
non-JSON text is data, not an exception: `{"error": <its first 200 characters>}` for that one call, so the tutor keeps
the other calls' evidence.
"""
from __future__ import annotations

import asyncio
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

TOOLS = {"describe_node", "pod_logs", "cost_report"}
ERROR_CHARS = 200


class ToolUnavailable(Exception):
    """The tools server did not answer with a usable result."""


async def _call_tool(url: str, name: str, args: dict, request_id: str | None = None) -> dict:
    # The question's request id goes with the call, so the tools server's log line carries it too.
    if request_id is not None:
        client = streamablehttp_client(url, headers={"X-Request-Id": request_id})
    else:
        client = streamablehttp_client(url)
    async with client as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, args)
            return result.model_dump(mode="json")  # the MCP result as a dict: {"content": [...], "isError": ...}


def _result_dict(result: dict) -> dict:
    """An unusable result as data: {"error": <the result's text, first ERROR_CHARS characters>}."""
    content = result.get("content")
    text = ""
    if isinstance(content, list):
        text = "".join(item["text"] for item in content if isinstance(item, dict) and isinstance(item.get("text"), str))
    return {"error": text[:ERROR_CHARS]}


def call_tool(url: str, name: str, args: dict, timeout: int = 60, request_id: str | None = None) -> dict:
    try:
        result = asyncio.run(asyncio.wait_for(_call_tool(url, name, args, request_id=request_id), timeout=timeout))
    except Exception as exc:  # the transport only: no server, a refused connection (an ExceptionGroup) or the timeout
        raise ToolUnavailable(str(exc)) from exc
    if not isinstance(result, dict) or not ("content" in result or "isError" in result):
        return result  # already the tool's data (not an MCP result dict)
    if result.get("isError"):
        return _result_dict(result)
    content = result.get("content")
    if not content or not isinstance(content[0], dict) or not isinstance(content[0].get("text"), str):
        return _result_dict(result)
    try:
        return json.loads(content[0]["text"])
    except ValueError:
        return _result_dict(result)
