"""AWS assist tutor, piece 5: the destroy job backs up the tutor's history first, the deploy passes the S3 settings to
the AWS assist UI step (for the restore), and the README says how. Reads the working tree only (no PyYAML).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "deploy.yaml").read_text(encoding="utf-8")


def _job(name: str) -> str:
    start = re.search(rf"^  {name}:$", WORKFLOW, re.M).start()
    end = re.search(r"^  [a-z-]+:$", WORKFLOW[start + 3:], re.M)
    return WORKFLOW[start:start + 3 + end.start()] if end else WORKFLOW[start:]


def _steps(job: str) -> list:
    return re.findall(r"^\s{6}- name: (.+?)\s*$", job, re.M)


def _step(job: str, name: str) -> str:
    start = job.index(f"- name: {name}\n")
    following = re.search(r"^\s{6}- name: ", job[start + 1:], re.M)
    return job[start:start + 1 + following.start()] if following else job[start:]


def test_destroy_job_backs_up_history_after_kubeconfig_and_warns_on_failure():
    destroy = _job("destroy")
    names = _steps(destroy)
    i = names.index("Update kubeconfig for EKS (tolerate a missing cluster)")
    assert names[i + 1] == "Back up AWS assist history"
    assert names[i + 2].startswith("Delete gco dev instances")
    step = _step(destroy, "Back up AWS assist history")
    for part in ("S3_BUCKET: ${{ env.S3_BUCKET }}", "S3_AWS_REGION: ${{ env.S3_AWS_REGION }}",
                 "bash aws-assist-ui/deploy/backup.sh", "::warning::AWS assist history was not backed up"):
        assert part in step, part
    app = names.index("Delete application resources (releases the LoadBalancer)")
    assert names[app + 1] == "Delete LiteLLM (releases its volume and load balancer)"
    assert i + 1 < names.index("Delete LiteLLM (releases its volume and load balancer)")  # backed up before it goes


def test_deploy_job_passes_s3_env_to_aws_assist_ui_step():
    step = _step(_job("deploy"), "Deploy AWS assist UI")
    assert "S3_BUCKET: ${{ env.S3_BUCKET }}" in step and "S3_AWS_REGION: ${{ env.S3_AWS_REGION }}" in step


def test_readme_documents_backup_and_restore():
    text = (ROOT / "aws-assist-ui" / "README.md").read_text(encoding="utf-8")
    for part in ("## Backup and restore history", "aws-assist-ui/deploy/backup.sh", "aws-assist-ui/deploy/restore.sh",
                 "S3_BUCKET", "S3_AWS_REGION"):
        assert part in text, part
