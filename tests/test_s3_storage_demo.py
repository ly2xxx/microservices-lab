"""Contract tests for the s3-storage circuit breaker demo (feature 007).

Text-only checks (no PyYAML, no cluster): the breaker settings in the
Kubernetes deployment, the VPC CNI addon that enforces NetworkPolicy, the
outage NetworkPolicy and the demo instructions.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEPLOY = ROOT / "flixtube" / "deploy" / "flixtube.yaml"
TERRAFORM = ROOT / "terraform" / "kubernetes-cluster.tf"
POLICY = ROOT / "s3-storage" / "demo" / "s3-outage-networkpolicy.yaml"
DEMO_README = ROOT / "s3-storage" / "demo" / "README.md"
ROOT_README = ROOT / "README.md"

VPC_CNI_BLOCK = '''resource "aws_eks_addon" "vpc_cni" {
  cluster_name                = aws_eks_cluster.cluster.name
  addon_name                  = "vpc-cni"
  configuration_values        = jsonencode({ enableNetworkPolicy = "true" })
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "OVERWRITE"
}'''


def _read(path: pathlib.Path) -> str:
    assert path.exists(), f"{path} is missing"
    text = path.read_text()
    assert text.strip(), f"{path} is empty"
    return text


def test_deploy_has_literal_circuit_breaker_env_values():
    text = _read(DEPLOY)
    start = text.index("        - name: s3-storage")
    end = text.index("\n---", start)
    block = text[start:end]

    assert re.findall(r"^\s{12}- name: ([A-Z0-9_]+)$", block, re.MULTILINE) == [
        "PORT",
        "AWS_REGION",
        "S3_BUCKET",
        "S3_KEY_PREFIX",
        "CB_FAILURE_THRESHOLD",
        "CB_RESET_TIMEOUT_MS",
        "S3_CONNECTION_TIMEOUT_MS",
        "S3_REQUEST_TIMEOUT_MS",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
    ]
    for name, value in (
        ("CB_FAILURE_THRESHOLD", "5"),
        ("CB_RESET_TIMEOUT_MS", "15000"),
        ("S3_CONNECTION_TIMEOUT_MS", "1000"),
        ("S3_REQUEST_TIMEOUT_MS", "3000"),
    ):
        assert f'- name: {name}\n              value: "{value}"' in block, name
    assert block.count("name: s3-storage-secrets") == 2
    assert "secretKeyRef:" in block


def test_terraform_enables_vpc_cni_network_policy():
    text = _read(TERRAFORM)
    start = text.index('resource "aws_eks_addon" "vpc_cni" {')
    end = text.index("\n}", start) + len("\n}")
    block = text[start:end]

    assert block == VPC_CNI_BLOCK
    assert re.search(r"^\s*version\s*=", block, re.MULTILINE) is None


def test_network_policy_shape_and_dns_only_egress():
    text = _read(POLICY)
    assert text.startswith("#")
    comment = text[:text.index("apiVersion:")]

    assert "apiVersion: networking.k8s.io/v1" in text
    assert "kind: NetworkPolicy" in text
    assert "metadata:\n  name: s3-storage-outage" in text
    assert "podSelector:\n    matchLabels:\n      app: s3-storage" in text

    policy_types = text[text.index("  policyTypes:"):text.index("  egress:")]
    assert re.findall(r"^\s+- (\w+)$", policy_types, re.MULTILINE) == ["Egress"]

    egress = text[text.index("  egress:"):]
    assert egress.count("    - ports:") == 1
    assert re.findall(r"- protocol: ([A-Z]+)\n\s+port: (\d+)", egress) == [("UDP", "53"), ("TCP", "53")]

    assert "S3 becoming unreachable" in comment
    assert "egress to DNS only" in comment
    assert "kubectl apply -f s3-storage/demo/s3-outage-networkpolicy.yaml" in comment
    assert "kubectl delete -f s3-storage/demo/s3-outage-networkpolicy.yaml" in comment


def test_required_demo_files_exist_and_are_not_empty():
    for path in (POLICY, DEMO_README):
        assert path.exists(), f"{path} is missing"
        assert path.read_text().strip(), f"{path} is empty"


def test_demo_readme_documents_network_policy_outage():
    text = _read(DEMO_README)
    for required in (
        "s3-outage-networkpolicy.yaml",
        "kubectl apply -f",
        "kubectl delete -f",
        "/health/circuit",
        "CLOSED",
        "OPEN",
        "HALF_OPEN",
        "fig. 11.16",
        "vpc-cni",
        "--configuration-values '{\"enableNetworkPolicy\":\"true\"}'",
        "kubectl logs -f deploy/s3-storage",
        "kubectl port-forward svc/video-storage 8080:80",
        "curl localhost:8080/health/circuit",
        "curl -r 0-1023 -w \"%{http_code} %{time_total}s\"",
        "5d9e690ad76fe06a3d7ae416",
        "206",
        "500",
        "503",
        "~1 s",
        "~3 s",
        "15 s",
    ):
        assert required in text, required
    for row in (
        "| Step | Action | Expected result |",
        "| 1 | Normal request | `206`",
        "| 2 | Apply the outage policy",
        "| 3 | First five failures",
        "| 4 | Breaker opens",
        "| 5 | Trial request",
        "| 6 | Delete the policy",
        "| 7 | Normal request again | `206`",
    ):
        assert row in text, row


def test_root_readme_links_to_demo_readme():
    text = _read(ROOT_README)
    assert "](s3-storage/demo/README.md)" in text
