"""AWS assist companion, piece 3: the aws-assist-tools MCP server. Its tools run against fake backends on
127.0.0.1 that record every request; no AWS, no Kubernetes, no network beyond loopback."""
from __future__ import annotations

import asyncio
import base64
import http.server
import importlib.util
import json
import sys
import threading
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("aws_assist_tools_server", ROOT / "aws-assist-tools" / "server.py")
server_module = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = server_module
_SPEC.loader.exec_module(server_module)


class _Backend:
    """A fake AWS assist UI / pod-inspector on 127.0.0.1: it records each request and replies from `responses`."""

    def __init__(self):
        self.records: list[dict] = []
        self.responses: dict[str, tuple[int, str, bytes]] = {}
        backend = self
        handler = self._handler(backend)
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"

    def respond(self, path: str, status: int = 200, content_type: str = "application/json",
                body: bytes = b"{}") -> None:
        self.responses[path] = (status, content_type, body)

    @staticmethod
    def _handler(backend: "_Backend"):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 - the http.server name
                parsed = urllib.parse.urlsplit(self.path)
                backend.records.append({
                    "method": self.command,
                    "path": parsed.path,
                    "query": dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)),
                    "authorization": self.headers.get("Authorization"),
                })
                status, content_type, body = backend.responses.get(parsed.path, (200, "application/json", b"{}"))
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        return Handler

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


@pytest.fixture
def backend():
    fake = _Backend()
    try:
        yield fake
    finally:
        fake.close()


@pytest.fixture
def env(monkeypatch, backend):
    monkeypatch.setenv("AWS_ASSIST_URL", backend.url)
    monkeypatch.setenv("ASSIST_UI_TOKEN", "assist-token")
    monkeypatch.setenv("POD_INSPECTOR_URL", backend.url)
    monkeypatch.setenv("INSPECTOR_TOKEN", "inspector-token")


def _basic(token: str) -> str:
    return "Basic " + base64.b64encode(f"admin:{token}".encode("utf-8")).decode("ascii")


def _call_json(name: str, args: dict) -> dict:
    result = asyncio.run(server_module.server.call_tool(name, args))
    return json.loads(result[0].text)


GRAPH = {
    "generated": "2026-01-01T00:00:00Z",
    "graphs": [
        {"region": "eu-west-1",
         "nodes": [{"id": "i-1", "kind": "instance", "label": "web", "detail": {}, "flags": []}],
         "edges": [], "errors": []},
        {"region": "us-east-1",
         "nodes": [{"id": "lb-1", "kind": "load_balancer", "label": "lb", "detail": {}, "flags": []}],
         "edges": [], "errors": []},
    ],
}


# Phase 1: the AWS assist UI tools.

def test_cluster_graph_filters_region_and_records_basic_auth(env, backend):
    backend.respond("/api/graph", body=json.dumps(GRAPH).encode("utf-8"))
    result = _call_json("cluster_graph", {"region": "eu-west-1"})
    assert backend.records == [{"method": "GET", "path": "/api/graph", "query": {},
                                "authorization": _basic("assist-token")}]
    assert result["graphs"] == [GRAPH["graphs"][0]]


def test_cluster_graph_without_region_returns_backend_graphs_unchanged(env, backend):
    backend.respond("/api/graph", body=json.dumps(GRAPH).encode("utf-8"))
    result = _call_json("cluster_graph", {})
    assert backend.records[0]["query"] == {}
    assert result == GRAPH


def test_cluster_graph_missing_region_returns_empty_graphs(env, backend):
    backend.respond("/api/graph", body=json.dumps({"graphs": GRAPH["graphs"]}).encode("utf-8"))
    result = _call_json("cluster_graph", {"region": "missing"})
    assert result == {"graphs": []}


