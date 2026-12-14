"""AWS assist companion, piece 4: the tools server deploys. Text-level checks of the Dockerfile, manifest, README and
workflow, and fake `docker`/`kubectl` executables on PATH for the scripts. No Docker, Kubernetes, AWS or network."""
from __future__ import annotations

import os
import pathlib
import re
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPOSITORY = "123.dkr.ecr.eu-west-1.amazonaws.com"
IMAGE = f"{REPOSITORY}/aws-assist-tools:abc123"

FAKE_DOCKER = r"""#!/usr/bin/env bash
printf '%s\t' "$@" >> "$DOCKER_LOG"
printf '\n' >> "$DOCKER_LOG"
echo docker-output
"""

FAKE_KUBECTL = r"""#!/usr/bin/env bash
n=$(find "$KUBECTL_RECORD" -maxdepth 1 -name '*.args' -type f | wc -l)
printf '%s\n' "$@" > "$KUBECTL_RECORD/$n.args"
case "$1" in
  apply)
    prev=""
    for arg in "$@"; do
      if [ "$prev" = "-f" ]; then
        if [ "$arg" = "-" ]; then cat > /dev/null; else cp "$arg" "$KUBECTL_APPLIED"; fi
      fi
      prev="$arg"
    done
    ;;
  rollout) exit "${FAKE_ROLLOUT_EXIT:-0}" ;;
  get) printf '%s\n' "tools.example.com" ;;
esac
exit 0
"""


def _write_executable(path: pathlib.Path, text: str) -> None:
    path.write_text(text)
    path.chmod(0o755)


def _env(tmp_path, **overrides):
    bin_dir, record = tmp_path / "bin", tmp_path / "record"
    bin_dir.mkdir(exist_ok=True)
    record.mkdir(exist_ok=True)
    _write_executable(bin_dir / "docker", FAKE_DOCKER)
    _write_executable(bin_dir / "kubectl", FAKE_KUBECTL)
    env = {k: v for k, v in os.environ.items()
           if k not in ("ECR_REGISTRY", "VERSION", "AWS_ASSIST_TOOLS_IMAGE", "DOCKER_LOG", "KUBECTL_RECORD")}
    env.update(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", DOCKER_LOG=str(tmp_path / "docker.log"),
               KUBECTL_RECORD=str(record), KUBECTL_APPLIED=str(tmp_path / "applied.yaml"))
    env.update(overrides)
    return env


def _run(script: str, env):
    return subprocess.run(["bash", script], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)


def _calls(record) -> list[list[str]]:
    return [path.read_text().splitlines() for path in sorted(pathlib.Path(record).glob("*.args"))]


# Phase 1: image, manifest, deploy scripts and README.

def test_dockerfile_contract():
    text = (ROOT / "aws-assist-tools" / "Dockerfile").read_text()
    lines = [line for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]
    assert lines[0] == "FROM python:3.13.18-slim"
    assert "RUN pip install --no-cache-dir -r aws-assist-tools/requirements.txt" in text
    assert "COPY aws-assist-tools/server.py /app/server.py" in text
    assert "USER 65534" in text
    assert 'CMD ["python", "-B", "/app/server.py"]' in text


def test_dockerignore_allows_tools():
    assert "!aws-assist-tools/" in (ROOT / ".dockerignore").read_text().splitlines()


def test_requirements_unchanged():
    assert "mcp==1.30.0" in (ROOT / "aws-assist-tools" / "requirements.txt").read_text().splitlines()
    assert "-r aws-assist-tools/requirements.txt" in (ROOT / "requirements-dev.txt").read_text().splitlines()


def test_build_image_success(tmp_path):
    env = _env(tmp_path, ECR_REGISTRY=REPOSITORY, VERSION="abc123")
    proc = _run("aws-assist-tools/deploy/build-image.sh", env)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == IMAGE + "\n"
    assert "docker-output" in proc.stderr
    calls = [[part for part in line.split("\t") if part] for line in (tmp_path / "docker.log").read_text().splitlines()]
    assert calls == [["build", "-f", "aws-assist-tools/Dockerfile", "-t", IMAGE, "."], ["push", IMAGE]]


@pytest.mark.parametrize("name", ["ECR_REGISTRY", "VERSION"])
def test_build_image_missing_env(tmp_path, name):
    env = _env(tmp_path, ECR_REGISTRY=REPOSITORY, VERSION="abc123")
    del env[name]
    proc = _run("aws-assist-tools/deploy/build-image.sh", env)
    assert proc.returncode == 2, proc.stderr
    assert name in proc.stderr
    assert not (tmp_path / "docker.log").exists()


