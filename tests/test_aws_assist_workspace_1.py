"""AWS assist workspace, piece 1 (docs/aws-assist-workspace.md): JSON logs and request ids in the AWS assist UI."""
from __future__ import annotations

import importlib.util
import json
import logging
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("jsonlog", ROOT / "pod-inspector" / "jsonlog.py")
jsonlog = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(jsonlog)


@pytest.fixture
def restore_root():
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


# Phase 1: the shared module and the image context.

def test_new_request_id_matches_request_id_re():
    value = jsonlog.new_request_id()
    assert jsonlog.REQUEST_ID_RE.fullmatch(value)
    assert len(value) == 32


def test_jsonlog_setup_emits_one_json_line_with_fields(restore_root, capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    jsonlog.setup("unit-service")
    logging.getLogger("unit.test").info("hello", extra={"request_id": "abc12345", "method": "GET", "path": "/x",
                                                         "status": 200, "duration_ms": 1.5})
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", payload["ts"])
    assert (payload["level"], payload["service"], payload["logger"], payload["msg"]) == (
        "INFO", "unit-service", "unit.test", "hello")
    assert (payload["request_id"], payload["method"], payload["path"], payload["status"], payload["duration_ms"]) == (
        "abc12345", "GET", "/x", 200, 1.5)
    assert not [h for h in logging.getLogger().handlers if isinstance(h, logging.FileHandler)]
    assert list(tmp_path.iterdir()) == []


def test_dockerfile_copies_jsonlog():
    assert "COPY pod-inspector/jsonlog.py /app/jsonlog.py" in (ROOT / "aws-assist-ui" / "Dockerfile").read_text().splitlines()


def test_dockerignore_allows_only_jsonlog_file():
    lines = (ROOT / ".dockerignore").read_text().splitlines()
    assert lines.count("!pod-inspector/jsonlog.py") == 1
    assert "!pod-inspector/" not in lines


# Phase 2: request ids, access lines and error fields in the AWS assist UI.

import json as _json  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import urllib.error  # noqa: E402
import urllib.request  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

from test_aws_assist_ui_app import _settings, app  # noqa: E402
from test_aws_assist_ui_errors import PsycopgCreateStore, _post_learner  # noqa: E402
from test_aws_assist_ui_learners import _settings as _admin_settings  # noqa: E402  (token admin-secret)
from store import MemoryStore  # noqa: E402


def _request(url, method="GET", headers=None, data=None):
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


@pytest.fixture
def ui_server():
    started = []

    def start(settings, page="<html>PAGE-BODY</html>", collect=None, store=None):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(settings, page, collect, store=store))
        httpd.access_log = []
        thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        started.append((httpd, thread))
        return f"http://127.0.0.1:{httpd.server_address[1]}", httpd

    yield start
    for httpd, thread in started:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _request_records(caplog):
    return [r for r in caplog.records if r.name == "aws-assist-ui" and r.getMessage() == "request"]


def test_valid_incoming_request_id_is_reused(ui_server, caplog):
    caplog.set_level(logging.INFO)
    base, _ = ui_server(_settings())
    status, headers, _ = _request(base + "/", headers={"X-Request-Id": "abc12345"})
    assert status == 200 and headers["X-Request-Id"] == "abc12345"
    assert _request_records(caplog)[-1].request_id == "abc12345"


@pytest.mark.parametrize("incoming", [None, "", "bad!", "short"])
def test_missing_empty_or_invalid_request_id_is_generated(ui_server, caplog, incoming):
    caplog.set_level(logging.INFO)
    base, _ = ui_server(_settings())
    _, headers, _ = _request(base + "/", headers={} if incoming is None else {"X-Request-Id": incoming})
    rid = headers["X-Request-Id"]
    assert jsonlog.REQUEST_ID_RE.fullmatch(rid) and rid != incoming
    assert _request_records(caplog)[-1].request_id == rid


