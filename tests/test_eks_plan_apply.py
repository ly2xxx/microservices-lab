"""Resilient EKS, piece 3: plan before approval (plan job, apply of the saved plan), Terraform 1.10.5, S3 locking."""
from pathlib import Path
import json
import os
import re
import subprocess

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def test_terraform_version_is_pinned_to_1_10_5():
    versions = re.findall(r"terraform_version:\s*([^\s]+)", read(".github/workflows/deploy.yaml"))
    assert len(versions) >= 2 and set(versions) == {"1.10.5"}


def test_backend_hcl_enables_s3_lockfile():
    text = read("terraform/backend.hcl")
    assert re.search(r"^use_lockfile\s*=\s*true$", text, re.M)
    for key in ("bucket", "key", "region", "encrypt"):
        assert re.search(rf"^{key}\s*=", text, re.M)


# ---------------------------------------------------------------- the plan job

def workflow_text() -> str:
    return read(".github/workflows/deploy.yaml")


def job_block(text: str, job: str) -> str:
    match = re.search(rf"^  {re.escape(job)}:\n(.*?)(?=^  [a-zA-Z0-9_-]+:\n|\Z)", text, re.M | re.S)
    assert match is not None
    return match.group(0)


def step_names(block: str) -> list[str]:
    return re.findall(r"^      - name: (.+)$", block, re.M)


def step_block(block: str, name: str) -> str:
    matches = list(re.finditer(r"^      - name: (.+)$", block, re.M))
    for i, m in enumerate(matches):
        if m.group(1) == name:
            return block[m.start():(matches[i + 1].start() if i + 1 < len(matches) else len(block))]
    raise AssertionError(f"no step {name}")


def find_step_with(block: str, needle: str) -> str:
    return next(step_block(block, name) for name in step_names(block) if needle in step_block(block, name))


def run_script(step: str) -> str:
    """The body of the step's `run: |` block, or its one-line `run:`."""
    lines = step.splitlines()
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "run: |":
            indent = len(line) - len(line.lstrip())
            body = []
            for following in lines[i + 1:]:
                if following.strip() and len(following) - len(following.lstrip()) <= indent:
                    break
                body.append(following)
            return "\n".join(body)
        if stripped.startswith("run: "):
            return stripped[len("run: "):]
    raise AssertionError("no run")


def write_fake_terraform(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    fake = bin_dir / "terraform"
    fake.write_text('#!/usr/bin/env bash\ncase "$*" in\n'
                    '  "show -no-color tfplan") printf \'%s\\n\' "$FAKE_PLAN_TEXT" ;;\n'
                    '  "show -json tfplan") printf \'%s\\n\' "$FAKE_PLAN_JSON" ;;\n'
                    '  *) exit 1 ;;\nesac\n')
    fake.chmod(0o755)
    return bin_dir


def run_plan_summary_step(tmp_path: Path, plan_text: str, plan_json: dict) -> str:
    script = run_script(find_step_with(job_block(workflow_text(), "plan"), "### Terraform plan"))
    summary = tmp_path / "summary.md"
    env = dict(os.environ, PATH=f"{write_fake_terraform(tmp_path)}{os.pathsep}{os.environ['PATH']}",
               GITHUB_STEP_SUMMARY=str(summary), FAKE_PLAN_TEXT=plan_text, FAKE_PLAN_JSON=json.dumps(plan_json))
    subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], cwd=tmp_path, env=env, check=True, text=True,
                   capture_output=True)
    return summary.read_text()


def replacement_lines(summary: str) -> list[str]:
    return [line for line in summary.splitlines() if line.startswith("**Will be replaced (disruptive):**")]


def test_plan_job_condition_name_and_no_environment():
    plan = job_block(workflow_text(), "plan")
    assert "name: Plan cluster (Terraform)" in plan and "if: inputs.action != 'destroy'" in plan
    assert "runs-on: ubuntu-latest" in plan and "environment:" not in plan


