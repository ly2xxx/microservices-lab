"""aws-assist-tools: this cluster's read-only answers over MCP, so a tutor or an IDE can ask one server
(docs/aws-assist-companion.md, piece 3).

It calls the AWS assist UI (cluster graph, notes) as the admin with AWS assist UI's token, and pod-inspector
(logs, cost audit) with its own token, over standard-library HTTP. It never writes to Kubernetes, AWS or the
history store.

    ASSIST_UI_TOKEN=... INSPECTOR_TOKEN=... python3 aws-assist-tools/server.py
"""
from __future__ import annotations

import base64
import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import cast

import uvicorn
from mcp.server.fastmcp import FastMCP

try:  # the image copies it to /app/jsonlog.py; from the repository it is the pod inspector's
    import jsonlog
except ImportError:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pod-inspector"))
    import jsonlog

LOGGER = logging.getLogger("aws-assist-tools")

AWS_ASSIST_URL_DEFAULT = "http://aws-assist-ui.aws-assist.svc.cluster.local"
POD_INSPECTOR_URL_DEFAULT = "http://pod-inspector.pod-inspector.svc.cluster.local"
TIMEOUT = 60  # seconds per backend call

class _LoggingFastMCP(FastMCP):
    """FastMCP that logs one JSON line per tool call: the tool, its duration, the outcome and the caller's
    X-Request-Id (the AWS assist UI sends the id of the question that asked), never the arguments."""

    def _request_id(self) -> str | None:
        try:  # outside a request get_context() works but its request_context property raises ValueError
            context = self.get_context()
            request_context = getattr(context, "request_context", None)
        except Exception:  # noqa: BLE001
            return None
        request = getattr(request_context, "request", None)
        if request is None:
            return None
        return request.headers.get("x-request-id")

    async def call_tool(self, name: str, arguments: dict):
        started = time.perf_counter()
        request_id = self._request_id()
        try:
            result = await super().call_tool(name, arguments)
        except Exception:
            LOGGER.info("tool", extra={"tool": name, "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                                       "outcome": "error", "request_id": request_id})
            raise
        LOGGER.info("tool", extra={"tool": name, "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                                   "outcome": "ok", "request_id": request_id})
        return result


server = _LoggingFastMCP(
    "aws-assist-tools",
    host="0.0.0.0",
    port=8080,
    streamable_http_path="/mcp",
    stateless_http=True,
    json_response=True,
)


def _required(name: str) -> str:
    """A required environment variable's value. Names the variable, never a value."""
    value = os.environ.get(name)
    if value:
        return value
    raise RuntimeError(f"{name} is not set")


def _base_url(name: str, default: str) -> str:
    return os.environ.get(name, default).rstrip("/")


def _basic_auth(token: str) -> str:
    return "Basic " + base64.b64encode(f"admin:{token}".encode("utf-8")).decode("ascii")


def _redact(message: str, token: str) -> str:
    return message.replace(token, "***") if token else message


def _http_error_message(exc: urllib.error.HTTPError, token: str) -> str:
    """The backend's own error text: its JSON `error`, else its body, else the status reason."""
    raw = exc.read()
    message = ""
    if raw:
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = None
        if isinstance(payload, dict) and isinstance(payload.get("error"), str):
            message = payload["error"]
        else:
            message = raw.decode("utf-8", "replace").strip()
    if not message:
        message = str(exc.reason)
    return _redact(message, token)


def _request(path: str, *, base_url: str, token: str, params: dict | None = None,
             want_json: bool = True) -> dict | str:
    """One read-only GET with HTTP Basic auth. Errors are `"<status>: <error>"` and never carry the token."""
    url = base_url + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"Authorization": _basic_auth(token)}, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read()
            charset = response.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{exc.code}: {_http_error_message(exc, token)}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(_redact(f"cannot reach {base_url}: {exc.reason}", token)) from None
    text = raw.decode(charset)
    return json.loads(text) if want_json else text


def _assist_json(path: str, params: dict | None = None) -> dict:
    token = _required("ASSIST_UI_TOKEN")
    base_url = _base_url("AWS_ASSIST_URL", AWS_ASSIST_URL_DEFAULT)
    return cast(dict, _request(path, base_url=base_url, token=token, params=params, want_json=True))


def _inspector_json(path: str, params: dict | None = None) -> dict:
    token = _required("INSPECTOR_TOKEN")
    base_url = _base_url("POD_INSPECTOR_URL", POD_INSPECTOR_URL_DEFAULT)
    return cast(dict, _request(path, base_url=base_url, token=token, params=params, want_json=True))


def _inspector_text(path: str, params: dict | None = None) -> str:
    token = _required("INSPECTOR_TOKEN")
    base_url = _base_url("POD_INSPECTOR_URL", POD_INSPECTOR_URL_DEFAULT)
    return cast(str, _request(path, base_url=base_url, token=token, params=params, want_json=False))


def _node_ref(node: dict) -> dict:
    return {"id": node["id"], "kind": node["kind"], "label": node["label"]}


@server.tool()
def cluster_graph(region: str | None = None) -> dict:
    """The cluster's AWS resources and the edges between them. Pass region to keep only that region's graph."""
    data = _assist_json("/api/graph")
    if region is None:
        return data
    return {**data, "graphs": [graph for graph in data.get("graphs", []) if graph.get("region") == region]}


@server.tool()
def search_notes(query: str, k: int = 5) -> dict:
    """Search the tutor's notes (curated SAA-C03 sections and the repository's docs): the best k sections,
    best first."""
    return _assist_json("/api/search", {"q": query, "k": k})


@server.tool()
def node_details(node_id: str) -> dict:
    """One resource by its graph id, with the links that touch it in graph order. Answers
    {"error": "unknown node"} when no graph holds that id."""
    data = _assist_json("/api/graph")
    graphs = data.get("graphs", [])
    by_id = {}
    for graph in graphs:
        for node in graph.get("nodes", []):
            by_id.setdefault(node.get("id"), node)
    node = by_id.get(node_id)
    if node is None:
        return {"error": "unknown node"}
    links = []
    for graph in graphs:
        for edge in graph.get("edges", []):
            if edge.get("from") == node_id:
                other = by_id.get(edge.get("to"))
                if other is not None:
                    links.append({"label": edge.get("label"), "direction": "out", "node": _node_ref(other)})
            if edge.get("to") == node_id:
                other = by_id.get(edge.get("from"))
                if other is not None:
                    links.append({"label": edge.get("label"), "direction": "in", "node": _node_ref(other)})
    return {"id": node.get("id"), "kind": node.get("kind"), "label": node.get("label"),
            "detail": node.get("detail", {}), "flags": node.get("flags", []), "links": links}


@server.tool()
def pod_logs(namespace: str, pod: str, container: str, tail: int = 200) -> str:
    """The log of one container of one pod, newest lines last. tail is a line count from 1 to 5000 (default 200)."""
    if not 1 <= tail <= 5000:
        raise ValueError("tail must be between 1 and 5000")
    return _inspector_text("/api/logs", {"namespace": namespace, "pod": pod, "container": container, "tail": tail})


@server.tool()
def cost_report(refresh: bool = False) -> dict:
    """The AWS cost audit report. Pass refresh=True to run the audit again instead of using the hour-old copy."""
    if refresh:
        return _inspector_json("/api/audit", {"refresh": "1"})
    return _inspector_json("/api/audit")


if __name__ == "__main__":
    jsonlog.setup("aws-assist-tools")
    # uvicorn's own log config writes plain lines, and its access line carries the client address and the query.
    uvicorn.run(
        server.streamable_http_app(),
        host="0.0.0.0",
        port=8080,
        log_config=None,
        access_log=False,
    )
