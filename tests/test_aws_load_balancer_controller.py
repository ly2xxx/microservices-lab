"""Follow-up: the AWS Load Balancer Controller is Terraform-managed.

The controller's IAM role, policy, attachment and Pod Identity association live in
``terraform/iam.tf`` so ``terraform destroy`` removes them; the in-cluster controller is
installed by a script. The broken legacy IRSA role is swept before destroy. No network,
no cluster, no secrets — scripts run with fake ``aws``/``helm``/``kubectl`` on ``PATH``.
"""
from pathlib import Path
import json
import os
import re
import subprocess

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ".github/workflows/deploy.yaml"


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def block(text: str, header: str) -> str:
    """The HCL block starting at ``header`` up to its closing brace at column 0."""
    start = text.index(header)
    return text[start:text.index("\n}\n", start) + 2]


def _workflow_steps(text: str) -> dict[str, str]:
    matches = list(re.finditer(r"^      - name: (.+)$", text, re.M))
    return {m.group(1): text[m.start():(matches[i + 1].start() if i + 1 < len(matches) else len(text))]
            for i, m in enumerate(matches)}


# --------------------------------------------------------------------- Terraform (IAM)

def test_terraform_lbc_iam_role_uses_pod_identity():
    role = block(read("terraform/iam.tf"), 'resource "aws_iam_role" "aws_load_balancer_controller"')
    # terraform fmt aligns "=" with the longest key in the block (the role also has a description).
    assert re.search(r'^  name\s+= "\$\{var\.app_name\}-aws-load-balancer-controller"$', role, re.M)
    for part in ("pods.eks.amazonaws.com", "sts:AssumeRole", "sts:TagSession"):
        assert part in role
    # Not the broken IRSA predecessor: no OIDC federation / :aud trust on this role.
    assert ":aud" not in role and "oidc.eks" not in role


def test_terraform_lbc_policy_matches_official_name_and_verbatim_file():
    policy = block(read("terraform/iam.tf"), 'resource "aws_iam_policy" "aws_load_balancer_controller"')
    assert 'name        = "AWSLoadBalancerControllerIAMPolicy"' in policy
    assert 'policy      = file("${path.module}/aws-load-balancer-controller-policy.json")' in policy

    doc = json.loads(read("terraform/aws-load-balancer-controller-policy.json"))
    assert doc["Version"] == "2012-10-17"
    actions = {a for stmt in doc["Statement"] for a in stmt.get("Action", [])}
    # The permissions the controller needs to build and manage NLBs for the UI.
    for action in ("elasticloadbalancing:DescribeLoadBalancers",
                   "elasticloadbalancing:CreateLoadBalancer",
                   "elasticloadbalancing:DeleteLoadBalancer",
                   "elasticloadbalancing:RegisterTargets",
                   "ec2:DescribeSubnets",
                   "ec2:DescribeSecurityGroups"):
        assert action in actions, action


def test_terraform_lbc_role_policy_attachment_links_role_to_policy():
    attachment = block(read("terraform/iam.tf"),
                       'resource "aws_iam_role_policy_attachment" "aws_load_balancer_controller"')
    assert "role       = aws_iam_role.aws_load_balancer_controller.name" in attachment
    assert "policy_arn = aws_iam_policy.aws_load_balancer_controller.arn" in attachment


def test_terraform_lbc_pod_identity_association():
    association = block(read("terraform/iam.tf"),
                        'resource "aws_eks_pod_identity_association" "aws_load_balancer_controller"')
    for part in ('namespace       = "kube-system"',
                 'service_account = "aws-load-balancer-controller"',
                 "role_arn        = aws_iam_role.aws_load_balancer_controller.arn",
                 "aws_eks_addon.pod_identity"):
        assert part in association


# --------------------------------------------------------------- install script (Helm)