def test_job_order_plan_setup_deploy():
    text = workflow_text()
    assert "needs: [plan]" in job_block(text, "setup") and "needs: [setup]" in job_block(text, "deploy")
    assert text.index("\n  plan:") < text.index("\n  setup:") < text.index("\n  deploy:")


def test_plan_job_steps_in_order():
    assert step_names(job_block(workflow_text(), "plan")) == [
        "Checkout", "Configure AWS credentials", "Set up Terraform", "Terraform init", "Terraform validate",
        "Resolve node instance type", "Preflight node instance type", "Reconcile node groups outside state",
        "Terraform plan", "Publish plan summary", "Upload plan artifact", "Diagnostics"]


def test_plan_job_commands_and_artifact():
    plan = job_block(workflow_text(), "plan")
    assert run_script(step_block(plan, "Terraform plan")).strip() == "terraform plan -out=tfplan"
    upload = find_step_with(plan, "actions/upload-artifact@v4")
    for part in ("name: tfplan", "terraform/tfplan", "terraform/.terraform.lock.hcl", "include-hidden-files: true"):
        assert part in upload
    diagnostics = step_block(plan, "Diagnostics")
    assert "if: failure() || cancelled()" in diagnostics
    assert 'bash ../platform/eks-diagnostics.sh >> "$GITHUB_STEP_SUMMARY"' in diagnostics


def test_plan_summary_contains_full_plan_and_replacements(tmp_path):
    plan_text = "Plan: 2 to add, 0 to change, 2 to destroy."
    plan_json = {"resource_changes": [
        {"address": "aws_eks_node_group.default", "change": {"actions": ["delete", "create"]}},
        {"address": "aws_ecr_repository.app[\"gco\"]", "change": {"actions": ["create"]}},
        {"address": "aws_eks_addon.vpc_cni", "change": {"actions": ["create", "delete"]}},
        {"address": "aws_iam_role.nodes", "change": {"actions": ["no-op"]}},
    ]}
    summary = run_plan_summary_step(tmp_path, plan_text, plan_json)
    assert "### Terraform plan" in summary and plan_text in summary
    assert replacement_lines(summary) == ["**Will be replaced (disruptive):** aws_eks_node_group.default",
                                          "**Will be replaced (disruptive):** aws_eks_addon.vpc_cni"]


def test_plan_summary_replacement_filter_ignores_non_replacements(tmp_path):
    plan_json = {"resource_changes": [{"address": f"r{i}", "change": {"actions": actions}}
                                      for i, actions in enumerate([["create"], ["delete"], ["update"], ["no-op"]])]}
    assert replacement_lines(run_plan_summary_step(tmp_path, "Plan: 1 to add.", plan_json)) == []


@pytest.mark.parametrize("plan_json", [{}, {"resource_changes": []}])
def test_plan_summary_handles_empty_resource_changes(tmp_path, plan_json):
    assert replacement_lines(run_plan_summary_step(tmp_path, "No changes.", plan_json)) == []


# ---------------------------------------------------------------- setup applies the saved plan

def test_setup_job_keeps_id_name_environment_and_needs_plan():
    setup = job_block(workflow_text(), "setup")
    for part in ("name: Setup cluster (Terraform)", "environment: aws-setup", "needs: [plan]", "timeout-minutes: 60"):
        assert part in setup


def test_setup_job_steps_in_order_and_no_plan():
    setup = job_block(workflow_text(), "setup")
    assert step_names(setup) == ["Checkout", "Configure AWS credentials", "Set up Terraform", "Download plan artifact",
                                 "Terraform init", "Terraform apply", "Summary", "Diagnostics"]
    assert "terraform plan" not in setup.lower()


def test_setup_downloads_and_applies_only_tfplan():
    setup = job_block(workflow_text(), "setup")
    download = find_step_with(setup, "actions/download-artifact@v4")
    assert "name: tfplan" in download and "path: terraform/" in download
    assert run_script(step_block(setup, "Terraform apply")).strip() == "terraform apply -auto-approve tfplan"
    assert "Terraform plan" not in step_names(setup)