def test_every_response_has_request_id(ui_server):
    base, _ = ui_server(_settings())
    locked, _ = ui_server(_settings(token="secret"), collect=lambda: {"graphs": []})
    history, _ = ui_server(_admin_settings(), store=PsycopgCreateStore())
    answers = [_request(base + "/"), _request(base + "/missing"), _request(base + "/", method="POST", data=b""),
               _request(locked + "/api/graph"), _request(base + "/api/graph")]
    assert [a[0] for a in answers] == [200, 404, 405, 401, 503]
    for _, headers, _ in answers:
        assert jsonlog.REQUEST_ID_RE.fullmatch(headers["X-Request-Id"])
    status, headers, body = _request(history + "/api/admin/learners", method="POST",
                                     headers={"Authorization": "Basic YW55OmFkbWluLXNlY3JldA==",
                                              "Content-Type": "application/json"}, data=b'{"name": "alice"}')
    assert status == 503 and _json.loads(body) == {"error": "history store error: OperationalError"}
    assert jsonlog.REQUEST_ID_RE.fullmatch(headers["X-Request-Id"])


def test_access_log_has_one_json_line_and_no_secret_values(ui_server, restore_root, capsys):
    base, httpd = ui_server(_settings())
    jsonlog.setup("aws-assist-ui")  # the real stdout handler (it replaces pytest's capture handler)
    capsys.readouterr()
    _request(base + "/?token=secret", headers={"Authorization": "Bearer secret", "Cookie": "session=secret"})
    out = capsys.readouterr().out
    lines = [_json.loads(line) for line in out.strip().splitlines() if line]  # every line is JSON
    [line] = [entry for entry in lines if entry["msg"] == "request"]
    assert (line["path"], line["method"], line["status"], line["service"]) == ("/", "GET", 200, "aws-assist-ui")
    assert isinstance(line["duration_ms"], float) and jsonlog.REQUEST_ID_RE.fullmatch(line["request_id"])
    assert httpd.access_log[-1] == "GET / 200"
    assert "secret" not in out


def test_access_levels(ui_server, caplog):
    caplog.set_level(logging.INFO)
    base, _ = ui_server(_settings())
    levels = []
    for path in ("/", "/missing", "/api/graph"):
        caplog.clear()
        _request(base + path)
        levels.append(_request_records(caplog)[-1].levelname)
    assert levels == ["INFO", "WARNING", "ERROR"]


def test_error_line_has_error_and_traceback(ui_server, caplog):
    caplog.set_level(logging.INFO)
    base, _ = ui_server(_admin_settings(), store=PsycopgCreateStore())
    assert _post_learner(base, "alice")[0] == 503
    [record] = [r for r in _request_records(caplog) if r.levelname == "ERROR"]
    assert record.error == "OperationalError"
    assert "Traceback" in record.traceback and "OperationalError" in record.traceback


def test_app_source_has_no_print_exc():
    assert "traceback.print_exc()" not in (ROOT / "aws-assist-ui" / "app.py").read_text()


def test_main_sets_up_jsonlog_and_logs_startup(monkeypatch, caplog):
    calls = []
    monkeypatch.setattr(app.jsonlog, "setup", lambda service: calls.append(service))
    monkeypatch.setattr(app, "load_settings", lambda env: _settings())

    class FakeServer:
        def __init__(self, *args, **kwargs):
            pass

        def serve_forever(self):
            return None

    monkeypatch.setattr(app, "ThreadingHTTPServer", FakeServer)
    caplog.set_level(logging.INFO)
    app.main()
    assert calls == ["aws-assist-ui"]
    assert any(r.getMessage().startswith("aws-assist-ui listening on port") for r in caplog.records)


# Phase 3: the page shows the request id beside an error.

import subprocess  # noqa: E402

from test_aws_assist_ui_app import _node  # noqa: E402

INDEX = ROOT / "aws-assist-ui" / "index.html"


def _web_source() -> str:
    """The page's TypeScript sources joined in the build's order (the built page is tsc's re-print of them)."""
    src = Path(__file__).resolve().parents[1] / "aws-assist-ui" / "web" / "src"
    return "\n".join((src / f"{name}.ts").read_text(encoding="utf-8")
                     for name in ("errors", "layout", "tutor", "accounts", "drawers", "main"))