FAKE_AWS = """#!/usr/bin/env bash
echo "$*" >> "$AWS_CALLS/calls"
case "$1 $2" in
  "eks describe-cluster") echo "${FAKE_VPC:-vpc-test123}" ;;
  "iam get-role") [ "${FAKE_ROLE_EXISTS:-1}" = "1" ] && exit 0 || exit 1 ;;
  "iam list-attached-role-policies") echo "arn:aws:iam::111111111111:policy/AWSLoadBalancerControllerIAMPolicy" ;;
  "iam list-role-policies") echo "${FAKE_INLINE_POLICIES:-None}" ;;
  *) exit 0 ;;
esac
"""

FAKE_HELM = """#!/usr/bin/env bash
echo "$*" >> "$HELM_CALLS/calls"
exit 0
"""

FAKE_KUBECTL = """#!/usr/bin/env bash
echo "$*" >> "$KUBECTL_CALLS/calls"
exit 0
"""


def _bin(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, body in (("aws", FAKE_AWS), ("helm", FAKE_HELM), ("kubectl", FAKE_KUBECTL)):
        p = bin_dir / name
        p.write_text(body)
        p.chmod(0o755)
    return bin_dir


def _run_up(tmp_path: Path, env_overrides: dict[str, str]) -> subprocess.CompletedProcess:
    bin_dir = _bin(tmp_path)
    helm_calls = tmp_path / "helm"
    kubectl_calls = tmp_path / "kubectl"
    aws_calls = tmp_path / "aws"
    for calls_dir in (helm_calls, kubectl_calls, aws_calls):  # the fakes append to <dir>/calls
        calls_dir.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items()
           if k not in ("AWS_REGION", "EKS_CLUSTER_NAME", "FAKE_VPC", "FAKE_ROLE_EXISTS", "FAKE_INLINE_POLICIES")}
    env.update(env_overrides, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
               HELM_CALLS=str(helm_calls), KUBECTL_CALLS=str(kubectl_calls), AWS_CALLS=str(aws_calls))
    return subprocess.run(["bash", "platform/aws-load-balancer-controller-up.sh"], cwd=REPO_ROOT, env=env,
                          text=True, capture_output=True)


def test_up_script_passes_bash_syntax_check():
    assert subprocess.run(["bash", "-n", "platform/aws-load-balancer-controller-up.sh"],
                          cwd=REPO_ROOT).returncode == 0


def test_up_script_requires_region_and_cluster_name(tmp_path):
    proc = _run_up(tmp_path, {})
    assert proc.returncode != 0 and "AWS_REGION" in proc.stderr

    proc = _run_up(tmp_path, {"AWS_REGION": "eu-west-1"})
    assert proc.returncode != 0 and "EKS_CLUSTER_NAME" in proc.stderr


def test_up_script_fails_when_vpc_unknown(tmp_path):
    proc = _run_up(tmp_path, {"AWS_REGION": "eu-west-1", "EKS_CLUSTER_NAME": "test-cluster", "FAKE_VPC": "None"})
    assert proc.returncode != 0 and "Could not resolve VPC id" in proc.stderr


def test_up_script_installs_pinned_chart_with_correct_values(tmp_path):
    proc = _run_up(tmp_path, {"AWS_REGION": "eu-west-1", "EKS_CLUSTER_NAME": "test-cluster"})
    assert proc.returncode == 0, proc.stderr

    helm_calls = (tmp_path / "helm" / "calls").read_text().splitlines()
    assert "repo add eks https://aws.github.io/eks-charts --force-update" in helm_calls
    upgrade = [c for c in helm_calls if c.startswith("upgrade --install")][0]
    for token in ("aws-load-balancer-controller eks/aws-load-balancer-controller",
                  "--namespace kube-system", "--version 3.7.1",
                  "--set clusterName=test-cluster", "--set region=eu-west-1",
                  "--set vpcId=vpc-test123", "--set logLevel=info",
                  "--set serviceAccount.create=true",
                  "--set serviceAccount.name=aws-load-balancer-controller",
                  "--wait", "--timeout 300s"):
        assert token in upgrade, token

    kubectl_calls = (tmp_path / "kubectl" / "calls").read_text().splitlines()
    assert kubectl_calls == [
        "rollout status deployment/aws-load-balancer-controller -n kube-system --timeout=300s"]

    # The script discovered the VPC from the cluster, not from a hard-coded value.
    aws_calls = (tmp_path / "aws" / "calls").read_text()
    assert "eks describe-cluster" in aws_calls and "test-cluster" in aws_calls


