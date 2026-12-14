"""AWS assist workspace, piece 2 (docs/aws-assist-workspace.md): JSON logs in the tools server and the pod inspector,
and one request id from the UI into the tools server."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


jsonlog = _load("jsonlog_ws2", ROOT / "pod-inspector" / "jsonlog.py")
server_module = _load("aws_assist_tools_server_ws2", ROOT / "aws-assist-tools" / "server.py")


def _tool_records(caplog):
    return [r for r in caplog.records if r.name == "aws-assist-tools" and r.getMessage() == "tool"]


# Phase 1: the shared logger and the tools server's tool lines.

def test_jsonlog_formatter_carries_tool_and_outcome():
    record = logging.LogRecord("svc", logging.INFO, __file__, 1, "hello", (), None)
    record.tool = "describe_node"
    record.outcome = "ok"
    payload = json.loads(jsonlog.JsonFormatter("svc").format(record))
    assert payload["tool"] == "describe_node" and payload["outcome"] == "ok"


def test_tools_server_call_tool_logs_ok_and_returns_super_result(monkeypatch, caplog):
    monkeypatch.setattr(server_module.FastMCP, "call_tool", AsyncMock(return_value={"content": []}))
    caplog.set_level(logging.INFO, logger="aws-assist-tools")
    assert asyncio.run(server_module.server.call_tool("describe_node", {})) == {"content": []}
    [record] = _tool_records(caplog)
    assert (record.tool, record.outcome, record.request_id) == ("describe_node", "ok", None)
    assert isinstance(record.duration_ms, (int, float))


def test_tools_server_call_tool_logs_error_and_reraises(monkeypatch, caplog):
    monkeypatch.setattr(server_module.FastMCP, "call_tool", AsyncMock(side_effect=RuntimeError("boom")))
    caplog.set_level(logging.INFO, logger="aws-assist-tools")
    with pytest.raises(RuntimeError, match="boom"):
        asyncio.run(server_module.server.call_tool("describe_node", {}))
    [record] = _tool_records(caplog)
    assert (record.tool, record.outcome) == ("describe_node", "error")


def test_tools_server_call_tool_logs_request_id_from_context(monkeypatch, caplog):
    context = SimpleNamespace(request_context=SimpleNamespace(request=SimpleNamespace(headers={"x-request-id": "abc"})))
    monkeypatch.setattr(server_module.server, "get_context", lambda: context)
    monkeypatch.setattr(server_module.FastMCP, "call_tool", AsyncMock(return_value={}))
    caplog.set_level(logging.INFO, logger="aws-assist-tools")
    asyncio.run(server_module.server.call_tool("describe_node", {}))
    [record] = _tool_records(caplog)
    assert record.request_id == "abc"


def test_tools_server_main_uses_json_logging_and_uvicorn():
    text = (ROOT / "aws-assist-tools" / "server.py").read_text(encoding="utf-8")
    for part in ('jsonlog.setup("aws-assist-tools")', "uvicorn.run(", "server.streamable_http_app()", 'host="0.0.0.0"',
                 "port=8080", "log_config=None", "access_log=False"):
        assert part in text, part
    assert "server.run(" not in text


def test_tools_server_dockerfile_copies_shared_jsonlog():
    assert "COPY pod-inspector/jsonlog.py /app/jsonlog.py" in (ROOT / "aws-assist-tools" / "Dockerfile").read_text()


# Phase 2: the UI passes its request id to the tools server.

import re  # noqa: E402

mcptools = _load("mcptools_ws2", ROOT / "aws-assist-ui" / "mcptools.py")


class _Stop(Exception):
    pass


def test_mcptools_call_tool_forwards_request_id(monkeypatch):
    seen = []

    async def fake(url, name, args, request_id=None):
        seen.append((url, name, args, request_id))
        return {}

    monkeypatch.setattr(mcptools, "_call_tool", fake)
    assert mcptools.call_tool("http://mcp", "describe_node", {"x": 1}, timeout=5, request_id="abc") == {}
    assert seen == [("http://mcp", "describe_node", {"x": 1}, "abc")]


def _recording_client(monkeypatch):
    calls = []

    class Client:
        async def __aenter__(self):
            raise _Stop()

        async def __aexit__(self, *exc):
            return False

    def fake(*args, **kwargs):
        calls.append((args, kwargs))
        return Client()

    monkeypatch.setattr(mcptools, "streamablehttp_client", fake)
    return calls


def test_mcptools_call_tool_sends_request_id_header(monkeypatch):
    calls = _recording_client(monkeypatch)
    with pytest.raises(_Stop):
        asyncio.run(mcptools._call_tool("http://mcp", "describe_node", {}, request_id="abc"))
    assert calls == [(("http://mcp",), {"headers": {"X-Request-Id": "abc"}})]


def test_mcptools_call_tool_omits_request_id_header_when_none(monkeypatch):
    calls = _recording_client(monkeypatch)
    with pytest.raises(_Stop):
        asyncio.run(mcptools._call_tool("http://mcp", "describe_node", {}, request_id=None))
    assert calls == [(("http://mcp",), {})]


def test_tutor_toolbox_passes_current_request_id_source_check():
    source = (ROOT / "aws-assist-ui" / "app.py").read_text(encoding="utf-8")
    assert re.search(r"mcptools\.call_tool\([^)]*request_id=self\.request_id", source, re.S)
    assert "tutor.ask" in source
