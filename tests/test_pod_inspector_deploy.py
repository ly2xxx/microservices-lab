"""The pod inspector's deployment (pod-inspector epic, piece 2): docs, manifests, scripts and workflow steps.

Offline: manifests, docs and workflows are read as text; scripts run with fake kubectl and aws on PATH.
"""
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _row(text: str, name: str) -> str:
    for line in text.splitlines():
        if re.match(r"^\|\s*`?" + re.escape(name) + r"`?\s*\|", line):
            return line
    raise AssertionError(f"no row for {name}")


# ---------------------------------------------------------------- docs

def test_readme_has_pod_inspector_section():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "## Pod inspector" in text
    for part in ("kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80", "LITELLM_MASTER_KEY",
                 "http://127.0.0.1:8080/", "python3 pod-inspector/app.py", "pod-inspector/README.md", "internet-facing"):
        assert part in text, part


def test_settings_doc_documents_pod_inspector():
    doc = (ROOT / "docs" / "settings.md").read_text(encoding="utf-8")
    for name in ("LITELLM_MASTER_KEY", "DEPLOY_PROFILE", "PORT"):
        assert "pod-inspector" in _row(doc, name), name
    for name in ("INSPECTOR_TOKEN", "K8S_API_URL", "K8S_TOKEN_FILE", "K8S_CA_FILE"):
        assert "pod-inspector" in _row(doc, name), name


