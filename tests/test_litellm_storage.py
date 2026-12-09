"""LiteLLM console, piece 2: the EBS CSI driver in Terraform, and the destroy job's LiteLLM and volume clean-up."""
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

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


# ---------------------------------------------------------------- the clean-up scripts, with fakes on PATH

FAKE_KUBECTL = r"""#!/usr/bin/env bash
n=$(( $(cat "$RECORD_DIR/count" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$RECORD_DIR/count"
printf '%s\n' "$@" > "$RECORD_DIR/args-$n.txt"
if [ "$1" = "get" ]; then
  c=$(( $(cat "$RECORD_DIR/pv-count" 2>/dev/null || echo 0) + 1 )); echo "$c" > "$RECORD_DIR/pv-count"
  case "${FAKE_PV_MODE:-none}" in
    once) [ "$c" -eq 1 ] && echo pv-llm ;;
    always) echo pv-llm ;;
  esac
fi
exit 0
"""
FAKE_SLEEP = "#!/usr/bin/env bash\nexit 0\n"
FAKE_AWS = r"""#!/usr/bin/env bash
n=$(( $(cat "$RECORD_DIR/count" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$RECORD_DIR/count"
printf '%s\n' "$@" > "$RECORD_DIR/args-$n.txt"
if [ "$1 $2" = "ec2 describe-volumes" ]; then cat "$FAKE_AWS_JSON"; fi
exit 0
"""
PV_JSONPATH = '{range .items[?(@.spec.claimRef.namespace=="llm")]}{.metadata.name}{"\\n"}{end}'


def _write_executable(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(0o755)


def _recorded_calls(record: Path) -> list[list[str]]:
    files = sorted(record.glob("args-*.txt"), key=lambda f: int(f.stem.split("-")[1]))
    return [f.read_text().splitlines() for f in files]


def _run_script(tmp_path: Path, script: str, fake_scripts: dict[str, str],
                env: dict[str, str] | None = None) -> tuple[subprocess.CompletedProcess, Path]:
    bin_dir, record = tmp_path / "bin", tmp_path / "record"
    bin_dir.mkdir()
    record.mkdir()
    for name, text in fake_scripts.items():
        _write_executable(bin_dir / name, text)
    result = subprocess.run(["bash", str(REPO_ROOT / script)], cwd=REPO_ROOT, capture_output=True, text=True, timeout=10,
                            env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "RECORD_DIR": str(record),
                                 **(env or {})})
    return result, record


def _down(tmp_path: Path, mode: str):
    return _run_script(tmp_path, "litellm/deploy/down.sh", {"kubectl": FAKE_KUBECTL, "sleep": FAKE_SLEEP},
                       {"FAKE_PV_MODE": mode})


def _pv_gets(record: Path) -> list[list[str]]:
    return [call for call in _recorded_calls(record) if call[:2] == ["get", "pv"]]


def test_litellm_down_deletes_namespace_even_when_absent(tmp_path):
    result, record = _down(tmp_path, "none")
    assert result.returncode == 0, result.stderr
    assert _recorded_calls(record)[0] == ["delete", "namespace", "llm", "--ignore-not-found", "--wait=true",
                                          "--timeout=600s"]


def test_litellm_down_waits_until_llm_pv_is_gone(tmp_path):
    result, record = _down(tmp_path, "once")
    assert result.returncode == 0, result.stderr
    assert len(_pv_gets(record)) == 2


def test_litellm_down_times_out_when_llm_pv_remains(tmp_path):
    result, record = _down(tmp_path, "always")
    assert result.returncode == 1
    assert "Timed out after 300s" in result.stderr
    assert len(_pv_gets(record)) == 31


def test_litellm_down_ignores_pvs_for_other_namespaces(tmp_path):
    result, record = _down(tmp_path, "other")
    assert result.returncode == 0, result.stderr
    (get,) = _pv_gets(record)
    assert get == ["get", "pv", "-o", f"jsonpath={PV_JSONPATH}"]
    assert 'spec.claimRef.namespace=="llm"' in get[-1]


def _sweep(tmp_path: Path, volumes: list[dict]):
    payload = tmp_path / "volumes.json"
    payload.write_text(json.dumps({"Volumes": volumes}))
    return _run_script(tmp_path, "platform/sweep-ebs-volumes.sh", {"aws": FAKE_AWS},
                       {"EKS_CLUSTER_NAME": "test-cluster", "FAKE_AWS_JSON": str(payload)})


def _volume(volume_id: str, state: str = "available", tagged: bool = True) -> dict:
    tags = [{"Key": "microservices-lab/cluster", "Value": "test-cluster"}] if tagged else []
    return {"VolumeId": volume_id, "State": state, "Tags": tags}


