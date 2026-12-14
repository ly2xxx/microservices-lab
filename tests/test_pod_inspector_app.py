"""The pod inspector app (pod-inspector epic, piece 1).

The app and a fake Kubernetes API both run on 127.0.0.1 ephemeral ports: no cluster, no other network.
"""
import base64
import contextlib
import importlib.util
import io
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("pod_inspector_app", ROOT / "pod-inspector" / "app.py")
app = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = app  # dataclasses look the module up while the class is made
_SPEC.loader.exec_module(app)


# ---------------------------------------------------------------- a fake Kubernetes API

class _FakeKubeHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        fake = self.server.fake
        fake.requests.append({"path": self.path, "headers": dict(self.headers)})
        status, body, content_type = fake.replies.pop(0) if fake.replies else (200, b"{}", "application/json")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


class _FakeKube:
    def __init__(self):
        self.requests = []
        self.replies = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeKubeHandler)
        self.server.fake = self
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()

    def reply(self, status=200, body=b"{}", content_type="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode("utf-8")
        self.replies.append((status, body, content_type))

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


@pytest.fixture
def fake():
    kube = _FakeKube()
    yield kube
    kube.close()


def _unused_loopback_url() -> str:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


# ---------------------------------------------------------------- settings

def test_load_settings_defaults_and_overrides():
    settings = app.load_settings({"KUBERNETES_SERVICE_HOST": "10.0.0.1", "KUBERNETES_SERVICE_PORT": "443"})
    assert settings.port == 8080
    assert settings.token == ""
    assert settings.api_url == "https://10.0.0.1:443"
    assert settings.token_file == "/var/run/secrets/kubernetes.io/serviceaccount/token"
    assert settings.ca_file == "/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"

    settings = app.load_settings({"PORT": "9090", "INSPECTOR_TOKEN": "t", "K8S_API_URL": "http://127.0.0.1:8001",
                                  "K8S_TOKEN_FILE": "/tmp/tok", "K8S_CA_FILE": "/tmp/ca"})
    assert (settings.port, settings.token, settings.api_url, settings.token_file, settings.ca_file) == (
        9090, "t", "http://127.0.0.1:8001", "/tmp/tok", "/tmp/ca")


# ---------------------------------------------------------------- pod summaries

def _pod(name="web-1", statuses=None, containers=("app",), phase="Running", reason=None, node="node-a"):
    status = {"phase": phase}
    if statuses is not None:
        status["containerStatuses"] = statuses
    if reason:
        status["reason"] = reason
    spec = {"containers": [{"name": c} for c in containers]}
    if node:
        spec["nodeName"] = node
    return {"metadata": {"name": name, "creationTimestamp": "2026-01-02T03:04:05Z"}, "spec": spec, "status": status}


def test_summarize_running_pod():
    pod = _pod(containers=("app", "sidecar"), statuses=[
        {"name": "app", "ready": True, "restartCount": 1, "state": {"running": {}}},
        {"name": "sidecar", "ready": False, "restartCount": 2, "state": {"running": {}}},
    ])
    assert app.summarize_pod(pod) == {"name": "web-1", "status": "Running", "ready": "1/2", "restarts": 3,
                                      "node": "node-a", "created": "2026-01-02T03:04:05Z",
                                      "containers": ["app", "sidecar"]}


def test_summarize_crashloop_pod():
    pod = _pod(statuses=[{"name": "app", "ready": False, "restartCount": 7,
                          "state": {"waiting": {"reason": "CrashLoopBackOff"}}}])
    assert app.summarize_pod(pod)["status"] == "CrashLoopBackOff"


def test_summarize_completed_pod():
    pod = _pod(phase="Succeeded", statuses=[{"name": "app", "ready": False, "restartCount": 0,
                                             "state": {"terminated": {"reason": "Completed"}}}])
    assert app.summarize_pod(pod)["status"] == "Completed"


def test_summarize_reason_overrides_phase():
    pod = _pod(phase="Failed", reason="Evicted", statuses=[])
    assert app.summarize_pod(pod)["status"] == "Evicted"


def test_summarize_unscheduled_pod():
    summary = app.summarize_pod(_pod(phase="Pending", node=None))
    assert (summary["node"], summary["status"], summary["ready"], summary["restarts"]) == ("", "Pending", "0/1", 0)


# ---------------------------------------------------------------- the Kubernetes client

def test_kube_client_reads_token_file_each_call(fake, tmp_path):
    token_file = tmp_path / "token"
    token_file.write_text("A\n")
    client = app.KubeClient(fake.url, str(token_file), "")
    client.get_json("/api/v1/namespaces")
    token_file.write_text("B")
    client.get_json("/api/v1/namespaces")
    assert [r["headers"].get("Authorization") for r in fake.requests] == ["Bearer A", "Bearer B"]


def test_kube_client_missing_token_file_still_calls_api(fake, tmp_path):
    client = app.KubeClient(fake.url, str(tmp_path / "missing"), str(tmp_path / "missing-ca"))
    assert client.get_json("/api/v1/namespaces") == {}
    assert len(fake.requests) == 1 and "Authorization" not in fake.requests[0]["headers"]


def test_kube_client_http_error_raises_kube_error(fake):
    fake.reply(404, b'{"message": "missing"}')
    with pytest.raises(app.KubeError) as caught:
        app.KubeClient(fake.url, "", "").get_json("/api/v1/namespaces/x/pods")
    assert caught.value.status == 404 and str(caught.value) == "missing"


def test_kube_client_unreachable_api_raises_502():
    with pytest.raises(app.KubeError) as caught:
        app.KubeClient(_unused_loopback_url(), "", "").get_json("/api/v1/namespaces")
    assert caught.value.status == 502


# ---------------------------------------------------------------- the web server

def _settings(token=""):
    return app.Settings(port=0, token=token, api_url="", token_file="", ca_file="")


@contextlib.contextmanager
def _run_app(client, settings, page="<html>PAGE-BODY</html>", audit=None):
    server = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(client, settings, page, audit=audit))
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _get(url, method="GET", auth=None):
    """(status, headers, body) for any status, so 4xx/5xx answers can be checked like 200s."""
    request = urllib.request.Request(url, method=method)
    if auth is not None:
        request.add_header("Authorization", "Basic " + base64.b64encode(auth.encode()).decode())
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


