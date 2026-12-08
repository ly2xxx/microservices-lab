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
    assert re.search(r"type\s*=\s*string", instance) and re.search(r'default\s*=\s*"c7i-flex\.large"', instance)
    assert re.search(r"type\s*=\s*number", count) and re.search(r"default\s*=\s*1\b", count)


def test_terraform_node_group_uses_node_variables():
    text = read("terraform/kubernetes-cluster.tf")
    assert "instance_types = [var.node_instance_type]" in text
    # Desired is the starting size; the Cluster Autoscaler moves it between min and max.
    for field, variable in (("desired_size", "node_count"), ("min_size", "node_min_count"),
                            ("max_size", "node_max_count")):
        assert re.search(rf"{field}\s*=\s*var\.{variable}\b", text)
    assert "ignore_changes = [scaling_config[0].desired_size]" in text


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


def test_rendered_manifest_disables_xsrf_so_the_scorecard_upload_is_not_403():
    # st.file_uploader PUTs to /_stcore/upload_file, and that route answers 403 "XSRF token missing or
    # invalid" when the browser's token does not match the _streamlit_xsrf cookie. Behind the NLB the
    # upload never carried a valid token, so every scorecard photo failed before gco's code ran and the
    # app logs stayed empty. The env var overrides the image's enableXsrfProtection = true.
    doc = document("Deployment")
    assert "name: STREAMLIT_SERVER_ENABLE_XSRF_PROTECTION" in doc
    assert 'value: "false"' in doc


def test_rendered_manifest_secret_and_empty_dir_mounts():
    doc = document("Deployment")
    for part in ("secretName: gco-secrets", "mountPath: /app/.streamlit/secrets.toml", "subPath: secrets.toml",
                 "readOnly: true", "emptyDir: {}", "mountPath: /app/data"):
        assert part in doc


def test_rendered_manifest_root_filesystem_is_read_only():
    doc = document("Deployment")
    assert doc.count("readOnlyRootFilesystem: true") == 2 and doc.count("allowPrivilegeEscalation: false") == 2
    for mount in ("mountPath: /app/data", "mountPath: /app/backup", "mountPath: /tmp"):
        assert mount in doc
    assert doc.count("emptyDir: {}") == 3


def test_rendered_manifest_seeds_backup_from_the_image():
    doc = document("Deployment")
    init = doc[doc.index("initContainers:"):doc.index("      containers:")]
    assert "image: registry.example.com/gco:gco-alice-smith-abcdef123456" in init
    # -r, not -a: uid 1000 can't preserve ownership on the root-owned emptyDir (found on EKS).
    assert 'command: ["sh", "-c", "cp -r /app/backup/. /seed/"]' in init
    assert "name: gco-backup" in init and "mountPath: /seed" in init


def test_rendered_manifest_service_is_load_balancer_on_port_80():
    doc = document("Service")
    for part in ("name: gco", "type: LoadBalancer", "port: 80", "targetPort: 8501"):
        assert part in doc


def test_rendered_manifest_service_is_internet_facing():
    # With the AWS Load Balancer Controller installed, a LoadBalancer Service without this annotation gets an
    # internal NLB, and gco dev's "Wait for LoadBalancer endpoint" times out (gco dev run #15).
    assert "service.beta.kubernetes.io/aws-load-balancer-scheme: internet-facing" in document("Service")


def test_rendered_manifest_contains_no_github_string():
    assert "GITHUB_" not in render_gco_manifest()


# ---------------------------------------------------------------- up and down, with a fake kubectl

