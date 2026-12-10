"""AWS assist tutor, piece 1: the image's ECR repository and lifecycle (Terraform) and the deploy workflow step that
builds and pushes it before the AWS assist UI deploy.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ".github/workflows/deploy.yaml"
APPROVED = "sdlc/037-aws-assist-tutor-piece-1-ship/approved"


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def _step_names(text: str) -> list:
    return re.findall(r"^\s*- name:\s*(.+?)\s*$", text, re.M)


def _step_block(text: str, name: str) -> str:
    start = text.index(f"- name: {name}\n")
    following = re.search(r"^\s*- name: ", text[start + 1:], re.M)
    return text[start:start + 1 + following.start()] if following else text[start:]


def test_terraform_ecr_repositories_include_aws_assist_ui():
    text = _read("terraform/variables.tf")
    block = text[text.index('variable "ecr_repositories"'):]
    block = block[:block.index("\n}\n")]
    for name in ('"video-streaming"', '"s3-storage"', '"gco"', '"aws-assist-ui"'):
        assert name in block, name


def test_terraform_aws_assist_ui_lifecycle_keeps_ten_images():
    text = _read("terraform/container-registry.tf")
    for part in ('resource "aws_ecr_lifecycle_policy" "aws_assist_ui"',
                 'repository = aws_ecr_repository.app["aws-assist-ui"].name', "countNumber = 10"):
        assert part in text, part


def test_deploy_workflow_builds_aws_assist_ui_after_existing_images():
    text = _read(WORKFLOW)
    push = text.index("- name: Push images to ECR")
    build = text.index("- name: Build and push AWS assist UI image")
    deploy = text.index("- name: Deploy AWS assist UI")
    assert push < build < deploy
    block = _step_block(text, "Build and push AWS assist UI image")
    for part in ("ECR_REGISTRY: ${{ steps.login-ecr.outputs.registry }}", "aws-assist-ui/deploy/build-image.sh",
                 'echo "AWS_ASSIST_UI_IMAGE=${image}" >> "$GITHUB_ENV"'):
        assert part in block, part


def test_deploy_workflow_passes_aws_assist_ui_image_to_deploy_step():
    block = _step_block(_read(WORKFLOW), "Deploy AWS assist UI")
    assert "AWS_ASSIST_UI_IMAGE" in block and "aws-assist-ui/deploy/up.sh" in block


def test_existing_workflow_step_names_are_unchanged():
    old = subprocess.run(["git", "show", f"{APPROVED}:{WORKFLOW}"], cwd=ROOT, check=True, text=True,
                         capture_output=True).stdout
    new_names = iter(_step_names(_read(WORKFLOW)))
    assert all(name in new_names for name in _step_names(old))  # old names, in order, within the new list


def test_settings_doc_documents_aws_assist_ui_image():
    rows = [line for line in _read("docs/settings.md").splitlines() if line.startswith("| `AWS_ASSIST_UI_IMAGE`")]
    assert len(rows) == 1