@pytest.fixture
def client(fake):
    return app.KubeClient(fake.url, "", "")


def test_root_serves_page_with_html_content_type_and_security_headers(client):
    with _run_app(client, _settings()) as url:
        status, headers, body = _get(url + "/")
    assert status == 200 and body == b"<html>PAGE-BODY</html>"
    assert headers["Content-Type"] == "text/html; charset=utf-8"
    assert headers["Cache-Control"] == "no-store" and headers["X-Content-Type-Options"] == "nosniff"


def test_healthz_is_open_when_token_set(client):
    with _run_app(client, _settings("secret")) as url:
        assert _get(url + "/healthz")[::2] == (200, b"ok")


def test_no_login_required_when_token_empty(fake, client):
    fake.reply(body={"items": []})
    with _run_app(client, _settings()) as url:
        assert _get(url + "/api/namespaces")[0] == 200


@pytest.mark.parametrize("path", ["/", "/api/namespaces", "/api/pods?namespace=default", "/unknown"])
def test_every_other_route_requires_basic_auth_when_token_set(fake, client, path):
    with _run_app(client, _settings("secret")) as url:
        status, headers, body = _get(url + path)
    assert status == 401 and json.loads(body) == {"error": "login required"}
    assert headers["WWW-Authenticate"] == 'Basic realm="pod-inspector"'
    assert fake.requests == []


def test_correct_basic_auth_any_username_is_accepted(client):
    with _run_app(client, _settings("secret")) as url:
        assert _get(url + "/", auth="alice:secret")[0] == 200
        assert _get(url + "/", auth="admin:secret")[0] == 200


def test_wrong_password_returns_401_with_www_authenticate(client):
    with _run_app(client, _settings("secret")) as url:
        status, headers, body = _get(url + "/", auth="alice:wrong")
    assert status == 401 and json.loads(body) == {"error": "login required"}
    assert headers["WWW-Authenticate"] == 'Basic realm="pod-inspector"'


def test_token_never_appears_in_bodies_or_logs(client):
    sentinel = "TOKEN_SENTINEL_7f3a"
    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr), _run_app(client, _settings(sentinel)) as url:
        bodies = [_get(url + "/")[2], _get(url + "/", auth=f"me:{sentinel}")[2]]
    assert all(sentinel.encode() not in body for body in bodies)
    assert sentinel not in stderr.getvalue()


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "PROPFIND"])
def test_non_get_returns_405(client, method):
    with _run_app(client, _settings()) as url:
        status, headers, _ = _get(url + "/healthz", method=method)
    assert status == 405 and headers["Cache-Control"] == "no-store"


