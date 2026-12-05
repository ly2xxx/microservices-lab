"""LiteLLM gateway, piece 3: the manifest, its apply script (fake kubectl) and the deploy step."""
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = REPO_ROOT / "kubernetes" / "litellm.yaml"
IMAGE = "ghcr.io/berriai/litellm@sha256:3c608333c550304e7fbfa2bcfc0cb9d6a901bba99d9b797d0ea1e3dcb268ed6f"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def manifest_documents(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?m)^---\s*$", text) if part.strip() and "kind:" in part]


def document(text: str, kind: str, name: str) -> str:
    for doc in manifest_documents(text):
        if re.search(rf"^kind: {kind}$", doc, re.M) and re.search(rf"^  name: {re.escape(name)}$", doc, re.M):
            return doc
    raise AssertionError(f"missing {kind}/{name}")


def deployment() -> str:
    return document(read(MANIFEST), "Deployment", "litellm")


def test_manifest_has_llm_namespace():
    doc = document(read(MANIFEST), "Namespace", "llm")
    assert "apiVersion: v1" in doc and "name: llm" in doc


def test_manifest_configmap_aliases_and_master_key():
    doc = document(read(MANIFEST), "ConfigMap", "litellm-config")
    assert "config.yaml: |" in doc and doc.count("model_name:") == 2
    for part in ("model_name: scorecard-vision", "model_name: summary", "model: ollama_chat/${LITELLM_SCORECARD_MODEL}",
                 "model: ollama_chat/${LITELLM_SUMMARY_MODEL}", "master_key: os.environ/LITELLM_MASTER_KEY"):
        assert part in doc
    assert doc.count("api_base: https://ollama.com") == 2 and doc.count("api_key: os.environ/OLLAMA_API_KEY") == 2


def test_manifest_deployment_replicas_image_args_and_secret():
    doc = deployment()
    assert "replicas: 1" in doc and f"image: {IMAGE}" in doc
    assert re.search(r"args:\n\s+- --config\n\s+- /app/config.yaml\n\s+- --port\n\s+- \"4000\"", doc)
    assert re.search(r"envFrom:\n\s+- secretRef:\n\s+name: litellm-secrets", doc)


def test_manifest_deployment_volumes_and_mounts():
    doc = deployment()
    for part in ("mountPath: /app/config.yaml", "subPath: config.yaml", "readOnly: true", "name: litellm-config",
                 "key: config.yaml", "emptyDir: {}", "mountPath: /tmp"):
        assert part in doc


def test_manifest_deployment_security_contexts():
    doc = deployment()
    for part in ("runAsNonRoot: true", "type: RuntimeDefault", "readOnlyRootFilesystem: true",
                 "allowPrivilegeEscalation: false", "drop:\n                - ALL"):
        assert part in doc


def test_manifest_deployment_resources():
    doc = deployment()
    assert re.search(r"requests:\n\s+cpu: 100m\n\s+memory: 1Gi", doc)
    assert re.search(r"limits:\n\s+memory: 1536Mi", doc) and not re.search(r"limits:\n\s+cpu:", doc)


def test_manifest_deployment_probes():
    doc = deployment()
    assert re.search(r"readinessProbe:\n\s+httpGet:\n\s+path: /health/readiness\n\s+port: 4000", doc)
    assert re.search(r"livenessProbe:\n\s+httpGet:\n\s+path: /health/liveliness\n\s+port: 4000", doc)


def test_manifest_service_cluster_ip_and_selector():
    doc = document(read(MANIFEST), "Service", "litellm")
    for part in ("type: ClusterIP", "app: litellm", "port: 4000", "targetPort: 4000"):
        assert part in doc


def test_manifest_networkpolicy_ingress_rules():
    doc = document(read(MANIFEST), "NetworkPolicy", "litellm")
    assert re.search(r"podSelector:\n\s+matchLabels:\n\s+app: litellm", doc)
    assert re.search(r"policyTypes:\n\s+- Ingress", doc) and "Egress" not in doc  # it must still reach ollama.com
    assert doc.count("namespaceSelector:") == 2 and re.findall(r"port: (\d+)", doc) == ["4000"]
    for part in ("protocol: TCP", "app.kubernetes.io/part-of: gco-dev", "kubernetes.io/metadata.name: llm"):
        assert part in doc


def test_manifest_has_no_public_service():
    text = read(MANIFEST)
    assert "LoadBalancer" not in text and "NodePort" not in text and "kind: Ingress" not in text
