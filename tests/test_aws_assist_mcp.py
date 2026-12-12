"""AWS assist tutor, piece 6: the aws-assist-mcp server. Its tools run against the real aws-assist-ui handler on
127.0.0.1 with a MemoryStore and a fixed graph; no network beyond loopback, no AWS, no Kubernetes."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import http.server
import importlib.util
import io
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))
_APP_SPEC = importlib.util.spec_from_file_location("aws_assist_ui_app_mcp", ROOT / "aws-assist-ui" / "app.py")
app = importlib.util.module_from_spec(_APP_SPEC)
sys.modules[_APP_SPEC.name] = app
_APP_SPEC.loader.exec_module(app)

import store as store_module  # noqa: E402

_SPEC = importlib.util.spec_from_file_location("aws_assist_mcp_server", ROOT / "aws-assist-mcp" / "server.py")
server_module = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = server_module
_SPEC.loader.exec_module(server_module)
server = server_module.server

TOOLS = {"cluster_graph", "search_notes", "list_learners", "create_learner", "learner_progress", "reset_learner_token"}


def _call(name: str, args: dict) -> dict:
    result = asyncio.run(server.call_tool(name, args))
    return json.loads(result[0].text)


def _basic(token: str) -> str:
    return "Basic " + base64.b64encode(f"admin:{token}".encode()).decode()


def _get_json(base: str, token: str, path: str):
    request = urllib.request.Request(base + path, headers={"Authorization": _basic(token)})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        return json.loads(error.read())


@contextlib.contextmanager
def _app_server(token: str, store, collect=None):
    settings = app.load_settings({"ASSIST_UI_TOKEN": token})
    handler = app.make_handler(settings, "<html></html>", collect=collect, store=store)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


class _Recorder(http.server.BaseHTTPRequestHandler):
    authorization = None

    def do_GET(self):  # noqa: N802 - the http.server name
        type(self).authorization = self.headers.get("Authorization")
        body = b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def _recording_server():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Recorder)
    thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


@pytest.fixture
def env(monkeypatch):
    def set_env(url="http://example.test", token="tok"):
        for name, value in (("AWS_ASSIST_URL", url), ("AWS_ASSIST_TOKEN", token)):
            if value is None:
                monkeypatch.delenv(name, raising=False)
            else:
                monkeypatch.setenv(name, value)
    return set_env


# Phase 1: the tool list, auth and errors.

def test_server_lists_exactly_six_tools():
    tools = asyncio.run(server.list_tools())
    assert {tool.name for tool in tools} == TOOLS
    assert len(tools) == 6


def test_api_uses_basic_auth_and_60_second_timeout(env, monkeypatch):
    captured = {}

    class _Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(request, timeout=None):
        captured["request"], captured["timeout"] = request, timeout
        return _Response(b'{"ok": true}')

    monkeypatch.setattr(server_module.urllib.request, "urlopen", fake_urlopen)
    env(token="tok")
    assert server_module._api("GET", "/x") == {"ok": True}
    assert isinstance(captured["request"], urllib.request.Request)
    assert captured["request"].headers["Authorization"] == "Basic " + base64.b64encode(b"admin:tok").decode()
    assert captured["timeout"] == 60


def test_api_missing_url_names_variable_without_token(env):
    env(url=None, token="secret")
    with pytest.raises(RuntimeError) as raised:
        server_module._api("GET", "/x")
    assert "AWS_ASSIST_URL" in str(raised.value)
    assert "secret" not in str(raised.value)


def test_api_missing_token_names_variable(env):
    env(token=None)
    with pytest.raises(RuntimeError) as raised:
        server_module._api("GET", "/x")
    assert "AWS_ASSIST_TOKEN" in str(raised.value)


def test_api_http_error_uses_json_error_and_no_token(env, monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, 502, "Bad Gateway", {}, io.BytesIO(b'{"error": "boom"}'))

    monkeypatch.setattr(server_module.urllib.request, "urlopen", fake_urlopen)
    env(token="secret")
    with pytest.raises(RuntimeError) as raised:
        server_module._api("GET", "/x")
    assert str(raised.value) == "502: boom"
    assert "secret" not in str(raised.value)


def test_api_unreachable_url_starts_with_cannot_reach(env):
    env(url="http://127.0.0.1:1", token="secret")
    with pytest.raises(RuntimeError) as raised:
        server_module._api("GET", "/x")
    assert str(raised.value).startswith("cannot reach")
    assert "secret" not in str(raised.value)


def test_api_sends_admin_basic_header(env):
    with _recording_server() as base:
        env(url=base, token="tok")
        assert server_module._api("GET", "/check") == {}
    assert _Recorder.authorization == "Basic " + base64.b64encode(b"admin:tok").decode()


def test_api_wrong_token_against_real_app_is_401_without_token(env):
    with _app_server("right-token", store_module.MemoryStore()) as base:
        env(url=base, token="wrong-token")
        expected = _get_json(base, "wrong-token", "/api/admin/learners")["error"]
        with pytest.raises(RuntimeError) as raised:
            server_module._api("GET", "/api/admin/learners")
    assert str(raised.value).startswith("401")
    assert expected in str(raised.value)
    assert "wrong-token" not in str(raised.value)


# Phase 2: each tool against the real app handler.

FIXED_GRAPH = {
    "generated": "2026-01-01T00:00:00Z",
    "regions": ["eu-west-1", "us-east-1", "us-west-2"],
    "graphs": [
        {"region": "eu-west-1",
         "nodes": [{"id": "i-1", "kind": "instance", "label": "web", "detail": {}, "flags": ["public"]},
                   {"id": "i-2", "kind": "instance", "label": "db", "detail": {}, "flags": []},
                   {"id": "vol-1", "kind": "volume", "label": "data", "detail": {}, "flags": []}],
         "edges": [], "errors": []},
        {"region": "us-east-1",
         "nodes": [{"id": "lb:one", "kind": "load_balancer", "label": "lb", "detail": {}, "flags": ["unused"]}],
         "edges": [], "errors": ["boom"]},
        {"region": "us-west-2", "nodes": [], "edges": [], "errors": []},
    ],
}
ZERO_DOMAINS = [{"domain": domain, "weight": weight, "quiz_correct": 0, "quiz_total": 0, "topics_seen": 0}
                for domain, weight in app.DOMAINS]


def test_tool_cluster_graph_counts_flagged_and_empty_region(env):
    with _app_server("right-token", store_module.MemoryStore(), collect=lambda: FIXED_GRAPH) as base:
        env(url=base, token="right-token")
        result = _call("cluster_graph", {})
    assert result == {"regions": [
        {"region": "eu-west-1", "nodes": {"instance": 2, "volume": 1},
         "flagged": [{"id": "i-1", "label": "web", "flags": ["public"]}], "errors": []},
        {"region": "us-east-1", "nodes": {"load_balancer": 1},
         "flagged": [{"id": "lb:one", "label": "lb", "flags": ["unused"]}], "errors": ["boom"]},
        {"region": "us-west-2", "nodes": {}, "flagged": [], "errors": []}]}
    for region in result["regions"]:
        assert set(region) == {"region", "nodes", "flagged", "errors"}
        for flagged in region["flagged"]:
            assert set(flagged) == {"id", "label", "flags"}


def test_tool_cluster_graph_filters_region(env):
    with _app_server("right-token", store_module.MemoryStore(), collect=lambda: FIXED_GRAPH) as base:
        env(url=base, token="right-token")
        one = _call("cluster_graph", {"region": "eu-west-1"})
        none = _call("cluster_graph", {"region": "nope"})
    assert [region["region"] for region in one["regions"]] == ["eu-west-1"]
    assert none == {"regions": []}


def test_tool_search_notes_returns_api_dict_with_explicit_k(env):
    with _app_server("right-token", store_module.MemoryStore(), collect=lambda: FIXED_GRAPH) as base:
        env(url=base, token="right-token")
        result = _call("search_notes", {"query": "vpc", "k": 3})
        expected = _get_json(base, "right-token", "/api/search?q=vpc&k=3")
    assert result == expected
    assert "results" in result
    assert 0 < len(result["results"]) <= 3


def test_tool_search_notes_defaults_to_k_5(env):
    with _app_server("right-token", store_module.MemoryStore(), collect=lambda: FIXED_GRAPH) as base:
        env(url=base, token="right-token")
        result = _call("search_notes", {"query": "vpc"})
        expected = _get_json(base, "right-token", "/api/search?q=vpc&k=5")
    assert result == expected
    assert len(result["results"]) == 5


def test_tool_list_learners_returns_wrapped_learner_list(env):
    memory_store = store_module.MemoryStore()
    memory_store.create_learner("alice")
    with _app_server("right-token", memory_store) as base:
        env(url=base, token="right-token")
        result = _call("list_learners", {})
        expected = _get_json(base, "right-token", "/api/admin/learners")
    assert result == {"learners": expected}
    assert result["learners"][0]["name"] == "alice"


def test_tool_list_learners_empty(env):
    with _app_server("right-token", store_module.MemoryStore()) as base:
        env(url=base, token="right-token")
        assert _call("list_learners", {}) == {"learners": []}


def test_tool_create_learner_posts_and_returns_api_dict(env):
    memory_store = store_module.MemoryStore()
    with _app_server("right-token", memory_store) as base:
        env(url=base, token="right-token")
        result = _call("create_learner", {"name": "alice"})
    assert set(result) == {"name", "token"}
    assert result["name"] == "alice"
    assert result["token"]
    assert memory_store.learner_by_name("alice") is not None


def test_tool_learner_progress_returns_api_domains(env):
    # The API always reports the four SAA-C03 domains, summed from the store's progress rows.
    memory_store = store_module.MemoryStore()
    learner, _ = memory_store.create_learner("alice")
    memory_store.record_quiz(learner.id, "secure", "Amazon VPC", 1, 2)
    with _app_server("right-token", memory_store) as base:
        env(url=base, token="right-token")
        result = _call("learner_progress", {"name": "alice"})
        expected = _get_json(base, "right-token", "/api/progress?learner=alice")
    assert result == expected
    assert [row["domain"] for row in result["domains"]] == [domain for domain, _ in app.DOMAINS]
    secure = result["domains"][0]
    assert (secure["quiz_correct"], secure["quiz_total"]) == (1, 2)


def test_tool_learner_progress_empty(env):
    memory_store = store_module.MemoryStore()
    memory_store.create_learner("alice")
    with _app_server("right-token", memory_store) as base:
        env(url=base, token="right-token")
        assert _call("learner_progress", {"name": "alice"}) == {"domains": ZERO_DOMAINS}


# Phase 3: documentation and dependencies.

def test_requirements_pin_mcp_and_dev_requirements_include_both():
    assert (ROOT / "aws-assist-mcp/requirements.txt").read_text().splitlines() == ["mcp==1.30.0"]
    dev = (ROOT / "requirements-dev.txt").read_text().splitlines()
    assert "-r aws-assist-ui/requirements.txt" in dev
    assert "-r aws-assist-mcp/requirements.txt" in dev


def test_mcp_readme_documents_env_tools_and_claude_command():
    text = (ROOT / "aws-assist-mcp/README.md").read_text(encoding="utf-8")
    for part in ("AWS_ASSIST_URL", "AWS_ASSIST_TOKEN", *sorted(TOOLS), "claude mcp add aws-assist",
                 "-e AWS_ASSIST_URL=", "-e AWS_ASSIST_TOKEN=", "-- python3 aws-assist-mcp/server.py",
                 "reset_learner_token(name)", "POST /api/admin/learners/<name>/token"):
        assert part in text, part


def test_root_readme_aws_assist_ui_points_to_mcp_readme():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    start = text.index("## AWS assist UI")
    end = text.find("\n## ", start + 1)
    assert "aws-assist-mcp/README.md" in text[start:end if end != -1 else len(text)]