def test_unknown_path_returns_404_json(client):
    with _run_app(client, _settings()) as url:
        status, _, body = _get(url + "/nope")
    assert status == 404 and json.loads(body) == {"error": "not found"}


def test_namespaces_sorted_and_empty(fake, client):
    fake.reply(body={"items": [{"metadata": {"name": "zeta"}}, {"metadata": {"name": "alpha"}}]})
    fake.reply(body={"items": []})
    with _run_app(client, _settings()) as url:
        first, second = _get(url + "/api/namespaces"), _get(url + "/api/namespaces")
    assert fake.requests[0]["path"] == "/api/v1/namespaces"
    assert first[0] == 200 and json.loads(first[2]) == {"namespaces": ["alpha", "zeta"]}
    assert json.loads(second[2]) == {"namespaces": []}


@pytest.mark.parametrize("query", ["", "?namespace=Default", "?namespace=default/evil", "?namespace="])
def test_pods_validation_missing_or_invalid_namespace_makes_no_upstream_call(fake, client, query):
    with _run_app(client, _settings()) as url:
        status, _, body = _get(url + "/api/pods" + query)
    assert status == 400 and isinstance(json.loads(body)["error"], str)
    assert fake.requests == []


def test_pods_returns_summaries_sorted_by_name(fake, client):
    fake.reply(body={"items": [_pod("web-2"), _pod("web-1")]})
    with _run_app(client, _settings()) as url:
        status, _, body = _get(url + "/api/pods?namespace=default")
    assert fake.requests[0]["path"] == "/api/v1/namespaces/default/pods"
    pods = json.loads(body)["pods"]
    assert status == 200 and [p["name"] for p in pods] == ["web-1", "web-2"]
    assert pods[0] == {"name": "web-1", "status": "Running", "ready": "0/1", "restarts": 0, "node": "node-a",
                       "created": "2026-01-02T03:04:05Z", "containers": ["app"]}


def test_pods_empty(fake, client):
    fake.reply(body={"items": []})
    with _run_app(client, _settings()) as url:
        assert json.loads(_get(url + "/api/pods?namespace=default")[2]) == {"pods": []}


def test_access_log_omits_query_and_shows_method_path_status(fake, client, caplog):
    # The access line is a JSON "request" record now (docs/aws-assist-workspace.md, piece 2).
    caplog.set_level(logging.INFO, logger="pod-inspector")
    fake.reply(body={"items": []})
    with _run_app(client, _settings()) as url:
        _get(url + "/api/pods?namespace=default&extra=1")
    [record] = [r for r in caplog.records if r.name == "pod-inspector" and r.getMessage() == "request"]
    assert (record.method, record.path, record.status) == ("GET", "/api/pods", 200)
    flat = repr(vars(record))
    assert "namespace=default" not in flat and "extra=1" not in flat


def test_security_headers_on_error_responses(client):
    with _run_app(client, _settings("secret")) as url:
        answers = [_get(url + "/"), _get(url + "/nope", auth="a:secret"), _get(url + "/", method="POST", auth="a:secret")]
    assert [a[0] for a in answers] == [401, 404, 405]
    for _, headers, _ in answers:
        assert headers["Cache-Control"] == "no-store" and headers["X-Content-Type-Options"] == "nosniff"


# ---------------------------------------------------------------- logs and upstream errors

LOGS = "/api/logs?namespace=default&pod=web-1&container=app"


def test_logs_default_tail_and_no_previous(fake, client):
    fake.reply(body=b"line1\nline2\n", content_type="text/plain")
    with _run_app(client, _settings()) as url:
        status, headers, body = _get(url + LOGS)
    assert fake.requests[0]["path"] == "/api/v1/namespaces/default/pods/web-1/log?container=app&tailLines=500&timestamps=true"
    assert status == 200 and headers["Content-Type"] == "text/plain; charset=utf-8"
    assert body == b"line1\nline2\n"


