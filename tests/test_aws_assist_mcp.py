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

TOOLS = {"cluster_graph", "search_notes", "list_learners", "create_learner", "learner_progress"}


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

def test_server_lists_exactly_five_tools():
    tools = asyncio.run(server.list_tools())
    assert {tool.name for tool in tools} == TOOLS
    assert len(tools) == 5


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
