"""AWS assist companion, piece 5: the MCP client. Phase 1 runs a real FastMCP server subprocess on 127.0.0.1 with one
fake tool; no AWS, Kubernetes or external network."""
from __future__ import annotations

import pathlib
import socket
import subprocess
import sys
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))

import mcptools  # noqa: E402

FAKE_SERVER = '''import sys
from mcp.server.fastmcp import FastMCP

port = int(sys.argv[1])
server = FastMCP("fake-tools", host="127.0.0.1", port=port, streamable_http_path="/mcp", json_response=True,
                 stateless_http=True)


@server.tool()
def fake_tool(node_id: str) -> dict:
    """A fake node lookup."""
    return {"node_id": node_id, "ok": True}


server.run(transport="streamable-http")
'''


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _wait_for_port(port: int, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.1)
    raise AssertionError(f"the fake tools server did not listen on 127.0.0.1:{port}")


# Phase 1: the client.

def test_tools_constant_matches_approved_set():
    assert mcptools.TOOLS == {"describe_node", "pod_logs", "cost_report"}


def test_call_tool_returns_first_result_item_json_text(tmp_path):
    port = _free_port()
    script = tmp_path / "fake_server.py"
    script.write_text(FAKE_SERVER)
    process = subprocess.Popen([sys.executable, str(script), str(port)])
    try:
        _wait_for_port(port)
        assert mcptools.call_tool(f"http://127.0.0.1:{port}/mcp", "fake_tool", {"node_id": "i-123"}) == {
            "node_id": "i-123", "ok": True}
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def test_call_tool_raises_tool_unavailable_when_no_server():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with pytest.raises(mcptools.ToolUnavailable):
        mcptools.call_tool(f"http://127.0.0.1:{port}/mcp", "fake_tool", {}, timeout=2)
