"""aws-assist-ui's MCP client: the tutor's read-only tool calls against the in-cluster tools server
(docs/aws-assist-companion.md, piece 5).

`call_tool` speaks MCP over streamable HTTP, runs one call and returns the first result item's JSON text as a dict.
Every failure - no server, a timeout, empty or non-JSON content - is `ToolUnavailable`, which the tutor treats as "no
tools" and answers without evidence.
"""
from __future__ import annotations

import asyncio
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

TOOLS = {"describe_node", "pod_logs", "cost_report"}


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
            return json.loads(result.content[0].text)


def call_tool(url: str, name: str, args: dict, timeout: int = 60, request_id: str | None = None) -> dict:
    try:
        return asyncio.run(asyncio.wait_for(_call_tool(url, name, args, request_id=request_id), timeout=timeout))
    except Exception as exc:
        raise ToolUnavailable(str(exc)) from exc
