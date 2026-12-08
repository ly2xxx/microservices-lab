"""AWS assist UI's deployment (aws-assist-ui epic, piece 3): Terraform, manifests, scripts, workflow and docs.

Offline: files are read as text; scripts run with a fake kubectl on PATH.
"""
import base64
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
ACTIONS = ["ec2:DescribeAddresses", "ec2:DescribeInstances", "ec2:DescribeNatGateways", "ec2:DescribeNetworkInterfaces",
           "ec2:DescribeVolumes", "elasticloadbalancing:DescribeLoadBalancers", "elasticloadbalancing:DescribeTags",
           "elasticloadbalancing:DescribeTargetGroups", "elasticloadbalancing:DescribeTargetHealth", "eks:ListClusters"]


def _read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def _resource_block(text: str, resource_type: str, name: str) -> str:
    start = text.index(f'resource "{resource_type}" "{name}" {{')
    depth = 0
    for i in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0 and text[i] == "}":
            return text[start:i + 1]
    raise AssertionError(f"unterminated {resource_type}.{name}")


def _attr(block: str, name: str) -> str:
    return re.search(rf"^\s*{re.escape(name)}\s*=\s*(.+)$", block, re.M).group(1).strip()


def _actions(block: str) -> list:
    return re.findall(r'"([a-z0-9]+:[A-Za-z]+)"', re.search(r"Action\s*=\s*\[(.*?)\]", block, re.S).group(1))


def _assume(block: str) -> str:
    return " ".join(re.search(r"assume_role_policy = jsonencode\((.*?)\n  \}\)", block, re.S).group(1).split())


# ---------------------------------------------------------------- Terraform

def test_aws_assist_ui_terraform_role():
    iam = _read("terraform/iam.tf")
    role = _resource_block(iam, "aws_iam_role", "aws_assist_ui")
    assert _attr(role, "name") == '"${var.app_name}-aws-assist-ui-role"'
    assert _assume(role) == _assume(_resource_block(iam, "aws_iam_role", "pod_inspector"))


def test_aws_assist_ui_policy_actions_exact():
    policy = _resource_block(_read("terraform/iam.tf"), "aws_iam_role_policy", "aws_assist_ui")
    assert _attr(policy, "role") == "aws_iam_role.aws_assist_ui.id"
    assert _actions(policy) == ACTIONS and len(ACTIONS) == 10
    assert 'Resource = "*"' in policy and policy.count("Action") == 1


def test_aws_assist_ui_pod_identity():
    iam = _read("terraform/iam.tf")
    association = _resource_block(iam, "aws_eks_pod_identity_association", "aws_assist_ui")
    assert _attr(association, "namespace") == '"aws-assist"'
    assert _attr(association, "service_account") == '"aws-assist-ui"'
    assert _attr(association, "role_arn") == "aws_iam_role.aws_assist_ui.arn"
    pod_inspector = _resource_block(iam, "aws_eks_pod_identity_association", "pod_inspector")
    assert _attr(association, "cluster_name") == _attr(pod_inspector, "cluster_name")
    assert "depends_on = [aws_eks_addon.pod_identity]" in association


def test_policy_actions_match_the_calls_graph_makes():
    # A new kind of resource in the diagram can't ship without its IAM action.
    code = _read("aws-assist-ui/graph.py")
    ec2 = set(re.findall(r'_query_ec2_pages\(client, region, "(\w+)"', code))
    elb = set(re.findall(r'_query_elb_pages\(client, region, "(\w+)"', code))
    if "_fetch_tags(" in code:
        elb.add("DescribeTags")
    calls = {f"ec2:{a}" for a in ec2} | {f"elasticloadbalancing:{a}" for a in elb}
    if 'client.rest("eks", region, path)' in code and '"/clusters"' in code:
        calls.add("eks:ListClusters")
    assert calls == set(ACTIONS), calls ^ set(ACTIONS)


# ---------------------------------------------------------------- manifests (text: PyYAML isn't on every runner)

def _docs(path: str) -> list:
    return [d for d in re.split(r"^---\s*$", _read(path), flags=re.M) if re.search(r"^kind:", d, re.M)]


def _doc(text_or_path: str, kind: str, name: str) -> str:
    docs = _docs(text_or_path)
    for d in docs:
        if re.search(rf"^kind: {kind}$", d, re.M) and re.search(rf"^  name: {re.escape(name)}$", d, re.M):
            return d
    raise AssertionError(f"no {kind} {name}")


def _line(text: str, prefix: str) -> str:
    return next(line.strip() for line in text.splitlines() if line.strip().startswith(prefix))


MANIFEST = "kubernetes/aws-assist-ui.yaml"


def test_aws_assist_ui_namespace_and_service_account():
    assert _doc(MANIFEST, "Namespace", "aws-assist")
    sa = _doc(MANIFEST, "ServiceAccount", "aws-assist-ui")
    assert "namespace: aws-assist" in sa


def test_aws_assist_ui_deployment_env_and_command():
    d = _doc(MANIFEST, "Deployment", "aws-assist-ui")
    for part in ("namespace: aws-assist", "replicas: 1", "app: aws-assist-ui", 'checksum/config: "__CHECKSUM__"',
                 "serviceAccountName: aws-assist-ui", 'command: ["python", "-B", "/app/app.py"]', "- containerPort: 8080",
                 "mountPath: /app", "readOnly: true", "name: aws-assist-ui-app"):
        assert part in d, part
    assert re.search(r"- name: ASSIST_UI_TOKEN\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: aws-assist-ui\n\s+key: token\n", d)
    assert re.search(r"- name: REGIONS\n\s+value: \"__REGIONS__\"\n", d)
    for probe in ("readinessProbe", "livenessProbe"):
        assert re.search(probe + r":\n\s+httpGet:\n\s+path: /healthz\n\s+port: 8080\n", d), probe


def test_aws_assist_ui_deployment_security_context():
    d = _doc(MANIFEST, "Deployment", "aws-assist-ui")
    for part in ("runAsNonRoot: true", "runAsUser: 65534", "readOnlyRootFilesystem: true",
                 "allowPrivilegeEscalation: false", 'drop: ["ALL"]'):
        assert part in d, part


def test_aws_assist_ui_has_no_kubernetes_rbac():
    text = _read(MANIFEST)
    for kind in ("Role", "ClusterRole", "RoleBinding", "ClusterRoleBinding"):
        assert not re.search(rf"^kind: {kind}$", text, re.M), kind
    assert "automountServiceAccountToken" not in text  # Pod Identity needs the service account's projected token


def test_aws_assist_ui_clusterip_service():
    s = _doc(MANIFEST, "Service", "aws-assist-ui")
    for part in ("type: ClusterIP", "app: aws-assist-ui", "port: 80", "targetPort: 8080", "namespace: aws-assist"):
        assert part in s, part


def test_aws_assist_ui_public_service():
    public = _doc("kubernetes/aws-assist-ui-public.yaml", "Service", "aws-assist-ui-public")
    pod_inspector = _doc("kubernetes/pod-inspector-public.yaml", "Service", "pod-inspector-public")
    annotations = lambda d: re.search(r"annotations:\n((?:    .+\n)+)", d).group(1)  # noqa: E731
    assert annotations(public) == annotations(pod_inspector)
    for part in ("namespace: aws-assist", "type: LoadBalancer", "app: aws-assist-ui", "port: 80", "targetPort: 8080"):
        assert part in public, part


def test_aws_assist_ui_uses_pod_inspector_image():
    assert _line(_read(MANIFEST), "image:") == _line(_read("kubernetes/pod-inspector.yaml"), "image:")
