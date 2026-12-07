"""Pod inspector: a read-only web page for browsing Kubernetes namespaces, pods and pod logs.

Standard library only. Run it in a pod (service-account token and CA) or locally after `kubectl proxy`:

    K8S_API_URL=http://127.0.0.1:8001 python3 pod-inspector/app.py

It only sends GET requests to the Kubernetes API. See README.md beside this file.
"""
from __future__ import annotations

import base64
import hmac
import json
import os
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

SA_DIR = "/var/run/secrets/kubernetes.io/serviceaccount"
TIMEOUT_SECONDS = 15


# ---------------------------------------------------------------- settings

@dataclass
class Settings:
    port: int
    token: str
    api_url: str
    token_file: str
    ca_file: str


def load_settings(env) -> Settings:
    default_api = f"https://{env.get('KUBERNETES_SERVICE_HOST', '')}:{env.get('KUBERNETES_SERVICE_PORT', '')}"
    return Settings(
        port=int(env.get("PORT", "8080")),
        token=env.get("INSPECTOR_TOKEN", ""),
        api_url=env.get("K8S_API_URL", default_api),
        token_file=env.get("K8S_TOKEN_FILE", f"{SA_DIR}/token"),
        ca_file=env.get("K8S_CA_FILE", f"{SA_DIR}/ca.crt"),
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
        context = None
        if self.api_url.startswith("https://"):
            ca = self.ca_file if self.ca_file and os.path.isfile(self.ca_file) else None
            context = ssl.create_default_context(cafile=ca)
        try:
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
