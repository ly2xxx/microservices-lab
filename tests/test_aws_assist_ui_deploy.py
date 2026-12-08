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
