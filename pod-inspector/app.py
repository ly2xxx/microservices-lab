"""Pod inspector: a read-only web page for browsing Kubernetes namespaces, pods and pod logs.

Standard library only. Run it in a pod (service-account token and CA) or locally after `kubectl proxy`:

    K8S_API_URL=http://127.0.0.1:8001 python3 pod-inspector/app.py

It only sends GET requests to the Kubernetes API. Its AWS cost audit (/api/audit) is in audit.py and aws.py,
read-only too. See README.md beside this file.
"""
from __future__ import annotations

import base64
import hmac
import json
import logging
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # jsonlog.py sits beside this file (the ConfigMap)
import jsonlog  # noqa: E402

LOGGER = logging.getLogger("pod-inspector")
from dataclasses import dataclass, field
from pathlib import Path

SA_DIR = "/var/run/secrets/kubernetes.io/serviceaccount"
TIMEOUT_SECONDS = 15
_NAME_RE = re.compile(r"^[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?$")  # Kubernetes object and namespace names
_REGION_RE = re.compile(r"[a-z]{2}(-[a-z]+)+-[0-9]")  # eu-west-1, ap-east-1, us-gov-west-1
AUDIT_CACHE_SECONDS = 3600  # Cost Explorer charges $0.01 per request


# ---------------------------------------------------------------- settings

@dataclass
class Settings:
    port: int
    token: str
    api_url: str
    token_file: str
    ca_file: str
    audit_regions: list = field(default_factory=lambda: ["eu-west-1"])


def _audit_regions(value) -> list:
    regions = [entry.strip() for entry in (value or "").split(",") if entry.strip()]
    for entry in regions:
        if not _REGION_RE.fullmatch(entry):
            raise ValueError(f"invalid AUDIT_REGIONS entry: {entry}")
    return regions or ["eu-west-1"]


def load_settings(env) -> Settings:
    default_api = f"https://{env.get('KUBERNETES_SERVICE_HOST', '')}:{env.get('KUBERNETES_SERVICE_PORT', '')}"
    return Settings(
        port=int(env.get("PORT", "8080")),
        token=env.get("INSPECTOR_TOKEN", ""),
        api_url=env.get("K8S_API_URL", default_api),
        token_file=env.get("K8S_TOKEN_FILE", f"{SA_DIR}/token"),
        ca_file=env.get("K8S_CA_FILE", f"{SA_DIR}/ca.crt"),
        audit_regions=_audit_regions(env.get("AUDIT_REGIONS")),
    )


# ---------------------------------------------------------------- Kubernetes API client

class KubeError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class KubeClient:
    """GET-only client. The token file is read on every call, because service-account tokens rotate."""

    def __init__(self, api_url, token_file, ca_file) -> None:
        self.api_url = api_url.rstrip("/")
        self.token_file = token_file
        self.ca_file = ca_file

    def get_json(self, path):
        return json.loads(self._get(path).decode("utf-8"))

    def get_text(self, path):
        return self._get(path).decode("utf-8", "replace")

    def _get(self, path) -> bytes:
        request = urllib.request.Request(self.api_url + path, method="GET")
        token = _read_file(self.token_file)
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            context = None
            if self.api_url.startswith("https://"):
                ca = self.ca_file if self.ca_file and os.path.isfile(self.ca_file) else None
                context = ssl.create_default_context(cafile=ca)  # a bad CA file is an OSError (ssl.SSLError)
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS, context=context) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            raise KubeError(exc.code, _error_message(exc)) from None
        except (urllib.error.URLError, OSError) as exc:
            raise KubeError(502, f"Kubernetes API unreachable: {getattr(exc, 'reason', exc)}") from None