def test_logs_tail_parameter(fake, client):
    fake.reply(body=b"", content_type="text/plain")
    with _run_app(client, _settings()) as url:
        _get(url + LOGS + "&tail=2000")
    assert "tailLines=2000" in fake.requests[0]["path"]


def test_logs_tail_with_leading_zeros(fake, client):
    fake.reply(body=b"", content_type="text/plain")
    with _run_app(client, _settings()) as url:
        assert _get(url + LOGS + "&tail=00001")[0] == 200
    assert "tailLines=1&" in fake.requests[0]["path"]


@pytest.mark.parametrize("value", ["1", "true"])
def test_logs_previous_true(fake, client, value):
    fake.reply(body=b"", content_type="text/plain")
    with _run_app(client, _settings()) as url:
        _get(url + LOGS + "&previous=" + value)
    assert fake.requests[0]["path"].endswith("&previous=true")


def test_logs_empty_body(fake, client):
    fake.reply(body=b"", content_type="text/plain")
    with _run_app(client, _settings()) as url:
        status, _, body = _get(url + LOGS)
    assert status == 200 and body == b""


@pytest.mark.parametrize("query", [
    "pod=web-1&container=app", "namespace=Default&pod=web-1&container=app",
    "namespace=default&container=app", "namespace=default&pod=web/1&container=app",
    "namespace=default&pod=web-1", "namespace=default&pod=web-1&container=APP",
])
def test_logs_validation_missing_or_invalid_namespace_pod_container(fake, client, query):
    with _run_app(client, _settings()) as url:
        status, _, body = _get(url + "/api/logs?" + query)
    assert status == 400 and isinstance(json.loads(body)["error"], str)
    assert fake.requests == []


@pytest.mark.parametrize("tail", ["0", "5001", "abc", "-1", "", "%C2%B2"])
def test_logs_validation_tail(fake, client, tail):
    with _run_app(client, _settings()) as url:
        status, _, body = _get(url + LOGS + "&tail=" + tail)
    assert status == 400 and isinstance(json.loads(body)["error"], str)
    assert fake.requests == []


@pytest.mark.parametrize("previous", ["", "yes", "0"])
def test_logs_validation_previous(fake, client, previous):
    with _run_app(client, _settings()) as url:
        status, _, body = _get(url + LOGS + "&previous=" + previous)
    assert status == 400 and isinstance(json.loads(body)["error"], str)
    assert fake.requests == []


@pytest.mark.parametrize("status,message", [(400, "bad"), (401, "unauthorized"), (402, "pay"), (403, "forbidden"),
                                            (404, "missing")])
def test_upstream_400_401_403_404_are_preserved(fake, client, status, message):
    fake.reply(status, {"message": message})
    with _run_app(client, _settings()) as url:
        answer = _get(url + LOGS)
    assert answer[0] == status and json.loads(answer[2]) == {"error": message}


def test_upstream_500_returns_502(fake, client):
    fake.reply(500, {"message": "boom"})
    with _run_app(client, _settings()) as url:
        status, _, body = _get(url + "/api/pods?namespace=default")
    assert status == 502 and json.loads(body) == {"error": "boom"}


def test_unreachable_api_returns_502():
    with _run_app(app.KubeClient(_unused_loopback_url(), "", ""), _settings()) as url:
        status, _, body = _get(url + "/api/namespaces")
    assert status == 502 and isinstance(json.loads(body)["error"], str)


def test_logs_security_headers(fake, client):
    fake.reply(body=b"x", content_type="text/plain")
    with _run_app(client, _settings()) as url:
        _, headers, _ = _get(url + LOGS)
    assert headers["Cache-Control"] == "no-store" and headers["X-Content-Type-Options"] == "nosniff"


# ---------------------------------------------------------------- the page and the README

INDEX = ROOT / "pod-inspector" / "index.html"
README = ROOT / "pod-inspector" / "README.md"


def _index() -> str:
    return INDEX.read_text(encoding="utf-8")


def test_index_html_exists_and_references_three_api_routes():
    text = _index()
    assert all(route in text for route in ("/api/namespaces", "/api/pods", "/api/logs"))


def test_namespace_select_uses_localstorage_and_default():
    text = _index()
    for part in ('id="namespace"', 'localStorage.getItem("pod-inspector.namespace")',
                 'localStorage.setItem("pod-inspector.namespace"', '"default"'):
        assert part in text, part


