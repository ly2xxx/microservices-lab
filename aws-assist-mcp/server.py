"""aws-assist-mcp: an MCP server that gives an admin's MCP client (Claude Code, Claude Desktop) the AWS assist UI's
API: the cluster graph, the tutor's notes, learners and their progress (docs/aws-assist-tutor.md, piece 6).

It runs on the admin's machine over stdio and talks only to aws-assist-ui, as the admin (HTTP Basic, user "admin",
password AWS_ASSIST_TOKEN). It makes no AWS or Kubernetes calls of its own.

    AWS_ASSIST_URL=http://127.0.0.1:8080 AWS_ASSIST_TOKEN=... python3 aws-assist-mcp/server.py
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from mcp.server.fastmcp import FastMCP

TIMEOUT = 60  # seconds per API call

server = FastMCP("aws-assist")


def _redact(message: str, token: str) -> str:
    return message.replace(token, "[redacted]") if token else message


def _api(method: str, path: str, body: dict | None = None) -> dict | list:
    """Call the aws-assist-ui API as the admin and return its JSON. Errors never include the token."""
    base = os.environ.get("AWS_ASSIST_URL")
    if not base:
        raise RuntimeError("AWS_ASSIST_URL is not set (the AWS assist UI's address)")
    token = os.environ.get("AWS_ASSIST_TOKEN")
    if not token:
        raise RuntimeError("AWS_ASSIST_TOKEN is not set (the admin password)")

    headers = {"Authorization": "Basic " + base64.b64encode(f"admin:{token}".encode("utf-8")).decode("ascii"),
               "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(base.rstrip("/") + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        error = None
        try:
            payload = json.loads(exc.read())
            if isinstance(payload, dict):
                error = payload.get("error")
        except (ValueError, TypeError):
            pass
        raise RuntimeError(_redact(f"{exc.code}: {error or exc.reason}", token)) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise RuntimeError(_redact(f"cannot reach {base}: {reason}", token)) from None
    return json.loads(raw) if raw else {}


@server.tool()
def cluster_graph(region: str | None = None) -> dict:
    """The cluster's AWS resources per region: how many of each kind, which are flagged (idle, unattached, no
    targets, unhealthy, stopped) and any collection errors. Pass region to see one region only."""
    payload = _api("GET", "/api/graph")
    regions = []
    for graph in payload.get("graphs", []) if isinstance(payload, dict) else []:
        nodes: dict[str, int] = {}
        flagged = []
        for node in graph.get("nodes", []):
            if node.get("kind"):
                nodes[node["kind"]] = nodes.get(node["kind"], 0) + 1
            if node.get("flags"):
                flagged.append({"id": node.get("id"), "label": node.get("label"), "flags": node.get("flags")})
        regions.append({"region": graph.get("region"), "nodes": nodes, "flagged": flagged,
                        "errors": graph.get("errors", [])})
    if region is not None:
        regions = [item for item in regions if item["region"] == region]
    return {"regions": regions}


@server.tool()
def search_notes(query: str, k: int = 5) -> dict:
    """Search the tutor's corpus (curated SAA-C03 notes and the repository's docs): the best k sections, best first."""
    return _api("GET", "/api/search?" + urllib.parse.urlencode({"q": query, "k": k}))


@server.tool()
def list_learners() -> dict:
    """Every learner: name and whether they are disabled."""
    learners = _api("GET", "/api/admin/learners")
    return {"learners": learners if isinstance(learners, list) else []}


@server.tool()
def create_learner(name: str, role: str = "learner") -> dict:
    """Create an account (name: lower-case letters, digits and -; role: "learner" or "admin"). Returns its token,
    shown only this once: the person logs in to the AWS assist UI with their name and that token."""
    return _api("POST", "/api/admin/learners", {"name": name, "role": role})


@server.tool()
def learner_progress(name: str) -> dict:
    """A learner's progress over the four SAA-C03 domains: weight, quiz answers right of total, topics asked about."""
    return _api("GET", "/api/progress?" + urllib.parse.urlencode({"learner": name}))



@server.tool()
def reset_learner_token(name: str) -> dict:
    """Reset a learner's token. The old token stops working immediately; a disabled learner is enabled again.
    Returns the new token, shown only this once: give it to the learner."""
    return _api("POST", f"/api/admin/learners/{name}/token")

if __name__ == "__main__":
    server.run()