# ----------------------------------------------------------- legacy role sweep script

def _run_sweep(tmp_path: Path, env_overrides: dict[str, str]) -> subprocess.CompletedProcess:
    bin_dir = _bin(tmp_path)
    aws_calls = tmp_path / "aws"
    aws_calls.mkdir(exist_ok=True)  # the fake appends to <dir>/calls
    env = {k: v for k, v in os.environ.items()
           if k not in ("FAKE_ROLE_EXISTS", "FAKE_INLINE_POLICIES")}
    env.update(env_overrides, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", AWS_CALLS=str(aws_calls))
    return subprocess.run(["bash", "platform/sweep-legacy-lbc-iam.sh"], cwd=REPO_ROOT, env=env,
                          text=True, capture_output=True)


def test_sweep_script_passes_bash_syntax_check():
    assert subprocess.run(["bash", "-n", "platform/sweep-legacy-lbc-iam.sh"], cwd=REPO_ROOT).returncode == 0


def test_sweep_script_is_noop_when_legacy_role_absent(tmp_path):
    proc = _run_sweep(tmp_path, {"FAKE_ROLE_EXISTS": "0"})
    assert proc.returncode == 0, proc.stderr
    calls = (tmp_path / "aws" / "calls").read_text().splitlines()
    # Only the existence check ran; nothing was detached or deleted.
    assert all("get-role" in c for c in calls)
    assert not any("delete-role" in c or "detach-role-policy" in c for c in calls)


def test_sweep_script_detaches_then_deletes_legacy_role_without_deleting_policy(tmp_path):
    proc = _run_sweep(tmp_path, {"FAKE_ROLE_EXISTS": "1"})
    assert proc.returncode == 0, proc.stderr
    calls = (tmp_path / "aws" / "calls").read_text().splitlines()
    flat = "\n".join(calls)

    assert any("detach-role-policy" in c
               and "--policy-arn arn:aws:iam::111111111111:policy/AWSLoadBalancerControllerIAMPolicy" in c
               for c in calls)
    assert any(c.strip().endswith("delete-role --role-name aws-load-balancer-controller") for c in calls)
    # The shared policy is Terraform-managed; the sweep must never delete it.
    assert "delete-policy" not in flat
    # Detach happens before delete (policy must be free before the role can go).
    assert flat.index("detach-role-policy") < flat.index("delete-role")


# ----------------------------------------------------------------------- workflow wiring

def _deploy_steps() -> dict[str, str]:
    text = read(WORKFLOW)
    return _workflow_steps(text[text.index("\n  deploy:\n"):text.index("\n  destroy:\n")])


def _destroy_steps() -> dict[str, str]:
    text = read(WORKFLOW)
    return _workflow_steps(text[text.index("\n  destroy:\n"):])


def test_deploy_job_installs_controller_before_litellm():
    steps = _deploy_steps()
    names = list(steps)
    assert names.index("Install AWS Load Balancer Controller") == names.index("Deploy to EKS") + 1
    assert names.index("Deploy LiteLLM gateway") == names.index("Install AWS Load Balancer Controller") + 1
    block = steps["Install AWS Load Balancer Controller"]
    assert "run: bash ./platform/aws-load-balancer-controller-up.sh" in block
    assert "AWS_REGION: ${{ env.AWS_REGION }}" in block
    assert "EKS_CLUSTER_NAME: ${{ env.EKS_CLUSTER_NAME }}" in block


def test_destroy_job_sweeps_legacy_iam_immediately_before_terraform_destroy():
    steps = _destroy_steps()
    names = list(steps)
    assert names.index("Delete legacy AWS Load Balancer Controller IAM") + 1 == names.index("Terraform destroy")
    block = steps["Delete legacy AWS Load Balancer Controller IAM"]
    assert "run: bash ./platform/sweep-legacy-lbc-iam.sh" in block
    # A gate, not best-effort: no `if: always()` — if the role can't be removed, destroy is skipped.
    assert "if:" not in block