def test_pods_table_columns_and_status_highlighting():
    text = _index()
    for part in ("Name", "Status", "Ready", "Restarts", "Age", "Node", "status-bad", "Running", "Succeeded"):
        assert part in text, part


def test_log_controls_present():
    text = _index()
    for part in ('id="container"', 'id="tail"', 'value="100"', 'value="500"', 'value="2000"', 'value="5000"',
                 'id="previous"', 'id="refresh"', 'id="auto-refresh"', 'id="filter"', "Auto-refresh every 5 s", "5000"):
        assert part in text, part


def test_filter_hides_nonmatching_lines_and_errors_are_visible():
    text = _index()
    for part in ('id="filter"', 'id="error"', 'role="alert"', 'split("\\n")', "includes(filter"):
        assert part in text, part
    assert "alert(" not in text


def test_index_html_has_no_external_cdn_and_phone_viewport():
    text = _index()
    assert '<meta name="viewport"' in text and "width=device-width" in text
    for banned in ("<script src=", '<link rel="stylesheet"', "@import url(", "fonts.googleapis", "cdn."):
        assert banned not in text, banned


def test_readme_documents_purpose_run_settings_routes_and_read_only():
    text = README.read_text(encoding="utf-8")
    for part in ("read-only", "K8S_API_URL=http://127.0.0.1:8001 python3 pod-inspector/app.py", "PORT",
                 "INSPECTOR_TOKEN", "K8S_API_URL", "K8S_TOKEN_FILE", "K8S_CA_FILE", "/healthz",
                 "/api/namespaces", "/api/pods", "/api/logs"):
        assert part in text, part


def test_root_serves_the_real_index_html(client):
    page = _index()
    with _run_app(client, _settings(), page) as url:
        status, headers, body = _get(url + "/")
    assert status == 200 and headers["Content-Type"] == "text/html; charset=utf-8"
    assert body.decode("utf-8") == page


def test_unreadable_ca_file_returns_502(tmp_path):
    ca = tmp_path / "ca.crt"
    ca.write_text("not a certificate")
    with _run_app(app.KubeClient("https://127.0.0.1:1", "", str(ca)), _settings()) as url:
        status, _, body = _get(url + "/api/namespaces")
    assert status == 502 and isinstance(json.loads(body)["error"], str)


# ---------------------------------------------------------------- the AWS cost audit route

import concurrent.futures  # noqa: E402


def test_load_settings_audit_regions_default():
    assert app.load_settings({}).audit_regions == ["eu-west-1"]
    assert app.load_settings({"AUDIT_REGIONS": " "}).audit_regions == ["eu-west-1"]


def test_load_settings_audit_regions_list_and_invalid():
    assert app.load_settings({"AUDIT_REGIONS": "eu-west-1, ap-east-1,"}).audit_regions == ["eu-west-1", "ap-east-1"]
    for bad in ("eu-west-1,bad", "EU-WEST-1", "eu-west-1;rm"):
        with pytest.raises(ValueError):
            app.load_settings({"AUDIT_REGIONS": bad})


class _CountingAudit:
    def __init__(self, delay=0.0):
        self.calls, self.active, self.max_active, self.delay = 0, 0, 0, delay
        self.lock = threading.Lock()

    def __call__(self):
        with self.lock:
            self.calls += 1
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            number = self.calls
        time.sleep(self.delay)
        with self.lock:
            self.active -= 1
        return {"generated": f"run-{number}", "regions": ["eu-west-1"]}


def test_audit_not_configured_returns_503(client):
    with _run_app(client, _settings()) as url:
        status, _, body = _get(url + "/api/audit")
    assert status == 503 and json.loads(body) == {"error": "audit not configured"}


def test_audit_response_contains_cached_and_age_seconds(client):
    with _run_app(client, _settings(), audit=_CountingAudit()) as url:
        status, _, body = _get(url + "/api/audit")
    report = json.loads(body)
    assert status == 200 and report["generated"] == "run-1"
    assert report["cached"] is False and report["age_seconds"] == 0


