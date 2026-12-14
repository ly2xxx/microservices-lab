"""AWS assist tools fix (docs/aws-assist-tools-fix.md): the tools server's own Secret, internal-only access and the
UI wiring. Text checks and a fake kubectl on PATH; no network, no Kubernetes."""
from __future__ import annotations

import base64
import hashlib
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "registry.example/aws-assist-tools:test"
SUCCESS = "AWS assist tools: http://aws-assist-tools.aws-assist.svc.cluster.local/mcp (in-cluster only)"

FAKE_KUBECTL = r"""#!/usr/bin/env bash
{ printf -- '---CALL---\n'; printf '%s\n' "$@"; } >> "$RECORD"
case "$1" in
  apply)
    if [ "$2" = "-f" ] && [ "$3" = "-" ]; then cat > "$STDIN_DIR/apply-stdin.yaml"
    elif [ "$2" = "-f" ]; then cp "$3" "$STDIN_DIR/applied-$(basename "$3").yaml"; fi ;;
  rollout) exit "${FAKE_ROLLOUT_EXIT:-0}" ;;
  get) echo "unexpected get" >&2; exit 42 ;;
esac
exit 0
"""


def _run_up(tmp_path: Path, token: str | None, rollout_exit: int = 0, image: str | None = IMAGE):
    bin_dir, stdin_dir = tmp_path / "bin", tmp_path / "stdin"
    bin_dir.mkdir(exist_ok=True)
    stdin_dir.mkdir(exist_ok=True)
    kubectl = bin_dir / "kubectl"
    kubectl.write_text(FAKE_KUBECTL)
    kubectl.chmod(0o755)
    record = tmp_path / "record"
    env = {k: v for k, v in os.environ.items() if k not in ("AWS_ASSIST_TOOLS_IMAGE", "INSPECTOR_TOKEN")}
    env.update(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", RECORD=str(record), STDIN_DIR=str(stdin_dir),
               FAKE_ROLLOUT_EXIT=str(rollout_exit))
    if image is not None:
        env["AWS_ASSIST_TOOLS_IMAGE"] = image
    if token is not None:
        env["INSPECTOR_TOKEN"] = token
    proc = subprocess.run(["bash", "aws-assist-tools/deploy/up.sh"], cwd=ROOT, env=env, text=True,
                          capture_output=True, timeout=30, check=False)
    return proc, record, stdin_dir


def _calls(record: Path) -> list[list[str]]:
    if not record.exists():
        return []
    return [chunk.strip("\n").splitlines() for chunk in record.read_text().split("---CALL---\n") if chunk.strip()]


def _rendered(stdin_dir: Path) -> str:
    [path] = list(stdin_dir.glob("applied-*.yaml"))
    return path.read_text()


def _annotation(stdin_dir: Path) -> str:
    return re.search(r'aws-assist-tools/secret-sha256: "([^"]*)"', _rendered(stdin_dir)).group(1)


def _document(path: str, kind: str, name: str) -> str:
    text = (ROOT / path).read_text(encoding="utf-8")
    for doc in re.split(r"^---\s*$", text, flags=re.M):
        if re.search(rf"^kind: {kind}$", doc, re.M) and re.search(rf"^  name: {name}$", doc, re.M):
            return doc
    raise AssertionError(f"no {kind} {name} in {path}")


def _step_block(workflow: str, job: str, name: str) -> tuple[list[str], str]:
    job_text = workflow[workflow.index(f"\n  {job}:\n"):]
    following = re.search(r"\n  [a-z][a-z0-9_-]*:\n", job_text[1:])
    job_text = job_text[:following.start() + 1] if following else job_text
    names = re.findall(r"^      - name: (.+)$", job_text, re.M)
    start = job_text.index(f"      - name: {name}\n")
    end = job_text.find("\n      - name: ", start + 1)
    return names, job_text[start:end if end != -1 else len(job_text)]


# Phase 1: the Secret and the rollout wait.

def test_workflow_tools_deploy_step_sets_inspector_token_from_litellm_master_key():
    workflow = (ROOT / ".github" / "workflows" / "deploy.yaml").read_text(encoding="utf-8")
    names, step = _step_block(workflow, "deploy", "Deploy AWS assist tools")
    assert names.index("Deploy AWS assist tools") == names.index("Deploy AWS assist UI") + 1
    assert "aws-assist-tools/deploy/up.sh" in step
    assert "INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}" in step


def test_manifest_inspector_token_secret_and_annotation():
    deployment = _document("aws-assist-tools/deploy/aws-assist-tools.yaml", "Deployment", "aws-assist-tools")
    assert re.search(r"- name: INSPECTOR_TOKEN\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: aws-assist-tools\n"
                     r"\s+key: inspector_token\n", deployment)
    assert re.search(r"- name: ASSIST_UI_TOKEN\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: aws-assist-ui\n"
                     r"\s+key: token\n", deployment)
    assert re.search(r'^      annotations:\n        aws-assist-tools/secret-sha256: "__SECRET_SHA256__"$', deployment, re.M)


