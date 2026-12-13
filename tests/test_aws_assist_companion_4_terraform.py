"""AWS assist companion, piece 4: Terraform declares the tools ECR repository and its lifecycle policy. Text-level
checks only: no Terraform binary, AWS credentials or network."""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
VARIABLES = ROOT / "terraform" / "variables.tf"
REGISTRY = ROOT / "terraform" / "container-registry.tf"


# Phase 2: the ECR repository and its lifecycle policy.

def test_ecr_repositories_include_aws_assist_tools():
    variables = VARIABLES.read_text()
    registry = REGISTRY.read_text()
    assert "ecr_repositories" in variables
    assert "ecr_repositories" in variables + registry
    assert '"aws-assist-tools"' in variables
    assert '"aws-assist-tools"' in registry


def test_tools_lifecycle_keeps_newest_10():
    text = REGISTRY.read_text()
    assert 'resource "aws_ecr_lifecycle_policy" "aws_assist_tools"' in text
    assert 'repository = aws_ecr_repository.app["aws-assist-tools"].name' in text
    assert "countNumber = 10" in text
    assert 'type = "expire"' in text