def test_audit_caches_for_3600_seconds(client, monkeypatch):
    audit = _CountingAudit()
    with _run_app(client, _settings(), audit=audit) as url:
        first, second = json.loads(_get(url + "/api/audit")[2]), json.loads(_get(url + "/api/audit")[2])
        assert audit.calls == 1 and second["cached"] is True and second["generated"] == first["generated"]
        assert second["age_seconds"] >= 0
        later = time.time() + app.AUDIT_CACHE_SECONDS + 1
        monkeypatch.setattr(app.time, "time", lambda: later)
        third = json.loads(_get(url + "/api/audit")[2])
    assert app.AUDIT_CACHE_SECONDS == 3600
    assert audit.calls == 2 and third["cached"] is False and third["generated"] == "run-2"


def test_audit_refresh_forces_run_and_rejects_other_values(client):
    audit = _CountingAudit()
    with _run_app(client, _settings(), audit=audit) as url:
        _get(url + "/api/audit")
        refreshed = json.loads(_get(url + "/api/audit?refresh=1")[2])
        bad = [_get(url + "/api/audit?refresh=" + value)[0] for value in ("0", "yes", "")]
    assert audit.calls == 2 and refreshed["cached"] is False and refreshed["generated"] == "run-2"
    assert bad == [400, 400, 400]


def test_audit_requires_login_when_token_set(client):
    audit = _CountingAudit()
    with _run_app(client, _settings("secret"), audit=audit) as url:
        assert _get(url + "/api/audit")[0] == 401
        assert audit.calls == 0
        assert _get(url + "/api/audit", auth="anyone:secret")[0] == 200


def test_audit_runs_one_at_a_time(client):
    audit = _CountingAudit(delay=0.2)
    with _run_app(client, _settings(), audit=audit) as url:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            answers = list(pool.map(lambda _: json.loads(_get(url + "/api/audit?refresh=1")[2]), range(2)))
    assert audit.max_active == 1 and audit.calls == 2
    assert sorted(a["generated"] for a in answers) == ["run-1", "run-2"]


def test_audit_that_raises_returns_502(client):
    def broken():
        raise RuntimeError("boom")
    with _run_app(client, _settings(), audit=broken) as url:
        status, _, body = _get(url + "/api/audit")
    assert status == 502 and "boom" in json.loads(body)["error"]


# ---------------------------------------------------------------- the audit view in the page

def test_index_has_audit_view_controls_and_note():
    text = _index()
    for element_id in ("view-pods", "view-audit", "audit", "run-audit", "refresh-audit", "audit-note",
                       "audit-identity-account", "audit-identity-arn", "audit-cost-service", "audit-cost-usage",
                       "audit-inventory", "audit-error"):
        assert f'id="{element_id}"' in text, element_id
    assert "$0.01" in text and "cached for one hour" in text


def test_index_audit_requests_api_and_refresh():
    text = _index()
    assert '"/api/audit"' in text and '"/api/audit?refresh=1"' in text
    assert 'location.hash = "audit"' in text and 'location.hash === "#audit"' in text


def test_index_audit_rendering_uses_textcontent_details_and_tables():
    text = _index()
    assert "<details>" in text and "<summary>" in text and "textContent" in text
    for part in ("cost_by_service", "cost_by_usage_type", "inventory", "check.error", "check.items", "identity.error"):
        assert part in text, part


def test_index_audit_has_no_alert_or_html_injection():
    text = _index()
    assert "alert(" not in text and "innerHTML" not in text and "insertAdjacentHTML" not in text


# ---------------------------------------------------------------- usage before credits: money and the summary line

def _js_function(html: str, name: str) -> str:
    match = re.search(r"function " + re.escape(name) + r"\([^)]*\) \{.*?\n\}", html, re.S)
    assert match, name
    return match.group(0)


def _node(script: str):
    if shutil.which("node") is None:
        if os.environ.get("CI"):  # the pipeline must run these, not skip them
            pytest.fail("node is required to test the page's JavaScript")
        pytest.skip("node is not installed")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(out.stdout)


SUMMARIES = [
    ({"usage": 29.1234, "credits": -29.1, "refunds": -0.02, "net": 0.0034, "error": None},
     "Usage $29.12 · credits -$29.10 · refunds -$0.02 · you pay <$0.01"),
    ({"usage": 4.5, "credits": -4.5, "refunds": 0, "net": 0, "error": None},
     "Usage $4.50 · credits -$4.50 · you pay $0.00"),
    ({"usage": 0, "credits": 0, "refunds": 0, "net": 0, "error": "403 AccessDeniedException: no ce"},
     "403 AccessDeniedException: no ce"),
]


