"""LiteLLM gateway, piece 2: the elastic node group, Cluster Autoscaler and autoscaler-friendly workloads."""
from pathlib import Path
import os
import re
import subprocess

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


# ---------------------------------------------------------------- the manifest and its apply script

MANIFEST = "platform/cluster-autoscaler.yaml"
FAKE_KUBECTL = """#!/usr/bin/env bash
echo "$*" >> "$KUBECTL_CALLS/calls"
if [ "$1" = "apply" ]; then cat > "$KUBECTL_CALLS/stdin"; fi
if [ -n "${FAKE_FAIL_ON:-}" ] && [ "$1" = "$FAKE_FAIL_ON" ]; then exit 1; fi
"""


def _run_script(tmp_path: Path, env_overrides: dict[str, str]) -> subprocess.CompletedProcess:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "kubectl").write_text(FAKE_KUBECTL)
    (bin_dir / "kubectl").chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in ("EKS_CLUSTER_NAME", "FAKE_FAIL_ON")}
    env.update(env_overrides, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", KUBECTL_CALLS=str(tmp_path))
    return subprocess.run(["bash", "platform/cluster-autoscaler-up.sh"], cwd=REPO_ROOT, env=env, text=True,
                          capture_output=True)


def test_cluster_autoscaler_manifest_upstream_objects_and_image():
    text = read(MANIFEST)
    assert re.findall(r"^kind: (\w+)$", text, re.M) == [
        "ServiceAccount", "ClusterRole", "Role", "ClusterRoleBinding", "RoleBinding", "Deployment"]
    for part in ("name: cluster-autoscaler", "namespace: kube-system",
                 "image: registry.k8s.io/autoscaling/cluster-autoscaler:v1.37.0", "--cloud-provider=aws",
                 "--skip-nodes-with-local-storage=false", "--expander=least-waste",
                 "--node-group-auto-discovery=asg:tag=k8s.io/cluster-autoscaler/enabled,"
                 "k8s.io/cluster-autoscaler/${EKS_CLUSTER_NAME}"):
        assert part in text
    assert re.findall(r"image: (\S+)", text) == ["registry.k8s.io/autoscaling/cluster-autoscaler:v1.37.0"]
    assert "<YOUR CLUSTER NAME>" not in text


def test_cluster_autoscaler_manifest_keeps_upstream_hardening():
    text = read(MANIFEST)
    for part in ("runAsNonRoot: true", "allowPrivilegeEscalation: false", "readOnlyRootFilesystem: true",
                 "type: RuntimeDefault", "- ALL"):
        assert part in text


def test_cluster_autoscaler_cannot_write_endpoints():
    """Trivy KSV-0056: no create/update/patch on Endpoints; v1.37 elects its leader with Leases."""
    text = read(MANIFEST)
    assert '"endpoints"' not in text
    assert 'resources: ["leases"]' in text and 'resourceNames: ["cluster-autoscaler"]' in text


def test_cluster_autoscaler_manifest_has_no_irsa_annotation():
    assert "eks.amazonaws.com/role-arn" not in read(MANIFEST)


def test_cluster_autoscaler_script_requires_cluster_name(tmp_path):
    proc = _run_script(tmp_path, {})
    assert proc.returncode != 0 and "EKS_CLUSTER_NAME" in proc.stderr
    assert not (tmp_path / "calls").exists()


def test_cluster_autoscaler_script_applies_substituted_manifest_and_waits(tmp_path):
    proc = _run_script(tmp_path, {"EKS_CLUSTER_NAME": "test-cluster"})
    assert proc.returncode == 0, proc.stderr
    assert (tmp_path / "calls").read_text().splitlines() == [
        "apply -f -", "rollout status deployment/cluster-autoscaler -n kube-system --timeout=300s"]
    applied = (tmp_path / "stdin").read_text()
    assert "k8s.io/cluster-autoscaler/test-cluster" in applied and "${EKS_CLUSTER_NAME}" not in applied


def test_cluster_autoscaler_script_fails_when_apply_fails(tmp_path):
    assert _run_script(tmp_path, {"EKS_CLUSTER_NAME": "c", "FAKE_FAIL_ON": "apply"}).returncode != 0


def test_cluster_autoscaler_script_fails_when_rollout_fails(tmp_path):
    assert _run_script(tmp_path, {"EKS_CLUSTER_NAME": "c", "FAKE_FAIL_ON": "rollout"}).returncode != 0


def test_cluster_autoscaler_script_passes_bash_syntax_check():
    assert subprocess.run(["bash", "-n", "platform/cluster-autoscaler-up.sh"], cwd=REPO_ROOT).returncode == 0


# ---------------------------------------------------------------- deploy step and workload requests

def _workflow_steps(text: str) -> dict[str, str]:
    matches = list(re.finditer(r"^      - name: (.+)$", text, re.M))
    return {m.group(1): text[m.start():(matches[i + 1].start() if i + 1 < len(matches) else len(text))]
            for i, m in enumerate(matches)}


def _container_block(manifest: str, name: str) -> str:
    match = re.search(rf"(?ms)^        - name: {re.escape(name)}\s*$.*?(?=^        - name: |^---|\Z)", manifest)
    assert match, name
    return match.group(0)


def test_deploy_workflow_has_cluster_autoscaler_step_after_kubeconfig():
    text = read(".github/workflows/deploy.yaml")
    deploy = text[text.index("\n  deploy:\n"):text.index("\n  destroy:\n")]
    steps = _workflow_steps(deploy)
    names = list(steps)
    assert names.index("Deploy cluster autoscaler") == names.index("Update kubeconfig for EKS") + 1
    assert names.index("Deploy to EKS") == names.index("Deploy cluster autoscaler") + 1
    block = steps["Deploy cluster autoscaler"]
    assert "run: bash ./platform/cluster-autoscaler-up.sh" in block
    assert "EKS_CLUSTER_NAME: ${{ env.EKS_CLUSTER_NAME }}" in block


def test_deploy_manifest_container_requests():
    manifest = read("flixtube/deploy/flixtube.yaml")
    for name, cpu, memory in (("db", "100m", "256Mi"), ("s3-storage", "50m", "128Mi"),
                              ("video-streaming", "50m", "128Mi")):
        container = _container_block(manifest, name)
        assert re.search(rf"resources:\n\s+requests:\n\s+cpu: {cpu}\n\s+memory: {memory}\n", container), name
        assert "limits:" not in container


def test_gco_dev_pod_template_has_safe_to_evict_annotation():
    manifest = read("gco-dev/deploy/gco-dev.yaml")
    template = manifest[manifest.index("  template:\n"):manifest.index("    spec:\n")]
    assert 'cluster-autoscaler.kubernetes.io/safe-to-evict: "true"' in template