FAKE_KUBECTL = r'''#!/usr/bin/env python3
# Records each call. In `create ... | apply`, both run at once: stdin is read first and the
# index taken under a lock, so a call is numbered when its input is complete.
import fcntl, json, os, pathlib, sys
record = pathlib.Path(os.environ["KUBECTL_RECORD_DIR"])
record.mkdir(exist_ok=True)
args = sys.argv[1:]
data = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
with (record / "lock").open("w") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    calls = record / "calls.jsonl"
    index = len(calls.read_text().splitlines()) if calls.exists() else 0
    (record / f"stdin-{index}.txt").write_text(data)
    with calls.open("a") as out:
        out.write(json.dumps({"index": index, "args": args}) + "\n")
if args[:3] == ["create", "secret", "generic"] and "--dry-run=client" in args:
    body = "\n".join("    " + line for line in data.splitlines())
    print("apiVersion: v1\nkind: Secret\nmetadata:\n  name: gco-secrets\nstringData:\n  secrets.toml: |\n" + body)
'''

UP_ENV = {"NAMESPACE": "gco-alice-smith", "OWNER": "alice-smith", "EXPIRES_AT": "1893456000",
          "GCO_IMAGE": "registry.example.com/gco:gco-alice-smith-abcdef123456", "ADMIN_TOKEN": "admin-secret-1"}
CLEARED = ("NAMESPACE", "OWNER", "EXPIRES_AT", "GCO_IMAGE", "ADMIN_TOKEN", "OLLAMA_API_KEY", "OLLAMA_MODEL",
           "ECR_REPOSITORIES", "AWS_REGION", "EKS_CLUSTER_NAME")


def run_script_with_fake_kubectl(tmp_path: Path, script: str, env: dict[str, str]) -> subprocess.CompletedProcess:
    bin_dir = _fake(tmp_path, "kubectl", FAKE_KUBECTL)
    full = {k: v for k, v in os.environ.items() if k not in CLEARED}
    full.update(env, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                KUBECTL_RECORD_DIR=str(tmp_path / "kubectl-record"))
    return subprocess.run(["bash", script], cwd=REPO_ROOT, env=full, text=True, capture_output=True,
                          stdin=subprocess.DEVNULL)