def test_error_text_appends_request_id():
    out = _node('console.log(JSON.stringify([errorText({message: "boom", request_id: "abc12345"}), '
                'errorText({message: "boom"}), errorText({message: "boom", request_id: ""}), errorText(new Error("plain"))]))')
    assert out == ["boom (request abc12345)", "boom", "boom", "plain"]


def test_api_copies_x_request_id_header_on_error():
    script = _web_source()
    api_source = script[script.index("  async function api(path, options: any = {}) {"):]
    api_source = api_source[:api_source.index("\n  }\n") + 4]
    api_source = api_source.replace(": any", "")  # node runs it as JavaScript: drop the two type annotations
    probe = r"""
const document = {getElementById: () => null, body: {classList: {add() {}}}};
function showLogin() {}
""" + api_source + r"""
async function run(header) {
  globalThis.fetch = async () => ({ok: false, status: 400, statusText: "Bad Request",
    headers: {get: (name) => name === "X-Request-Id" ? header : null}, json: async () => ({error: "bad"})});
  try { await api("/x"); } catch (error) {
    return {message: error.message, status: error.status, has: "request_id" in error, request_id: error.request_id || null};
  }
}
(async () => console.log(JSON.stringify([await run("abc12345"), await run(null), await run("")])))();
"""
    loginview = script[script.index("function loginView("):]
    loginview = loginview[:loginview.index("\n}\n") + 3]
    result = subprocess.run(["node", "-e", loginview + probe], capture_output=True, text=True, timeout=30, check=True)
    with_id, without, empty = _json.loads(result.stdout)
    assert with_id == {"message": "bad", "status": 400, "has": True, "request_id": "abc12345"}
    assert without == {"message": "bad", "status": 400, "has": False, "request_id": None}
    assert empty == without  # an empty header adds nothing


def test_index_error_displays_use_error_text():
    html = INDEX.read_text(encoding="utf-8")
    assert len(re.findall(r"textContent = errorText\(", html)) >= 2
    assert ".textContent = error.message" not in html and ".textContent = err.message" not in html


# Phase 4: the README's Logs section.

def test_readme_logs_documents_format_and_lookup():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "## Logs" in text
    section = text[text.index("## Logs"):].split("\n## ", 1)[0]
    for field in ("ts", "level", "service", "logger", "msg", "request_id", "method", "path", "status", "duration_ms",
                  "error", "traceback"):
        assert f"`{field}`" in section, field
    assert '`msg` `"request"`' in section and "(request <id>)" in section
    assert "kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>" in section


def test_failure_after_response_started_names_the_request(caplog):
    caplog.set_level(logging.ERROR)
    Handler = app.make_handler(_settings(), "<html>PAGE</html>")

    class Fake:
        _started = False
        headers = {"X-Request-Id": "abc12345"}
        path = "/api/x?token=secret"

        def _handle(self, method):
            self._started = True
            raise RuntimeError("late")

    Handler._dispatch(Fake(), "GET")
    [record] = [r for r in caplog.records if r.getMessage() == "request failed after the response started"]
    assert (record.request_id, record.method, record.path, record.error) == ("abc12345", "GET", "/api/x", "RuntimeError")
    assert isinstance(record.duration_ms, float) and "late" in record.traceback


def test_special_case_error_texts_keep_the_request_id():
    html = INDEX.read_text(encoding="utf-8")
    assert 'errorText({ message: "duplicate learner", request_id: error.request_id })' in html
    assert 'errorText(failure.status === 401 ? { message: "invalid credentials", request_id: failure.request_id } : failure)' in html
    assert '(failure.request_id ? " (request " + failure.request_id + ")" : "")' in html
    assert _node('console.log(JSON.stringify(errorText({message: "invalid credentials", request_id: "abc12345"})))') == (
        "invalid credentials (request abc12345)")