def test_settings_doc_allows_pod_inspector_user():
    assert '"pod-inspector"' in (ROOT / "tests" / "test_settings_doc.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- manifests

IMAGE = "python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e"


def _text(name: str) -> str:
    return (ROOT / "kubernetes" / name).read_text(encoding="utf-8")


def _manifest(name: str) -> list:
    yaml = pytest.importorskip("yaml")  # not installed in every environment; the text test below always runs
    return [d for d in yaml.safe_load_all(_text(name)) if d]


def test_manifests_as_text_read_only_rbac_pinned_image_and_internet_facing_nlb():
    text = _text("pod-inspector.yaml")
    verbs = re.findall(r"^\s*verbs:\s*(.+)$", text, re.MULTILINE)
    assert verbs == ['["get", "list"]', '["get"]']
    assert re.findall(r"^\s*resources:\s*(\[.+)$", text, re.MULTILINE) == ['["namespaces", "pods"]', '["pods/log"]']
    for line in (f"image: {IMAGE}", 'command: ["python", "-B", "/app/app.py"]', 'pod-inspector/app-checksum: "__APP_CHECKSUM__"',
                 "serviceAccountName: pod-inspector", "runAsNonRoot: true", "readOnlyRootFilesystem: true",
                 "allowPrivilegeEscalation: false", "type: ClusterIP", "name: pod-inspector-app"):
        assert line in text, line
    public = _text("pod-inspector-public.yaml")
    for line in ("name: pod-inspector-public", "namespace: pod-inspector", "type: LoadBalancer",
                 "service.beta.kubernetes.io/aws-load-balancer-type: nlb",
                 "service.beta.kubernetes.io/aws-load-balancer-scheme: internet-facing"):
        assert line in public, line


def _find(docs, kind, name=None) -> dict:
    for doc in docs:
        if doc["kind"] == kind and (name is None or doc["metadata"]["name"] == name):
            return doc
    raise AssertionError(f"no {kind} {name}")


def test_pod_inspector_manifest_has_expected_resources():
    pairs = {(d["kind"], d["metadata"]["name"]) for d in _manifest("pod-inspector.yaml")}
    assert pairs == {("Namespace", "pod-inspector"), ("ServiceAccount", "pod-inspector"), ("ClusterRole", "pod-inspector"),
                     ("ClusterRoleBinding", "pod-inspector"), ("Deployment", "pod-inspector"), ("Service", "pod-inspector")}
    namespaced = [d for d in _manifest("pod-inspector.yaml") if d["kind"] not in ("Namespace", "ClusterRole", "ClusterRoleBinding")]
    assert all(d["metadata"]["namespace"] == "pod-inspector" for d in namespaced)


def test_pod_inspector_clusterrole_grants_only_get_and_list():
    rules = _find(_manifest("pod-inspector.yaml"), "ClusterRole", "pod-inspector")["rules"]
    flat = {(tuple(r["apiGroups"]), tuple(r["resources"]), tuple(sorted(r["verbs"]))) for r in rules}
    assert flat == {(("",), ("namespaces", "pods"), ("get", "list")), (("",), ("pods/log",), ("get",))}
    binding = _find(_manifest("pod-inspector.yaml"), "ClusterRoleBinding", "pod-inspector")
    assert binding["roleRef"] == {"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": "pod-inspector"}
    assert binding["subjects"] == [{"kind": "ServiceAccount", "name": "pod-inspector", "namespace": "pod-inspector"}]


def _deployment() -> dict:
    return _find(_manifest("pod-inspector.yaml"), "Deployment", "pod-inspector")


def test_pod_inspector_deployment_spec():
    deployment = _deployment()
    spec, template = deployment["spec"], deployment["spec"]["template"]
    assert spec["replicas"] == 1 and spec["selector"]["matchLabels"] == {"app": "pod-inspector"}
    assert template["metadata"]["labels"] == {"app": "pod-inspector"}
    assert template["metadata"]["annotations"]["pod-inspector/app-checksum"] == "__APP_CHECKSUM__"
    assert template["spec"]["serviceAccountName"] == "pod-inspector"
    [container] = template["spec"]["containers"]
    assert container["image"] == IMAGE and container["command"] == ["python", "-B", "/app/app.py"]
    assert [p["containerPort"] for p in container["ports"]] == [8080]
    assert container["env"] == [{"name": "INSPECTOR_TOKEN",
                                 "valueFrom": {"secretKeyRef": {"name": "pod-inspector", "key": "token"}}}]
    assert container["volumeMounts"] == [{"name": "app", "mountPath": "/app", "readOnly": True}]
    for probe in ("readinessProbe", "livenessProbe"):
        assert container[probe]["httpGet"] == {"path": "/healthz", "port": 8080}
    assert template["spec"]["volumes"] == [{"name": "app", "configMap": {"name": "pod-inspector-app"}}]


def test_pod_inspector_deployment_security_and_resources():
    pod = _deployment()["spec"]["template"]
    assert pod["spec"]["securityContext"]["runAsNonRoot"] is True and pod["spec"]["securityContext"]["runAsUser"] == 65534
    [container] = pod["spec"]["containers"]
    security = container["securityContext"]
    assert security["readOnlyRootFilesystem"] is True and security["allowPrivilegeEscalation"] is False
    assert security["capabilities"]["drop"] == ["ALL"]
    assert container["resources"] == {"requests": {"cpu": "25m", "memory": "48Mi"}, "limits": {"memory": "128Mi"}}
    assert pod["metadata"]["annotations"]["pod-inspector/app-checksum"] == "__APP_CHECKSUM__"


def test_pod_inspector_clusterip_service():
    service = _find(_manifest("pod-inspector.yaml"), "Service", "pod-inspector")["spec"]
    assert service["type"] == "ClusterIP" and service["selector"] == {"app": "pod-inspector"}
    assert [(p["port"], p["targetPort"]) for p in service["ports"]] == [(80, 8080)]


def test_pod_inspector_public_service_manifest():
    [service] = _manifest("pod-inspector-public.yaml")
    assert (service["kind"], service["metadata"]["name"], service["metadata"]["namespace"]) == (
        "Service", "pod-inspector-public", "pod-inspector")
    spec = service["spec"]
    assert spec["type"] == "LoadBalancer" and spec["selector"] == {"app": "pod-inspector"}
    assert (spec["ports"][0]["port"], spec["ports"][0]["targetPort"]) == (80, 8080)
    annotations = service["metadata"]["annotations"]
    assert annotations["service.beta.kubernetes.io/aws-load-balancer-type"] == "nlb"
    assert annotations["service.beta.kubernetes.io/aws-load-balancer-scheme"] == "internet-facing"
