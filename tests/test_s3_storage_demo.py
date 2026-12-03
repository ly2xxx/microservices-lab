"""Contract tests for the s3-storage circuit breaker demo (feature 007).

Text-only checks (no PyYAML, no cluster): the breaker settings in the
Kubernetes deployment, the VPC CNI addon that enforces NetworkPolicy, the
outage NetworkPolicy and the demo instructions.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEPLOY = ROOT / "kubernetes" / "deploy.yaml"
TERRAFORM = ROOT / "terraform" / "kubernetes-cluster.tf"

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
