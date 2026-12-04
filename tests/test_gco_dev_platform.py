"""gco dev instances, piece 2: Terraform, verify-cluster.sh, the manifest and the up/down scripts.

Files are read as text; scripts run with fake `aws`/`kubectl` on PATH. No AWS, network or docker.
"""
from pathlib import Path
import json
import os
import re
import subprocess

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def _fake(tmp_path: Path, name: str, body: str) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    tool = bin_dir / name
    tool.write_text(body, encoding="utf-8")
    tool.chmod(0o755)
    return bin_dir


def run_verify_cluster(tmp_path: Path, env: dict[str, str]) -> tuple[subprocess.CompletedProcess, list[str]]:
    bin_dir = _fake(tmp_path, "aws", '#!/usr/bin/env bash\nprintf \'%s\\n\' "$*" >> "$AWS_LOG"\n')
    log = tmp_path / "aws.log"
    full = {k: v for k, v in os.environ.items() if k != "ECR_REPOSITORIES"}
    full.update(env, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", AWS_LOG=str(log))
    proc = subprocess.run(["bash", "scripts/verify-cluster.sh"], cwd=REPO_ROOT, env=full, text=True, capture_output=True)
    return proc, (log.read_text().splitlines() if log.exists() else [])


CLUSTER = {"AWS_REGION": "eu-west-1", "EKS_CLUSTER_NAME": "flixtube"}


def test_terraform_ecr_repositories_default_includes_gco():
    block = re.search(r'variable "ecr_repositories" \{.*?default\s*=\s*\[(.*?)\]', read("terraform/variables.tf"), re.S)
    for repo in ('"video-streaming"', '"s3-storage"', '"gco"'):
        assert repo in block.group(1)


def test_terraform_gco_ecr_lifecycle_keeps_newest_30():
    text = read("terraform/container-registry.tf")
    for part in ('resource "aws_ecr_lifecycle_policy"', 'aws_ecr_repository.app["gco"]', "imageCountMoreThan",
                 "countNumber = 30", 'type = "expire"'):
        assert part in text


def test_terraform_node_instance_type_and_count_variables():
    text = read("terraform/variables.tf")
    instance = re.search(r'variable "node_instance_type" \{(.*?)\n\}', text, re.S).group(1)
    count = re.search(r'variable "node_count" \{(.*?)\n\}', text, re.S).group(1)
    assert re.search(r"type\s*=\s*string", instance) and re.search(r'default\s*=\s*"t3\.medium"', instance)
    assert re.search(r"type\s*=\s*number", count) and re.search(r"default\s*=\s*1\b", count)


def test_terraform_node_group_uses_node_variables():
    text = read("terraform/kubernetes-cluster.tf")
    assert "instance_types = [var.node_instance_type]" in text
    for field in ("desired_size", "min_size", "max_size"):
        assert re.search(rf"{field}\s*=\s*var\.node_count", text)


def test_verify_cluster_defaults_to_existing_repositories(tmp_path):
    proc, calls = run_verify_cluster(tmp_path, CLUSTER)
    assert proc.returncode == 0, proc.stderr
    checked = [line for line in calls if "ecr describe-repositories --repository-names" in line]
    assert [line.split("--repository-names ")[1].split()[0] for line in checked] == ["video-streaming", "s3-storage"]


def test_verify_cluster_checks_ecr_repositories_env(tmp_path):
    proc, calls = run_verify_cluster(tmp_path, {**CLUSTER, "ECR_REPOSITORIES": "gco custom-repo"})
    assert proc.returncode == 0, proc.stderr
    checked = [line for line in calls if "ecr describe-repositories --repository-names" in line]
    assert [line.split("--repository-names ")[1].split()[0] for line in checked] == ["gco", "custom-repo"]


# ---------------------------------------------------------------- namespace and manifest

def namespace_for(user: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "scripts/gco-dev-namespace.sh", user], cwd=REPO_ROOT, text=True, capture_output=True)


def manifest_documents(rendered: str) -> list[str]:
    return [doc for doc in rendered.split("\n---") if doc.strip() and "kind:" in doc]


def render_gco_manifest() -> str:
    env = dict(os.environ, NAMESPACE="gco-alice-smith", OWNER="Alice_Smith", EXPIRES_AT="1893456000",
               GCO_IMAGE="registry.example.com/gco:gco-alice-smith-abcdef123456")
    return subprocess.run(["envsubst", "${NAMESPACE} ${OWNER} ${EXPIRES_AT} ${GCO_IMAGE}"],
                          input=read("kubernetes/gco-dev.yaml"), text=True, capture_output=True, check=True,
                          cwd=REPO_ROOT, env=env).stdout


def document(kind: str) -> str:
    return next(doc for doc in manifest_documents(render_gco_manifest()) if f"kind: {kind}\n" in doc)


def test_namespace_script_normalizes_alice_smith():
    proc = namespace_for("Alice_Smith")
    assert (proc.returncode, proc.stdout) == (0, "gco-alice-smith\n")


def test_namespace_script_caps_length_at_63():
    proc = namespace_for("a" * 100)
    assert proc.returncode == 0 and len(proc.stdout.strip()) == 63


def test_namespace_script_removes_trailing_dash_after_truncation():
    proc = namespace_for("a" * 58 + "_" + "b" * 10)  # "gco-" + 58 a's + "-" is 63 characters
    assert proc.returncode == 0 and proc.stdout.strip() == "gco-" + "a" * 58


def test_namespace_script_empty_argument_exits_2():
    proc = namespace_for("")
    assert (proc.returncode, proc.stdout) == (2, "") and proc.stderr


def test_namespace_script_passes_bash_syntax_check():
    assert subprocess.run(["bash", "-n", "scripts/gco-dev-namespace.sh"], cwd=REPO_ROOT).returncode == 0


def test_rendered_manifest_namespace_labels():
    doc = document("Namespace")
    for part in ("name: gco-alice-smith", "app.kubernetes.io/part-of: gco-dev", "gco-dev/owner: Alice_Smith",
                 'gco-dev/expires-at: "1893456000"'):
        assert part in doc


def test_rendered_manifest_deployment_strategy_and_pod_security_context():
    doc = document("Deployment")
    for part in ("name: gco", "replicas: 1", "type: Recreate", "runAsUser: 1000", "runAsGroup: 1000", "fsGroup: 1000"):
        assert part in doc


def test_rendered_manifest_container_image_port_and_resources():
    doc = document("Deployment")
    for part in ("image: registry.example.com/gco:gco-alice-smith-abcdef123456", "imagePullPolicy: Always",
                 "containerPort: 8501", "cpu: 100m", "memory: 320Mi", "memory: 768Mi"):
        assert part in doc


def test_rendered_manifest_readiness_and_liveness_probes():
    doc = document("Deployment")
    assert "readinessProbe:" in doc and "livenessProbe:" in doc and doc.count("path: /_stcore/health") == 2


def test_rendered_manifest_secret_and_empty_dir_mounts():
    doc = document("Deployment")
    for part in ("secretName: gco-secrets", "mountPath: /app/.streamlit/secrets.toml", "subPath: secrets.toml",
                 "readOnly: true", "emptyDir: {}", "mountPath: /app/data"):
        assert part in doc


def test_rendered_manifest_service_is_load_balancer_on_port_80():
    doc = document("Service")
    for part in ("name: gco", "type: LoadBalancer", "port: 80", "targetPort: 8501"):
        assert part in doc


def test_rendered_manifest_contains_no_github_string():
    assert "GITHUB_" not in render_gco_manifest()