def _deletes(record: Path) -> list[list[str]]:
    return [call for call in _recorded_calls(record) if call[:2] == ["ec2", "delete-volume"]]


def test_sweep_ebs_volumes_requests_cluster_tag_and_available_status(tmp_path):
    result, record = _sweep(tmp_path, [])
    assert result.returncode == 0, result.stderr
    first = _recorded_calls(record)[0]
    assert first[:3] == ["ec2", "describe-volumes", "--filters"]
    assert "Name=tag:microservices-lab/cluster,Values=test-cluster" in first
    assert "Name=status,Values=available" in first


def test_sweep_ebs_volumes_deletes_each_matching_volume_and_prints_one_line(tmp_path):
    result, record = _sweep(tmp_path, [_volume("vol-1"), _volume("vol-2")])
    assert result.returncode == 0, result.stderr
    assert _deletes(record) == [["ec2", "delete-volume", "--volume-id", "vol-1"],
                                ["ec2", "delete-volume", "--volume-id", "vol-2"]]
    assert result.stdout.splitlines() == ["Deleted EBS volume vol-1", "Deleted EBS volume vol-2"]


def test_sweep_ebs_volumes_with_no_matches_is_success_without_deletes(tmp_path):
    result, record = _sweep(tmp_path, [])
    assert result.returncode == 0, result.stderr
    assert _deletes(record) == [] and result.stdout == ""


def test_sweep_ebs_volumes_ignores_untagged_or_non_available_volumes(tmp_path):
    result, record = _sweep(tmp_path, [_volume("vol-untagged", tagged=False), _volume("vol-in-use", state="in-use")])
    assert result.returncode == 0, result.stderr
    assert _deletes(record) == [] and result.stdout == ""
    assert "vol-untagged" not in result.stdout + result.stderr and "vol-in-use" not in result.stdout + result.stderr


def test_sweep_ebs_volumes_requires_cluster_name(tmp_path):
    result, record = _run_script(tmp_path, "platform/sweep-ebs-volumes.sh", {"aws": FAKE_AWS}, {"EKS_CLUSTER_NAME": ""})
    assert result.returncode == 2 and "set EKS_CLUSTER_NAME" in result.stderr
    assert _recorded_calls(record) == []


@pytest.mark.parametrize("script", ["litellm/deploy/down.sh", "platform/sweep-ebs-volumes.sh"])
def test_cleanup_scripts_pass_bash_syntax_check(script):
    result = subprocess.run(["bash", "-n", str(REPO_ROOT / script)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


# ---------------------------------------------------------------- the destroy job

def _workflow_text() -> str:
    return read(".github/workflows/deploy.yaml")


def _job_block(text: str, job: str) -> str:
    lines = []
    for line in text.split(f"\n  {job}:\n", 1)[1].splitlines():
        if line.startswith("  ") and not line.startswith("    ") and line.strip():
            break
        lines.append(line)
    return "\n".join(lines) + "\n"


def _step_names(block: str) -> list[str]:
    return re.findall(r"^      - name: (.+)$", block, re.MULTILINE)


def _step_block(block: str, name: str) -> str:
    return block.split(f"      - name: {name}\n", 1)[1].split("\n      - name:", 1)[0]


def test_destroy_job_deletes_litellm_immediately_after_application_resources():
    block = _job_block(_workflow_text(), "destroy")
    names = _step_names(block)
    index = names.index("Delete application resources (releases the LoadBalancer)")
    assert names[index + 1] == "Delete LiteLLM (releases its volume and load balancer)"
    step = _step_block(block, "Delete LiteLLM (releases its volume and load balancer)")
    assert 'run: bash ./litellm/deploy/down.sh || echo "No LiteLLM to delete."' in [line.strip() for line in step.splitlines()]


def test_destroy_job_deletes_litellm_before_node_groups():
    names = _step_names(_job_block(_workflow_text(), "destroy"))
    assert names.index("Delete LiteLLM (releases its volume and load balancer)") < \
        names.index("Delete node groups (EKS refuses to delete a cluster that has them)")


def test_destroy_job_sweeps_ebs_volumes_after_terraform_destroy_before_diagnostics():
    block = _job_block(_workflow_text(), "destroy")
    names = _step_names(block)
    assert names[names.index("Terraform destroy") + 1] == "Sweep orphaned EBS volumes"
    assert names.index("Sweep orphaned EBS volumes") < names.index("Diagnostics")
    assert names[-1] == "Diagnostics"
    step = _step_block(block, "Sweep orphaned EBS volumes")
    assert "if: always()" in step and "platform/sweep-ebs-volumes.sh" in step