def _read_file(path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8").strip() if path else ""
    except OSError:
        return ""


def _error_message(exc) -> str:
    body = exc.read().decode("utf-8", "replace")
    try:
        data = json.loads(body)
        if isinstance(data, dict) and (data.get("message") or data.get("error")):
            return str(data.get("message") or data.get("error"))
    except ValueError:
        pass
    return body.strip() or str(exc)


# ---------------------------------------------------------------- pod summaries

def summarize_pod(pod) -> dict:
    """One row of `kubectl get pods`: status is the first container's waiting/terminated reason, else the pod's."""
    metadata = pod.get("metadata") or {}
    spec = pod.get("spec") or {}
    status = pod.get("status") or {}
    containers = [c.get("name", "") for c in spec.get("containers") or []]
    statuses = status.get("containerStatuses") or []
    reason = ""
    if statuses:
        state = statuses[0].get("state") or {}
        reason = (state.get("waiting") or {}).get("reason") or (state.get("terminated") or {}).get("reason") or ""
    ready = sum(1 for cs in statuses if cs.get("ready") is True)
    return {
        "name": metadata.get("name", ""),
        "status": reason or status.get("reason") or status.get("phase") or "",
        "ready": f"{ready}/{len(containers) if containers else len(statuses)}",
        "restarts": sum(int(cs.get("restartCount") or 0) for cs in statuses),
        "node": spec.get("nodeName") or "",
        "created": metadata.get("creationTimestamp") or "",
        "containers": containers,
    }


# ---------------------------------------------------------------- the web server

class _BadRequest(Exception):
    pass


def _name(params, key) -> str:
    value = params.get(key, [None])[0]
    if value is None or not _NAME_RE.fullmatch(value):
        raise _BadRequest(f"{key} is missing or not a valid Kubernetes name")
    return value


def make_handler(client, settings, page, audit=None):
    routes = {}
    audit_lock = threading.Lock()
    audit_cache = {"report": None, "generated_at": None}

    def route(path):
        def register(func):
            routes[path] = func
            return func
        return register

    @route("/healthz")
    def healthz(handler, params):
        handler._send(200, b"ok", "text/plain; charset=utf-8")

    @route("/")
    def index(handler, params):
        handler._send(200, page.encode("utf-8"), "text/html; charset=utf-8")

    @route("/api/namespaces")
    def namespaces(handler, params):
        data = client.get_json("/api/v1/namespaces")
        names = sorted((item.get("metadata") or {}).get("name", "") for item in data.get("items") or [])
        handler._send_json(200, {"namespaces": names})

    @route("/api/pods")
    def pods(handler, params):
        namespace = _name(params, "namespace")
        data = client.get_json(f"/api/v1/namespaces/{namespace}/pods")
        summaries = sorted((summarize_pod(item) for item in data.get("items") or []), key=lambda p: p["name"])
        handler._send_json(200, {"pods": summaries})

    @route("/api/logs")
    def logs(handler, params):
        namespace, pod, container = (_name(params, key) for key in ("namespace", "pod", "container"))
        tail = params.get("tail", ["500"])[0]
        if not (tail.isascii() and tail.isdigit() and 1 <= int(tail) <= 5000):
            raise _BadRequest("tail must be a whole number from 1 to 5000")
        previous = params.get("previous", [None])[0]
        if previous not in (None, "1", "true"):
            raise _BadRequest("previous must be 1 or true when given")
        path = f"/api/v1/namespaces/{namespace}/pods/{pod}/log?container={container}&tailLines={int(tail)}&timestamps=true"
        if previous:
            path += "&previous=true"
        handler._send(200, client.get_text(path).encode("utf-8"), "text/plain; charset=utf-8")

    @route("/api/audit")
    def audit_route(handler, params):
        # The AWS cost audit runs only on request, one run at a time, and is kept for an hour (refresh=1 forces).
        if audit is None:
            handler._send_json(503, {"error": "audit not configured"})
            return
        if any(value != "1" for value in params.get("refresh", [])):
            raise _BadRequest("refresh must be 1")
        with audit_lock:
            report, generated_at = audit_cache["report"], audit_cache["generated_at"]
            fresh = report is not None and time.time() - generated_at < AUDIT_CACHE_SECONDS
            if fresh and "refresh" not in params:
                cached, age = True, max(0, int(time.time() - generated_at))
            else:
                try:
                    report = audit()
                except Exception as exc:  # noqa: BLE001 - run_audit keeps errors per section; this is a last resort
                    handler._send_json(502, {"error": f"audit failed: {exc}"})
                    return
                audit_cache.update(report=report, generated_at=time.time())
                cached, age = False, 0
        handler._send_json(200, {**report, "cached": cached, "age_seconds": age})

    class Handler(BaseHTTPRequestHandler):
        server_version = "pod-inspector"
        sys_version = ""

        def __getattr__(self, name):
            # BaseHTTPRequestHandler looks up do_<METHOD>; every method goes through _handle (non-GET -> 405).
            if name.startswith("do_"):
                return lambda: self._handle(name[3:])
            raise AttributeError(name)

        def _handle(self, method):
            parts = urllib.parse.urlsplit(self.path)
            if parts.path != "/healthz" and settings.token and not self._authorized():
                self._send_json(401, {"error": "login required"},
                                {"WWW-Authenticate": 'Basic realm="pod-inspector"'})
                return
            if method != "GET":
                self._send_json(405, {"error": "method not allowed"})
                return
            func = routes.get(parts.path)
            if func is None:
                self._send_json(404, {"error": "not found"})
                return
            try:
                func(self, urllib.parse.parse_qs(parts.query, keep_blank_values=True))
            except _BadRequest as exc:
                self._send_json(400, {"error": str(exc)})
            except KubeError as exc:
                self._send_json(exc.status if 400 <= exc.status <= 404 else 502, {"error": exc.message})

        def _authorized(self) -> bool:
            header = self.headers.get("Authorization", "")
            if not header.startswith("Basic "):
                return False
            try:
                decoded = base64.b64decode(header[6:].strip(), validate=True).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                return False
            _, sep, password = decoded.partition(":")
            return bool(sep) and hmac.compare_digest(password.encode("utf-8"), settings.token.encode("utf-8"))

        def _send(self, status: int, body: bytes, content_type: str, extra_headers: dict[str, str] | None = None):
            self._last_status = status
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, value in (extra_headers or {}).items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _send_json(self, status: int, obj, extra_headers: dict[str, str] | None = None):
            self._send(status, json.dumps(obj).encode("utf-8"), "application/json", extra_headers)

        def handle_one_request(self) -> None:
            self._t0 = time.perf_counter()
            self._request_id = None
            self._status = 0
            super().handle_one_request()

        def send_response(self, code: int, message: str | None = None) -> None:
            self._status = code
            super().send_response(code, message)  # logs through log_message, which picks the request id
            request_id = getattr(self, "_request_id", None)
            if request_id is not None:
                self.send_header("X-Request-Id", request_id)

        def log_message(self, format: str, *args) -> None:
            # One JSON line per request: method, path without the query, status, duration, request id.
            path = urllib.parse.urlsplit(getattr(self, "path", "")).path
            request_id = getattr(self, "_request_id", None)
            if request_id is None:
                incoming = self.headers.get("X-Request-Id") if getattr(self, "headers", None) else None
                if incoming and jsonlog.REQUEST_ID_RE.fullmatch(incoming):
                    request_id = incoming
                else:
                    request_id = jsonlog.new_request_id()
                self._request_id = request_id
            duration_ms = round((time.perf_counter() - getattr(self, "_t0", time.perf_counter())) * 1000, 3)
            status = getattr(self, "_status", 0)
            level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO  # as the UI
            LOGGER.log(level, "request", extra={"request_id": request_id, "method": getattr(self, "command", "-"),
                                                "path": path, "status": status, "duration_ms": duration_ms})

    return Handler


def main() -> None:
    jsonlog.setup("pod-inspector")
    settings = load_settings(os.environ)
    page = Path(__file__).with_name("index.html").read_text(encoding="utf-8")
    client = KubeClient(settings.api_url, settings.token_file, settings.ca_file)

    def run_cost_audit():
        # Imported here, so the page still serves pods and logs if the AWS modules are missing.
        from datetime import datetime, timezone

        from audit import run_audit
        from aws import AwsClient
        return run_audit(AwsClient(os.environ), settings.audit_regions, datetime.now(timezone.utc).date())

    handler = make_handler(client, settings, page, run_cost_audit)
    server = ThreadingHTTPServer(("0.0.0.0", settings.port), handler)
    LOGGER.info(f"pod-inspector listening on port {settings.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