def test_money_and_credit_summary_text():
    html = _index()
    functions = _js_function(html, "money") + "\n" + _js_function(html, "creditSummaryText")
    values = [0, 0.004, -0.004, 0.005, -0.005, -1.23, 1.23, "-0.0000003", "0.00000041"]
    result = _node(functions + f"\nconsole.log(JSON.stringify({{money: {json.dumps(values)}.map(money), "
                               f"lines: {json.dumps([s for s, _ in SUMMARIES])}.map(creditSummaryText)}}));")
    assert result["money"] == ["$0.00", "<$0.01", "<$0.01", "$0.01", "-$0.01", "-$1.23", "$1.23", "<$0.01", "<$0.01"]
    assert not any("$-" in value for value in result["money"])
    assert result["lines"] == [line for _, line in SUMMARIES]


def test_render_credit_summary_writes_element_text():
    html = _index()
    functions = "\n".join(_js_function(html, name) for name in ("money", "creditSummaryText", "renderCreditSummary"))
    script = (functions + '\nconst element = {textContent: ""}; const seen = [];'
              '\nglobalThis.document = {getElementById: (id) => id === "audit-credit-summary" ? element : null};'
              f'\nfor (const s of {json.dumps([s for s, _ in SUMMARIES])}) {{ renderCreditSummary(s); seen.push(element.textContent); }}'
              '\nconsole.log(JSON.stringify(seen));')
    assert _node(script) == [line for _, line in SUMMARIES]


def test_render_audit_wires_credit_summary_and_keeps_cost_sections():
    render = _js_function(_index(), "renderAudit")
    for call in ("renderCostByService(report.cost_by_service, report.today)",
                 "renderCostByUsage(report.cost_by_usage_type, report.today)",
                 "renderCreditSummary(report.credit_summary)"):
        assert call in render, call


def test_audit_page_has_credit_summary_heading_and_note():
    html = _index()
    assert html.index('id="audit-credit-summary"') < html.index('id="audit-cost-service"')
    assert "Daily usage by service before credits, USD" in html and 'id="audit-cost-service-period"' in html
    assert '<h2>By usage type: yesterday and today so far <span id="audit-cost-usage-period"' in html
    assert "No data for today yet: Cost Explorer updates a few times a day." in html
    note = re.search(r'<p id="audit-note"[^>]*>(.*?)</p>', html, re.S).group(1)
    assert "3 Cost Explorer requests" in note and "$0.03" in note
    assert '"$" + Number(value).toFixed(2)' not in html  # the old formatter that printed $-0.00


# ---------------------------------------------------------------- today so far, and inclusive days

def _table_js() -> str:
    html = _index()
    has_own = re.search(r"^const hasOwn = .*$", html, re.M).group(0)
    return "\n".join([has_own] + [_js_function(html, name) for name in
                                  ("money", "dayLabel", "periodText", "groupRows", "serviceTable", "usageTable")])


def test_day_label_and_period_text():
    script = _table_js() + r"""
console.log(JSON.stringify([
  dayLabel("2026-12-08", "2026-12-08"), dayLabel("2026-12-07", "2026-12-08"),
  periodText({days: ["2026-11-30", "2026-12-08"]}, "2026-12-08"), periodText({days: ["2026-12-08"]}, "2026-12-08"),
  periodText({days: ["2026-12-06", "2026-12-07"]}, "2026-12-08"), periodText({days: []}, "2026-12-08")]));"""
    assert _node(script) == ["12-08 so far", "12-07", "2026-11-30 to 2026-12-08 (today so far)",
                             "2026-12-08 (today so far)", "2026-12-06 to 2026-12-07", ""]


NINE_DAYS = ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06",
             "2026-12-07", "2026-12-08"]