def read_kubectl_calls(tmp_path: Path) -> list[dict]:
    calls = tmp_path / "kubectl-record" / "calls.jsonl"
    return [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []


def read_kubectl_stdin(tmp_path: Path, index: int) -> str:
    return (tmp_path / "kubectl-record" / f"stdin-{index}.txt").read_text()


@pytest.mark.parametrize("missing", ["NAMESPACE", "OWNER", "EXPIRES_AT", "GCO_IMAGE", "ADMIN_TOKEN"])
def test_up_requires_all_required_env_before_kubectl(tmp_path, missing):
    env = {k: v for k, v in UP_ENV.items() if k != missing}
    proc = run_script_with_fake_kubectl(tmp_path, "scripts/gco-dev-up.sh", env)
    assert proc.returncode != 0 and missing in proc.stderr
    assert read_kubectl_calls(tmp_path) == []


@pytest.mark.parametrize("name", [*UP_ENV, "OLLAMA_API_KEY", "OLLAMA_MODEL"])
@pytest.mark.parametrize("bad", ['quo"te', "back\\slash", "line\nbreak", "carriage\rreturn"])
def test_up_rejects_quote_or_backslash_before_kubectl(tmp_path, name, bad):
    proc = run_script_with_fake_kubectl(tmp_path, "scripts/gco-dev-up.sh", {**UP_ENV, name: bad})
    assert proc.returncode != 0 and name in proc.stderr
    assert read_kubectl_calls(tmp_path) == []


def test_up_applies_manifest_secret_and_rollout_in_order(tmp_path):
    proc = run_script_with_fake_kubectl(tmp_path, "scripts/gco-dev-up.sh", UP_ENV)
    assert proc.returncode == 0, proc.stderr
    calls = [call["args"] for call in read_kubectl_calls(tmp_path)]
    assert len(calls) == 4
    assert calls[0] == ["apply", "-f", "-"] and "kind: Deployment" in read_kubectl_stdin(tmp_path, 0)
    assert calls[1][:3] == ["create", "secret", "generic"]
    for part in ("--dry-run=client", "-o", "yaml", "--from-file=secrets.toml=/dev/stdin", "--namespace", "gco-alice-smith"):
        assert part in calls[1]
    assert calls[2] == ["apply", "-f", "-"]
    assert "kind: Secret" in read_kubectl_stdin(tmp_path, 2) and "name: gco-secrets" in read_kubectl_stdin(tmp_path, 2)
    assert calls[3] == ["rollout", "status", "deployment/gco", "-n", "gco-alice-smith", "--timeout=300s"]


@pytest.mark.parametrize("ollama", [{}, {"OLLAMA_API_KEY": "key-1"}, {"OLLAMA_MODEL": "model-1"},
                                    {"OLLAMA_API_KEY": "key-1", "OLLAMA_MODEL": "model-1"}])
def test_up_secret_includes_only_set_ollama_keys(tmp_path, ollama):
    proc = run_script_with_fake_kubectl(tmp_path, "scripts/gco-dev-up.sh", {**UP_ENV, **ollama})
    assert proc.returncode == 0, proc.stderr
    create = next(c for c in read_kubectl_calls(tmp_path) if c["args"][:2] == ["create", "secret"])
    secret = read_kubectl_stdin(tmp_path, create["index"])
    assert 'ADMIN_TOKEN = "admin-secret-1"' in secret and "GITHUB_" not in secret
    for key in ("OLLAMA_API_KEY", "OLLAMA_MODEL"):
        assert (key in secret) == (key in ollama)


def test_up_does_not_print_secret_values(tmp_path):
    env = {**UP_ENV, "ADMIN_TOKEN": "admin-unique-7", "OLLAMA_API_KEY": "key-unique-8", "OLLAMA_MODEL": "model-unique-9"}
    proc = run_script_with_fake_kubectl(tmp_path, "scripts/gco-dev-up.sh", env)
    assert proc.returncode == 0, proc.stderr
    for value in ("admin-unique-7", "key-unique-8", "model-unique-9"):
        assert value not in proc.stdout + proc.stderr


def test_up_updates_manifest_image_and_expiry(tmp_path):
    for run, (image, expiry) in enumerate([("registry/gco:one", "1893456000"), ("registry/gco:two", "1893459600")]):
        workdir = tmp_path / f"run-{run}"
        workdir.mkdir()
        proc = run_script_with_fake_kubectl(workdir, "scripts/gco-dev-up.sh",
                                            {**UP_ENV, "GCO_IMAGE": image, "EXPIRES_AT": expiry})
        assert proc.returncode == 0, proc.stderr
        manifest = read_kubectl_stdin(workdir, 0)
        assert f"image: {image}" in manifest and f'gco-dev/expires-at: "{expiry}"' in manifest


def test_down_requires_namespace_before_kubectl(tmp_path):
    proc = run_script_with_fake_kubectl(tmp_path, "scripts/gco-dev-down.sh", {})
    assert proc.returncode != 0 and "NAMESPACE" in proc.stderr
    assert read_kubectl_calls(tmp_path) == []


def test_down_deletes_namespace_idempotently(tmp_path):
    proc = run_script_with_fake_kubectl(tmp_path, "scripts/gco-dev-down.sh", {"NAMESPACE": "gco-alice-smith"})
    assert proc.returncode == 0, proc.stderr
    # Read-only probes (scorecard approval's checkpoint-database drop, scripts/gco-dev-db.sh) may come first.
    calls = [c["args"] for c in read_kubectl_calls(tmp_path) if c["args"][:1] != ["get"]]
    assert calls[-1:] == [
        ["delete", "namespace", "gco-alice-smith", "--ignore-not-found", "--wait=true", "--timeout=300s"]]
    assert [c for c in calls if c[:1] == ["delete"]] == calls[-1:]


@pytest.mark.parametrize("script", ["scripts/gco-dev-namespace.sh", "scripts/gco-dev-up.sh", "scripts/gco-dev-down.sh"])
def test_new_scripts_pass_bash_syntax_check(script):
    assert subprocess.run(["bash", "-n", script], cwd=REPO_ROOT).returncode == 0
