"""LiteLLM gateway, piece 2: the elastic node group, Cluster Autoscaler and autoscaler-friendly workloads."""
from pathlib import Path
import re

REPO_ROOT = Path(__file__).resolve().parent.parent


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def block(text: str, header: str) -> str:
    """The HCL block that starts with ``header`` (up to its closing brace at column 0)."""
    start = text.index(header)
    return text[start:text.index("\n}\n", start) + 2]


def test_terraform_node_min_and_max_variables():
    text = read("terraform/variables.tf")
    minimum, maximum = block(text, 'variable "node_min_count"'), block(text, 'variable "node_max_count"')
    assert re.search(r"type\s*=\s*number", minimum) and re.search(r"default\s*=\s*1\b", minimum)
    assert re.search(r"type\s*=\s*number", maximum) and re.search(r"default\s*=\s*3\b", maximum)
    assert "var.node_max_count >= 1" in maximum


def test_terraform_node_group_scaling_uses_new_variables():
    group = block(read("terraform/kubernetes-cluster.tf"), 'resource "aws_eks_node_group" "default"')
    for line in ("desired_size = var.node_count", "min_size     = var.node_min_count",
                 "max_size     = var.node_max_count", "ignore_changes = [scaling_config[0].desired_size]"):
        assert line in group


def test_terraform_pod_identity_addon_exists():
    addon = block(read("terraform/kubernetes-cluster.tf"), 'resource "aws_eks_addon" "pod_identity"')
    assert 'addon_name                  = "eks-pod-identity-agent"' in addon
    assert "cluster_name                = aws_eks_cluster.cluster.name" in addon


def test_terraform_cluster_autoscaler_iam_role_and_policy():
    text = read("terraform/iam.tf")
    role = block(text, 'resource "aws_iam_role" "cluster_autoscaler"')
    for part in ("pods.eks.amazonaws.com", "sts:AssumeRole", "sts:TagSession"):
        assert part in role
    policy = block(text, 'resource "aws_iam_role_policy" "cluster_autoscaler"')
    for action in ("autoscaling:Describe*", "autoscaling:SetDesiredCapacity",
                   "autoscaling:TerminateInstanceInAutoScalingGroup", "ec2:DescribeLaunchTemplateVersions",
                   "ec2:DescribeInstanceTypes", "ec2:DescribeImages", "ec2:GetInstanceTypesFromInstanceRequirements",
                   "eks:DescribeNodegroup"):
        assert f'"{action}"' in policy


def test_terraform_cluster_autoscaler_pod_identity_association():
    association = block(read("terraform/iam.tf"), 'resource "aws_eks_pod_identity_association" "cluster_autoscaler"')
    for part in ('namespace       = "kube-system"', 'service_account = "cluster-autoscaler"',
                 "role_arn        = aws_iam_role.cluster_autoscaler.arn", "aws_eks_addon.pod_identity"):
        assert part in association