def test_up_requires_image_and_accepts_empty_token(tmp_path):
    (tmp_path / "a").mkdir()
    proc, _, _ = _run_up(tmp_path / "a", "x", image=None)
    assert proc.returncode == 1 and "AWS_ASSIST_TOOLS_IMAGE" in proc.stderr
    (tmp_path / "b").mkdir()
    proc, _, stdin_dir = _run_up(tmp_path / "b", "")
    assert proc.returncode == 0, proc.stderr
    secret = (stdin_dir / "apply-stdin.yaml").read_text()
    for part in ("name: aws-assist-tools", "namespace: aws-assist", 'inspector_token: ""'):
        assert part in secret, part


def test_up_applies_secret_through_stdin_and_never_prints_token(tmp_path):
    token = "tok-plan-123"
    token_b64 = base64.b64encode(token.encode()).decode()
    secret_sha256 = hashlib.sha256(token_b64.encode()).hexdigest()
    proc, record, stdin_dir = _run_up(tmp_path, token)
    assert proc.returncode == 0, proc.stderr
    assert f'inspector_token: "{token_b64}"' in (stdin_dir / "apply-stdin.yaml").read_text()
    rendered = _rendered(stdin_dir)
    assert f"image: {IMAGE}" in rendered
    assert f'aws-assist-tools/secret-sha256: "{secret_sha256}"' in rendered
    calls = _calls(record)
    assert ["apply", "-f", "-"] in calls
    assert ["rollout", "status", "deployment/aws-assist-tools", "-n", "aws-assist", "--timeout=180s"] in calls
    assert not [call for call in calls if call[0] == "get"]
    assert proc.stdout.strip().splitlines()[-1] == SUCCESS
    for text in (proc.stdout, proc.stderr, record.read_text()):
        assert token not in text and token_b64 not in text


def test_up_rollout_status_failure_does_not_print_success(tmp_path):
    proc, _, _ = _run_up(tmp_path, "tok", rollout_exit=1)
    assert proc.returncode != 0
    assert SUCCESS not in proc.stdout


def test_secret_hash_annotation_changes_with_token(tmp_path):
    values = []
    for n, token in enumerate(("one", "two", "one")):
        run = tmp_path / str(n)
        run.mkdir()
        proc, _, stdin_dir = _run_up(run, token)
        assert proc.returncode == 0, proc.stderr
        values.append(_annotation(stdin_dir))
    assert values[0] != values[1]
    assert values[0] == values[2]


# Phase 2: internal-only Service and NetworkPolicy.

MANIFEST = "aws-assist-tools/deploy/aws-assist-tools.yaml"


def test_service_is_internal_only_cluster_ip():
    block = _document(MANIFEST, "Service", "aws-assist-tools")
    assert "\n  type:" not in block
    assert "selector:\n    app: aws-assist-tools" in block
    assert "- name: http\n      port: 80\n      targetPort: 8080" in block


def test_network_policy_allows_only_ui_pods_on_8080():
    block = _document(MANIFEST, "NetworkPolicy", "aws-assist-tools")
    for part in ("namespace: aws-assist", "podSelector:\n    matchLabels:\n      app: aws-assist-tools",
                 "policyTypes:\n    - Ingress",
                 "from:\n        - podSelector:\n            matchLabels:\n              app: aws-assist-ui",
                 "ports:\n        - protocol: TCP\n          port: 8080"):
        assert part in block, part
    assert block.count("- from:") == 1


def test_readme_documents_internal_access_and_port_forward():
    text = (ROOT / "aws-assist-tools" / "README.md").read_text(encoding="utf-8")
    section = text[text.index("## Running in the cluster"):].split("\n## ", 1)[0]
    for part in ("http://aws-assist-tools.aws-assist.svc.cluster.local/mcp",
                 "kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80",
                 "claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp", "NetworkPolicy",
                 "port-forward", "no login"):
        assert part in section, part
    assert "NLB" not in section


# Phase 3: the UI uses it; the settings say so.

def test_ui_deployment_sets_assist_tools_url_after_tutor_daily_limit():
    deployment = _document("aws-assist-ui/deploy/aws-assist-ui.yaml", "Deployment", "aws-assist-ui")
    env = deployment[deployment.index("env:"):deployment.index("readinessProbe:")]
    assert re.search(r'- name: TUTOR_DAILY_LIMIT\n\s+value: "50"\n(?:\s+#.*\n)?\s+- name: ASSIST_TOOLS_URL\n'
                     r'\s+value: "http://aws-assist-tools\.aws-assist\.svc\.cluster\.local/mcp"', env)


def test_settings_docs_inspector_token_and_assist_tools_url_rows():
    lines = (ROOT / "docs" / "settings.md").read_text(encoding="utf-8").splitlines()
    inspector = next(line for line in lines if line.startswith("| `INSPECTOR_TOKEN`"))
    for part in ("aws-assist-tools", "inspector_token", "LITELLM_MASTER_KEY"):
        assert part in inspector, part
    tools = next(line for line in lines if line.startswith("| `ASSIST_TOOLS_URL`"))
    assert "manifest" in tools and "sets it" in tools
