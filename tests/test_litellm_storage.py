"""LiteLLM console, piece 2: the EBS CSI driver in Terraform, and the destroy job's LiteLLM and volume clean-up."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def read(path: str | Path) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def block(text: str, header: str) -> str:
    """The HCL block that starts with ``header``, through its matching closing brace."""
    start = text.index(header)
    depth, index = 0, text.index("{", start)
    while True:
        char = text[index]
        depth += char == "{"
        depth -= char == "}"
        if depth == 0:
            return text[start:index + 1]
        index += 1


def _compact(text: str) -> str:
    return " ".join(text.split())


# ---------------------------------------------------------------- Terraform

def test_terraform_ebs_csi_addon():
    addon = _compact(block(read("terraform/kubernetes-cluster.tf"), 'resource "aws_eks_addon" "ebs_csi"'))
    for part in ('addon_name = "aws-ebs-csi-driver"', 'resolve_conflicts_on_create = "OVERWRITE"',
                 'resolve_conflicts_on_update = "OVERWRITE"', "cluster_name = aws_eks_cluster.cluster.name",
                 "depends_on = [aws_eks_pod_identity_association.ebs_csi]"):
        assert part in addon


def test_terraform_ebs_csi_iam_role():
    role = _compact(block(read("terraform/iam.tf"), 'resource "aws_iam_role" "ebs_csi"'))
    for part in ('name = "${var.app_name}-ebs-csi"', '"pods.eks.amazonaws.com"', '"sts:AssumeRole"', '"sts:TagSession"'):
        assert part in role


def test_terraform_ebs_csi_policy_attachment():
    attachment = _compact(block(read("terraform/iam.tf"), 'resource "aws_iam_role_policy_attachment" "ebs_csi"'))
    assert "role = aws_iam_role.ebs_csi.name" in attachment
    assert 'policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy"' in attachment


def test_terraform_ebs_csi_pod_identity_association():
    association = _compact(block(read("terraform/iam.tf"), 'resource "aws_eks_pod_identity_association" "ebs_csi"'))
    for part in ("cluster_name = aws_eks_cluster.cluster.name", 'namespace = "kube-system"',
                 'service_account = "ebs-csi-controller-sa"', "role_arn = aws_iam_role.ebs_csi.arn",
                 "depends_on = [aws_eks_addon.pod_identity]"):
        assert part in association
