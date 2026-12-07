"""The pod inspector app (pod-inspector epic, piece 1).

The app and a fake Kubernetes API both run on 127.0.0.1 ephemeral ports: no cluster, no other network.
"""
import importlib.util
import json
import socket
import sys
import threading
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
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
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
