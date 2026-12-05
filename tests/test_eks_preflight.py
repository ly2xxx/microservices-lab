"""Resilient EKS, piece 1: the node instance type preflight (fake aws), Terraform guards, workflow wiring."""
from pathlib import Path
import os
import re
import subprocess

REPO_ROOT = Path(__file__).resolve().parents[1]
FAKE_AWS = """#!/usr/bin/env bash
echo "$*" >> "$FAKE_AWS_LOG"
case "$*" in
  *"ec2 describe-subnets"*) printf '%b\\n' "$FAKE_SUBNETS" ;;
  *"ec2 describe-instance-type-offerings"*) printf '%b\\n' "$FAKE_OFFERINGS" ;;
  *"ec2 describe-instance-types"*) printf '%s\\n' "$FAKE_FREE_TIER" ;;
  *) exit 1 ;;
esac
"""


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def run_preflight(tmp_path: Path, *, subnets: str = "A\\tB", offerings: str = "A\\tB", free_tier: str = "True",
                  env: dict[str, str] | None = None) -> tuple[subprocess.CompletedProcess, list[str]]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "aws").write_text(FAKE_AWS)
    (bin_dir / "aws").chmod(0o755)
    log = tmp_path / "aws.log"
    full = {k: v for k, v in os.environ.items() if k not in ("AWS_REGION", "NODE_INSTANCE_TYPE", "FREE_TIER_ONLY")}
    full.update(env or {}, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", FAKE_AWS_LOG=str(log),
                FAKE_SUBNETS=subnets, FAKE_OFFERINGS=offerings, FAKE_FREE_TIER=free_tier)
    proc = subprocess.run(["bash", "scripts/preflight-node-type.sh"], cwd=REPO_ROOT, env=full, text=True,
                          capture_output=True)
    return proc, (log.read_text().splitlines() if log.exists() else [])


TYPE = {"AWS_REGION": "eu-west-1", "NODE_INSTANCE_TYPE": "t3.medium"}


def test_preflight_requires_aws_region(tmp_path):
    proc, calls = run_preflight(tmp_path, env={"NODE_INSTANCE_TYPE": "t3.medium"})
    assert proc.returncode == 2 and "set AWS_REGION" in proc.stderr and calls == []


def test_preflight_requires_node_instance_type(tmp_path):
    proc, calls = run_preflight(tmp_path, env={"AWS_REGION": "eu-west-1"})
    assert proc.returncode == 2 and "set NODE_INSTANCE_TYPE" in proc.stderr and calls == []


def test_preflight_success_offered_and_free_tier_eligible(tmp_path):
    proc, calls = run_preflight(tmp_path, env=TYPE)
    assert (proc.returncode, proc.stderr) == (0, "")
    assert proc.stdout == ("Instance type t3.medium is offered in every default-subnet availability zone"
                           " and is free-tier eligible\n")
    check = next(call for call in calls if "describe-instance-types" in call)
    assert "--output text" in check  # True/False, not JSON true/false


def test_preflight_skips_free_tier_check_when_disabled(tmp_path):
    proc, calls = run_preflight(tmp_path, free_tier="False", env={**TYPE, "FREE_TIER_ONLY": "false"})
    assert proc.returncode == 0
    assert proc.stdout == "Instance type t3.medium is offered in every default-subnet availability zone\n"
    assert not any("describe-instance-types" in call for call in calls)


def test_preflight_rejects_not_free_tier_eligible(tmp_path):
    proc, _ = run_preflight(tmp_path, free_tier="False", env={**TYPE, "FREE_TIER_ONLY": "true"})
    assert proc.returncode == 1
    assert proc.stdout == "::error::Instance type t3.medium is not free-tier eligible (FreeTierEligible: False)\n"


def test_preflight_rejects_type_missing_in_one_zone(tmp_path):
    proc, calls = run_preflight(tmp_path, subnets="A\\tB", offerings="A", env=TYPE)
    assert proc.returncode == 1
    assert proc.stdout == "::error::Instance type t3.medium is not offered in availability zone(s): B\n"
    assert not any("describe-instance-types" in call for call in calls)


def test_preflight_names_every_missing_zone(tmp_path):
    proc, _ = run_preflight(tmp_path, subnets="A\\tB\\tC", offerings="B", env=TYPE)
    assert proc.returncode == 1
    assert proc.stdout == "::error::Instance type t3.medium is not offered in availability zone(s): A, C\n"


def test_preflight_fails_without_default_subnets(tmp_path):
    proc, _ = run_preflight(tmp_path, subnets="", env=TYPE)
    assert proc.returncode == 1 and "No default subnets found in eu-west-1" in proc.stdout