def test_manifest_contract():
    text = (ROOT / "aws-assist-tools" / "deploy" / "aws-assist-tools.yaml").read_text()
    documents = [document for document in re.split(r"^---\s*$", text, flags=re.M) if re.search(r"^kind:", document, re.M)]
    deployment = next(document for document in documents
                      if re.search(r"^kind: Deployment$", document, re.M)
                      and re.search(r"^  name: aws-assist-tools$", document, re.M))
    service = next(document for document in documents
                   if re.search(r"^kind: Service$", document, re.M)
                   and re.search(r"^  name: aws-assist-tools$", document, re.M))
    for document in (deployment, service):
        assert re.search(r"^  namespace: aws-assist$", document, re.M)
    assert not re.search(r"^  type:", service, re.M)  # ClusterIP: internal only (docs/aws-assist-tools-fix.md)
    policy = next(document for document in documents
                  if re.search(r"^kind: NetworkPolicy$", document, re.M)
                  and re.search(r"^  name: aws-assist-tools$", document, re.M))
    assert re.search(r"^  namespace: aws-assist$", policy, re.M)
    assert "podSelector:\n    matchLabels:\n      app: aws-assist-tools" in policy
    assert "- podSelector:\n            matchLabels:\n              app: aws-assist-ui" in policy
    assert "- protocol: TCP\n          port: 8080" in policy
    assert re.search(r"^      port: 80$", service, re.M)
    assert re.search(r"^      targetPort: 8080$", service, re.M)
    assert re.search(r"^          image: __IMAGE__$", deployment, re.M)
    assert re.search(r"^            - containerPort: 8080$", deployment, re.M)
    for name, secret, key in (("ASSIST_UI_TOKEN", "aws-assist-ui", "token"),
                              ("INSPECTOR_TOKEN", "aws-assist-tools", "inspector_token")):
        assert re.search(rf"- name: {name}\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: {secret}\n\s+key: {key}\n",
                         deployment), name
    assert 'aws-assist-tools/secret-sha256: "__SECRET_SHA256__"' in deployment
    for part in ("runAsNonRoot: true", "readOnlyRootFilesystem: true", 'drop: ["ALL"]'):
        assert part in deployment, part
    selector = [line.strip() for line in
                re.search(r"^  selector:\n((?:    .+\n)+)", service, re.M).group(1).splitlines()]
    labels = [line.strip() for line in
              re.search(r"^      labels:\n((?:        .+\n)+)", deployment, re.M).group(1).splitlines()]
    assert selector == labels


def test_up_script_applies_replaced_manifest_and_prints_address(tmp_path):
    token = "tok-companion-4"
    env = _env(tmp_path, AWS_ASSIST_TOOLS_IMAGE=IMAGE, INSPECTOR_TOKEN=token)
    proc = _run("aws-assist-tools/deploy/up.sh", env)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip().splitlines()[-1] == (
        "AWS assist tools: http://aws-assist-tools.aws-assist.svc.cluster.local/mcp (in-cluster only)")
    applied = (tmp_path / "applied.yaml").read_text()
    assert IMAGE in applied
    assert "__IMAGE__" not in applied and "__SECRET_SHA256__" not in applied
    calls = _calls(tmp_path / "record")
    assert calls[0] == ["apply", "-f", "-"]
    assert calls[1][:2] == ["apply", "-f"] and calls[1][2] != "-"
    assert calls[2] == ["rollout", "status", "deployment/aws-assist-tools", "-n", "aws-assist", "--timeout=180s"]
    assert not [call for call in calls if call[0] == "get"]
    token_b64 = __import__("base64").b64encode(token.encode()).decode()
    for text in (proc.stdout, proc.stderr):
        assert token not in text and token_b64 not in text


def test_up_script_requires_image(tmp_path):
    env = _env(tmp_path)
    proc = _run("aws-assist-tools/deploy/up.sh", env)
    assert proc.returncode != 0
    assert "AWS_ASSIST_TOOLS_IMAGE" in proc.stderr
    assert _calls(tmp_path / "record") == []


def test_down_script_deletes_manifest(tmp_path):
    env = _env(tmp_path)
    proc = _run("aws-assist-tools/deploy/down.sh", env)
    assert proc.returncode == 0, proc.stderr
    [call] = _calls(tmp_path / "record")
    assert call[:3] == ["delete", "-f", "aws-assist-tools/deploy/aws-assist-tools.yaml"]
    assert "--ignore-not-found" in call


def test_readme_documents_cluster_access():
    text = (ROOT / "aws-assist-tools" / "README.md").read_text()
    assert "http://aws-assist-tools.aws-assist.svc.cluster.local/mcp" in text
    assert "kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80" in text
    assert "NLB" not in text and "NetworkPolicy" in text and "no login" in text
    assert "claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp" in text