def test_search_notes_passes_query_and_k_and_records_basic_auth(env, backend):
    backend.respond("/api/search", body=json.dumps({"chunks": [{"id": "c1"}]}).encode("utf-8"))
    result = _call_json("search_notes", {"query": "vpc", "k": 3})
    assert backend.records == [{"method": "GET", "path": "/api/search", "query": {"q": "vpc", "k": "3"},
                                "authorization": _basic("assist-token")}]
    assert result == {"chunks": [{"id": "c1"}]}


def test_search_notes_defaults_to_k_5(env, backend):
    backend.respond("/api/search", body=json.dumps({"chunks": []}).encode("utf-8"))
    _call_json("search_notes", {"query": "vpc"})
    assert backend.records[0]["query"] == {"q": "vpc", "k": "5"}


def test_search_notes_returns_empty_backend_result_unchanged(env, backend):
    backend.respond("/api/search", body=b"{}")
    assert _call_json("search_notes", {"query": "no-match"}) == {}


def test_node_details_returns_node_and_links_in_graph_order(env, backend):
    graph = {
        "graphs": [{
            "region": "eu-west-1",
            "nodes": [{"id": "i-1", "kind": "instance", "label": "web", "detail": {"type": "t3.micro"},
                       "flags": ["public"]},
                      {"id": "lb-1", "kind": "load_balancer", "label": "lb", "detail": {}, "flags": []}],
            "edges": [{"from": "i-1", "to": "lb-1", "label": "serves"},
                      {"from": "lb-1", "to": "i-1", "label": "targets"}],
            "errors": [],
        }],
    }
    backend.respond("/api/graph", body=json.dumps(graph).encode("utf-8"))
    result = _call_json("node_details", {"node_id": "i-1"})
    assert backend.records == [{"method": "GET", "path": "/api/graph", "query": {},
                                "authorization": _basic("assist-token")}]
    assert result["id"] == "i-1"
    assert result["kind"] == "instance"
    assert result["label"] == "web"
    assert result["detail"] == {"type": "t3.micro"}
    assert result["flags"] == ["public"]
    assert [link["label"] for link in result["links"]] == ["serves", "targets"]
    for link in result["links"]:
        assert set(link) == {"label", "direction", "node"}
        assert set(link["node"]) == {"id", "kind", "label"}
        assert link["direction"] in {"in", "out"}


def test_node_details_unknown_id_returns_error(env, backend):
    backend.respond("/api/graph", body=json.dumps(GRAPH).encode("utf-8"))
    assert _call_json("node_details", {"node_id": "missing"}) == {"error": "unknown node"}


@pytest.mark.parametrize("name,args", [("cluster_graph", {}), ("search_notes", {"query": "vpc"}),
                                       ("node_details", {"node_id": "i-1"})])
def test_assist_ui_tools_require_token_without_leaking_it(env, backend, monkeypatch, name, args):
    monkeypatch.delenv("ASSIST_UI_TOKEN")
    tool = {"cluster_graph": server_module.cluster_graph, "search_notes": server_module.search_notes,
            "node_details": server_module.node_details}[name]
    with pytest.raises(RuntimeError, match="ASSIST_UI_TOKEN") as raised:
        tool(**args)
    assert backend.records == []
    assert "assist-token" not in str(raised.value)


def test_assist_ui_backend_401_is_runtime_error_without_token(env, backend):
    backend.respond("/api/graph", status=401, content_type="application/json",
                    body=json.dumps({"error": "unauthorized"}).encode("utf-8"))
    with pytest.raises(RuntimeError) as raised:
        server_module.cluster_graph()
    assert str(raised.value) == "401: unauthorized"
    assert "assist-token" not in str(raised.value)


def test_assist_ui_tools_only_make_get_requests(env, backend):
    backend.respond("/api/graph", body=json.dumps(GRAPH).encode("utf-8"))
    server_module.cluster_graph()
    server_module.search_notes(query="vpc")
    server_module.node_details("missing")
    assert backend.records
    assert all(record["method"] == "GET" for record in backend.records)