def test_preflight_accepts_lowercase_true(tmp_path):
    proc, _ = run_preflight(tmp_path, free_tier="true", env=TYPE)
    assert proc.returncode == 0 and proc.stdout.endswith("and is free-tier eligible\n")


def test_preflight_script_passes_bash_syntax_check():
    subprocess.run(["bash", "-n", "scripts/preflight-node-type.sh"], cwd=REPO_ROOT, check=True)


# ---------------------------------------------------------------- Terraform guards

def terraform_node_instance_type_block() -> str:
    return re.search(r'variable "node_instance_type" \{(.*?)\n\}', read("terraform/variables.tf"), re.S).group(1)


def test_terraform_node_instance_type_validation_regex():
    block = terraform_node_instance_type_block()
    assert "validation {" in block and "error_message" in block
    pattern = re.search(r'regex\("([^"]+)"', block).group(1).replace("\\\\", "\\")
    for good in ("t3.medium", "c7i-flex.large", "m7g.xlarge"):
        assert re.fullmatch(pattern, good), good
    for bad in ("C7i-flex.large", "t3", "t3.medium.extra", "t3_medium"):
        assert not re.fullmatch(pattern, bad), bad


def test_eks_node_group_default_has_bounded_timeouts():
    text = read("terraform/kubernetes-cluster.tf")
    block = re.search(r'resource "aws_eks_node_group" "default" \{(.*?)\n\}', text, re.S).group(1)
    assert re.search(r"timeouts\s*\{", block)
    for limit in ('create = "15m"', 'update = "20m"', 'delete = "15m"'):
        assert limit in block


# ---------------------------------------------------------------- workflow wiring

def workflow_text() -> str:
    return read(".github/workflows/deploy.yaml")


def job_block(text: str, job: str) -> str:
    match = re.search(rf"^  {re.escape(job)}:\n(.*?)(?=^  [A-Za-z0-9_-]+:|\Z)", text, re.M | re.S)
    assert match is not None
    return match.group(0)


def step_block(text: str, name: str) -> str:
    match = re.search(rf"^      - name: {re.escape(name)}\n(.*?)(?=^      - name: |^  [A-Za-z0-9_-]+:|\Z)", text,
                      re.M | re.S)
    assert match is not None
    return match.group(0)


def test_setup_job_timeout_is_60():
    assert re.search(r"^    timeout-minutes: 60$", job_block(workflow_text(), "setup"), re.M)


def test_destroy_job_timeout_is_60():
    assert re.search(r"^    timeout-minutes: 60$", job_block(workflow_text(), "destroy"), re.M)


def test_setup_preflight_steps_run_before_terraform_plan():
    text = workflow_text()
    order = ["Terraform validate", "Resolve node instance type", "Preflight node instance type", "Terraform plan"]
    positions = [text.index(f"- name: {name}\n") for name in order]
    assert positions == sorted(positions) and len(set(positions)) == 4
    plan = job_block(text, "plan")  # piece 3 moved these steps from setup into the plan job
    assert all(f"- name: {name}\n" in plan for name in order)


def test_resolve_node_instance_type_step_writes_github_env():
    block = step_block(workflow_text(), "Resolve node instance type")
    for part in ("echo 'var.node_instance_type' | terraform console", 'NODE_INSTANCE_TYPE="${NODE_INSTANCE_TYPE%\\"}"',
                 'NODE_INSTANCE_TYPE="${NODE_INSTANCE_TYPE#\\"}"',
                 'echo "NODE_INSTANCE_TYPE=$NODE_INSTANCE_TYPE" >> "$GITHUB_ENV"'):
        assert part in block


def test_resolve_node_instance_type_strips_console_quotes():
    """The step's quote stripping, run with bash on what `terraform console` prints."""
    script = 'NODE_INSTANCE_TYPE="$1"; NODE_INSTANCE_TYPE="${NODE_INSTANCE_TYPE%\\"}"; ' \
             'NODE_INSTANCE_TYPE="${NODE_INSTANCE_TYPE#\\"}"; echo "$NODE_INSTANCE_TYPE"'
    out = subprocess.run(["bash", "-c", script, "_", '"c7i-flex.large"'], text=True, capture_output=True, check=True)
    assert out.stdout == "c7i-flex.large\n"


def test_preflight_step_run_and_free_tier_env():
    block = step_block(workflow_text(), "Preflight node instance type")
    assert "run: bash ../scripts/preflight-node-type.sh" in block
    assert "FREE_TIER_ONLY: ${{ vars.FREE_TIER_ONLY || 'true' }}" in block