def test_service_table_inclusive_days_and_missing_today_note():
    without_today = {"days": NINE_DAYS, "rows": [{"date": "2026-12-06", "key": "EC2", "amount": "1.00"},
                                                 {"date": "2026-12-07", "key": "S3", "amount": "0.50"}]}
    with_today = {"days": NINE_DAYS, "rows": [{"date": "2026-12-08", "key": "EKS", "amount": "0.25"}]}
    built, built_today = _node(_table_js() + f"""
console.log(JSON.stringify([serviceTable({json.dumps(without_today)}, "2026-12-08"),
                            serviceTable({json.dumps(with_today)}, "2026-12-08")]));""")
    assert built["head"] == ["Service", "11-30", "12-01", "12-02", "12-03", "12-04", "12-05", "12-06", "12-07",
                             "12-08 so far", "Total"]
    assert built["hasToday"] is False and [r[0] for r in built["rows"]] == ["EC2", "S3"]
    assert all(len(r) == 11 for r in built["rows"])
    assert built["rows"][0][1] == "–" and built["rows"][0][7] == built["rows"][0][10] == "$1.00"
    assert built["rows"][1][8] == built["rows"][1][10] == "$0.50" and built["rows"][1][9] == "–"
    assert built_today["hasToday"] is True and built_today["rows"][0][9] == "$0.25"


def test_usage_table_two_days_and_sort():
    days = ["2026-12-07", "2026-12-08"]
    section = {"days": days, "rows": [{"date": "2026-12-07", "key": "A", "amount": "1.00"},
                                      {"date": "2026-12-07", "key": "B", "amount": "2.00"},
                                      {"date": "2026-12-07", "key": "C", "amount": "1.00"},
                                      {"date": "2026-12-08", "key": "C", "amount": "2.00"}]}
    yesterday_only = {"days": days, "rows": [{"date": "2026-12-07", "key": "A", "amount": "1.00"}]}
    built, built_yesterday = _node(_table_js() + f"""
console.log(JSON.stringify([usageTable({json.dumps(section)}, "2026-12-08"),
                            usageTable({json.dumps(yesterday_only)}, "2026-12-08")]));""")
    assert built["head"] == ["Usage type", "12-07", "12-08 so far"] and built["hasToday"] is True
    assert built["rows"] == [["B", "$2.00", "–"], ["C", "$1.00", "$2.00"], ["A", "$1.00", "–"]]
    assert built_yesterday["hasToday"] is False


def test_render_audit_passes_report_today():
    render = _js_function(_index(), "renderAudit")
    assert "renderCostByService(report.cost_by_service, report.today)" in render
    assert "renderCostByUsage(report.cost_by_usage_type, report.today)" in render



def test_tables_for_a_section_without_rows_keep_their_day_columns():
    section = {"days": ["2026-12-07", "2026-12-08"], "rows": []}
    service, usage = _node(_table_js() + f"""
console.log(JSON.stringify([serviceTable({json.dumps(section)}, "2026-12-08"), usageTable({json.dumps(section)}, "2026-12-08")]));""")
    assert service == {"head": ["Service", "12-07", "12-08 so far", "Total"], "rows": [], "hasToday": False}
    assert usage == {"head": ["Usage type", "12-07", "12-08 so far"], "rows": [], "hasToday": False}


def test_today_note_goes_right_after_the_table_once_and_only_without_today():
    note = _js_function(_index(), "_setTodayNote")
    script = note + r"""
// A minimal DOM: a table and the element that follows it.
const table = {nextElementSibling: null, insertAdjacentElement(where, el) { if (where === "afterend") table.nextElementSibling = el; }};
globalThis.document = {createElement: () => {
  const el = {className: "", textContent: ""};
  el.classList = {contains: (c) => el.className.split(" ").includes(c)};
  el.remove = () => { table.nextElementSibling = null; };
  return el;
}};
const seen = [];
_setTodayNote(table, false); seen.push(table.nextElementSibling && [table.nextElementSibling.className, table.nextElementSibling.textContent]);
const first = table.nextElementSibling;
_setTodayNote(table, false); seen.push(table.nextElementSibling !== first && table.nextElementSibling.className === "today-note");
_setTodayNote(table, true); seen.push(table.nextElementSibling);
console.log(JSON.stringify(seen));"""
    first, replaced, cleared = _node(script)
    assert first == ["today-note", "No data for today yet: Cost Explorer updates a few times a day."]
    assert replaced is True  # the old note is removed, not stacked
    assert cleared is None


def test_render_functions_paint_the_builders_and_the_note():
    html = _index()
    for name, builder in (("renderCostByService", "serviceTable"), ("renderCostByUsage", "usageTable")):
        body = _js_function(html, name)
        assert f"{builder}(section, today)" in body and "paintTable(table, built)" in body
        assert "_setTodayNote(table, built.hasToday || Boolean(section.error))" in body
        assert "periodText(section, today)" in body
