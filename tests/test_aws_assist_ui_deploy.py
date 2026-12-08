"""AWS assist UI's deployment (aws-assist-ui epic, piece 3): Terraform, manifests, scripts, workflow and docs.

Offline: files are read as text; scripts run with a fake kubectl on PATH.
"""
import base64
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
ACTIONS = ["ec2:DescribeAddresses", "ec2:DescribeInstances", "ec2:DescribeNatGateways", "ec2:DescribeNetworkInterfaces",
           "ec2:DescribeVolumes", "elasticloadbalancing:DescribeLoadBalancers", "elasticloadbalancing:DescribeTags",
           "elasticloadbalancing:DescribeTargetGroups", "elasticloadbalancing:DescribeTargetHealth", "eks:ListClusters"]


def _read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def _resource_block(text: str, resource_type: str, name: str) -> str:
    start = text.index(f'resource "{resource_type}" "{name}" {{')
    depth = 0
    for i in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0 and text[i] == "}":
            return text[start:i + 1]
    raise AssertionError(f"unterminated {resource_type}.{name}")


def _attr(block: str, name: str) -> str:
    return re.search(rf"^\s*{re.escape(name)}\s*=\s*(.+)$", block, re.M).group(1).strip()


def _actions(block: str) -> list:
    return re.findall(r'"([a-z0-9]+:[A-Za-z]+)"', re.search(r"Action\s*=\s*\[(.*?)\]", block, re.S).group(1))


def _assume(block: str) -> str:
    return " ".join(re.search(r"assume_role_policy = jsonencode\((.*?)\n  \}\)", block, re.S).group(1).split())


# ---------------------------------------------------------------- Terraform

def test_aws_assist_ui_terraform_role():
    iam = _read("terraform/iam.tf")
    role = _resource_block(iam, "aws_iam_role", "aws_assist_ui")
    assert _attr(role, "name") == '"${var.app_name}-aws-assist-ui-role"'
    assert _assume(role) == _assume(_resource_block(iam, "aws_iam_role", "pod_inspector"))


def test_aws_assist_ui_policy_actions_exact():
    policy = _resource_block(_read("terraform/iam.tf"), "aws_iam_role_policy", "aws_assist_ui")
    assert _attr(policy, "role") == "aws_iam_role.aws_assist_ui.id"
    assert _actions(policy) == ACTIONS and len(ACTIONS) == 10
    assert 'Resource = "*"' in policy and policy.count("Action") == 1


def test_aws_assist_ui_pod_identity():
    iam = _read("terraform/iam.tf")
    association = _resource_block(iam, "aws_eks_pod_identity_association", "aws_assist_ui")
    assert _attr(association, "namespace") == '"aws-assist"'
    assert _attr(association, "service_account") == '"aws-assist-ui"'
    assert _attr(association, "role_arn") == "aws_iam_role.aws_assist_ui.arn"
    pod_inspector = _resource_block(iam, "aws_eks_pod_identity_association", "pod_inspector")
    assert _attr(association, "cluster_name") == _attr(pod_inspector, "cluster_name")
    assert "depends_on = [aws_eks_addon.pod_identity]" in association


def test_policy_actions_match_the_calls_graph_makes():
    # A new kind of resource in the diagram can't ship without its IAM action.
    code = _read("aws-assist-ui/graph.py")
    ec2 = set(re.findall(r'_query_ec2_pages\(client, region, "(\w+)"', code))
    elb = set(re.findall(r'_query_elb_pages\(client, region, "(\w+)"', code))
    if "_fetch_tags(" in code:
        elb.add("DescribeTags")
    calls = {f"ec2:{a}" for a in ec2} | {f"elasticloadbalancing:{a}" for a in elb}
    if 'client.rest("eks", region, path)' in code and '"/clusters"' in code:
        calls.add("eks:ListClusters")
    assert calls == set(ACTIONS), calls ^ set(ACTIONS)


# ---------------------------------------------------------------- manifests (text: PyYAML isn't on every runner)

def _docs(path: str) -> list:
    return [d for d in re.split(r"^---\s*$", _read(path), flags=re.M) if re.search(r"^kind:", d, re.M)]


def _doc(text_or_path: str, kind: str, name: str) -> str:
    docs = _docs(text_or_path)
    for d in docs:
        if re.search(rf"^kind: {kind}$", d, re.M) and re.search(rf"^  name: {re.escape(name)}$", d, re.M):
            return d
    raise AssertionError(f"no {kind} {name}")


def _line(text: str, prefix: str) -> str:
    return next(line.strip() for line in text.splitlines() if line.strip().startswith(prefix))


MANIFEST = "kubernetes/aws-assist-ui.yaml"


def test_aws_assist_ui_namespace_and_service_account():
    assert _doc(MANIFEST, "Namespace", "aws-assist")
    sa = _doc(MANIFEST, "ServiceAccount", "aws-assist-ui")
    assert "namespace: aws-assist" in sa


def test_aws_assist_ui_deployment_env_and_command():
    d = _doc(MANIFEST, "Deployment", "aws-assist-ui")
    for part in ("namespace: aws-assist", "replicas: 1", "app: aws-assist-ui", 'checksum/config: "__CHECKSUM__"',
                 "serviceAccountName: aws-assist-ui", 'command: ["python", "-B", "/app/app.py"]', "- containerPort: 8080",
                 "mountPath: /app", "readOnly: true", "name: aws-assist-ui-app"):
        assert part in d, part
    assert re.search(r"- name: ASSIST_UI_TOKEN\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: aws-assist-ui\n\s+key: token\n", d)
    assert re.search(r"- name: REGIONS\n\s+value: \"__REGIONS__\"\n", d)
    for probe in ("readinessProbe", "livenessProbe"):
        assert re.search(probe + r":\n\s+httpGet:\n\s+path: /healthz\n\s+port: 8080\n", d), probe


def test_aws_assist_ui_deployment_security_context():
    d = _doc(MANIFEST, "Deployment", "aws-assist-ui")
    for part in ("runAsNonRoot: true", "runAsUser: 65534", "readOnlyRootFilesystem: true",
                 "allowPrivilegeEscalation: false", 'drop: ["ALL"]'):
        assert part in d, part


def test_aws_assist_ui_has_no_kubernetes_rbac():
    text = _read(MANIFEST)
    for kind in ("Role", "ClusterRole", "RoleBinding", "ClusterRoleBinding"):
        assert not re.search(rf"^kind: {kind}$", text, re.M), kind
    assert "automountServiceAccountToken" not in text  # Pod Identity needs the service account's projected token


def test_aws_assist_ui_clusterip_service():
    s = _doc(MANIFEST, "Service", "aws-assist-ui")
    for part in ("type: ClusterIP", "app: aws-assist-ui", "port: 80", "targetPort: 8080", "namespace: aws-assist"):
        assert part in s, part


def test_aws_assist_ui_public_service():
    public = _doc("kubernetes/aws-assist-ui-public.yaml", "Service", "aws-assist-ui-public")
    pod_inspector = _doc("kubernetes/pod-inspector-public.yaml", "Service", "pod-inspector-public")
    annotations = lambda d: re.search(r"annotations:\n((?:    .+\n)+)", d).group(1)  # noqa: E731
    assert annotations(public) == annotations(pod_inspector)
    for part in ("namespace: aws-assist", "type: LoadBalancer", "app: aws-assist-ui", "port: 80", "targetPort: 8080"):
        assert part in public, part


def test_aws_assist_ui_uses_pod_inspector_image():
    assert _line(_read(MANIFEST), "image:") == _line(_read("kubernetes/pod-inspector.yaml"), "image:")


# ---------------------------------------------------------------- the up and down scripts (fake kubectl)

FAKE_KUBECTL = r"""#!/usr/bin/env bash
n=$(find "$RECORD" -maxdepth 1 -name '*.args' -type f | wc -l)
printf '%s\n' "$@" > "$RECORD/$n.args"
for arg in "$@"; do
  if [ "$arg" = "-" ]; then cat > "$RECORD/$n.stdin"; fi
done
case "$*" in
  "get namespace"*) exit 1 ;;
  "get service aws-assist-ui-public"*) printf '%s' "$FAKE_HOSTNAME" ;;
esac
exit 0
"""


def _fake_kubectl(tmp_path: Path, hostname: str = ""):
    bin_dir, record = tmp_path / "bin", tmp_path / "record"
    bin_dir.mkdir(exist_ok=True)
    record.mkdir(exist_ok=True)
    for name, body in (("kubectl", FAKE_KUBECTL), ("sleep", "#!/usr/bin/env bash\nexit 0\n")):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    return bin_dir, record, hostname


def _run_script(script: str, env: dict, bin_dir: Path, record: Path, hostname: str = "") -> subprocess.CompletedProcess:
    base = {k: v for k, v in os.environ.items()
            if k not in ("AWS_ASSIST_UI_TOKEN", "DEPLOY_PROFILE", "REGIONS", "GITHUB_STEP_SUMMARY")}
    base.update(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", RECORD=str(record), FAKE_HOSTNAME=hostname, **env)
    return subprocess.run(["bash", script], cwd=REPO_ROOT, env=base, capture_output=True, text=True, timeout=60)


def _calls(record: Path) -> list:
    calls = []
    for path in sorted(record.glob("*.args"), key=lambda p: int(p.stem)):
        stdin = record / f"{path.stem}.stdin"
        calls.append({"args": path.read_text().splitlines(), "stdin": stdin.read_text() if stdin.exists() else ""})
    return calls


def _stdin_docs(record: Path) -> list:
    return [c["stdin"] for c in _calls(record) if c["stdin"]]


def _up(tmp_path, env, hostname=""):
    bin_dir, record, _ = _fake_kubectl(tmp_path, hostname)
    return _run_script("scripts/aws-assist-ui-up.sh", env, bin_dir, record, hostname), record


def test_aws_assist_ui_up_configmap_contains_four_files(tmp_path):
    proc, record = _up(tmp_path, {"DEPLOY_PROFILE": "production", "AWS_ASSIST_UI_TOKEN": "tok"})
    assert proc.returncode == 0, proc.stderr
    [configmap] = [d for d in _stdin_docs(record) if "kind: ConfigMap" in d]
    for key in ("app.py", "graph.py", "index.html", "aws.py"):
        assert re.search(rf"^  {re.escape(key)}: \|-?$", configmap, re.M), key
    assert "class AwsClient" in configmap and "def build_graph" in configmap
    # Byte for byte, without PyYAML: each key's block, de-indented, is the file.
    blocks = re.split(r"^  ([\w.]+): \|-?\n", configmap.split("data:\n", 1)[1], flags=re.M)[1:]
    values = {key: "".join(line[4:] + "\n" for line in body.splitlines()) for key, body in zip(blocks[::2], blocks[1::2])}
    for key, path in (("app.py", "aws-assist-ui/app.py"), ("graph.py", "aws-assist-ui/graph.py"),
                      ("index.html", "aws-assist-ui/index.html"), ("aws.py", "pod-inspector/aws.py")):
        assert values[key] == _read(path), key


def test_aws_assist_ui_up_replaces_regions_and_checksum(tmp_path):
    proc, record = _up(tmp_path, {"REGIONS": "eu-west-1,us-east-1", "DEPLOY_PROFILE": "production"})
    assert proc.returncode == 0, proc.stderr
    [deployment] = [d for d in _stdin_docs(record) if "kind: Deployment" in d]
    assert 'value: "eu-west-1,us-east-1"' in deployment and "__REGIONS__" not in deployment
    assert re.search(r'checksum/config: "[0-9a-f]{64}"', deployment) and "__CHECKSUM__" not in deployment
    assert ["rollout", "status", "deployment/aws-assist-ui", "-n", "aws-assist", "--timeout=180s"] in [c["args"] for c in _calls(record)]


def test_aws_assist_ui_up_secret_uses_base64_token(tmp_path):
    proc, record = _up(tmp_path, {"AWS_ASSIST_UI_TOKEN": "s3cret", "DEPLOY_PROFILE": "production"})
    assert proc.returncode == 0, proc.stderr
    [secret] = [d for d in _stdin_docs(record) if "kind: Secret" in d]
    assert f'token: "{base64.b64encode(b"s3cret").decode()}"' in secret


@pytest.mark.parametrize("profile", ["dev", "production", ""])
def test_aws_assist_ui_up_never_prints_token(tmp_path, profile):
    token = "UNIQUE-TOKEN-7d1f"
    summary = tmp_path / "summary.md"
    summary.write_text("")
    proc, record = _up(tmp_path, {"AWS_ASSIST_UI_TOKEN": token, "DEPLOY_PROFILE": profile,
                                  "GITHUB_STEP_SUMMARY": str(summary)}, hostname="abc.elb.amazonaws.com")
    assert proc.returncode == 0, proc.stderr
    assert token not in proc.stdout and token not in proc.stderr and token not in summary.read_text()
    assert not [c for c in _calls(record) if token in " ".join(c["args"])]


@pytest.mark.parametrize("env", [{"REGIONS": "not-a-region"}, {"REGIONS": "eu-west-1;rm"}, {"DEPLOY_PROFILE": "staging"}])
def test_aws_assist_ui_up_rejects_bad_settings_before_kubectl(tmp_path, env):
    proc, record = _up(tmp_path, env)
    assert proc.returncode == 2 and _calls(record) == []


def test_aws_assist_ui_up_public_prints_url(tmp_path):
    summary = tmp_path / "summary.md"
    summary.write_text("")
    proc, record = _up(tmp_path, {"DEPLOY_PROFILE": "dev", "AWS_ASSIST_UI_TOKEN": "tok", "GITHUB_STEP_SUMMARY": str(summary)},
                       hostname="abc.elb.amazonaws.com")
    assert proc.returncode == 0, proc.stderr
    assert ["apply", "-f", "kubernetes/aws-assist-ui-public.yaml"] in [c["args"] for c in _calls(record)]
    assert "AWS assist UI: http://abc.elb.amazonaws.com/" in proc.stdout
    assert "AWS assist UI: http://abc.elb.amazonaws.com/" in summary.read_text()
    assert "::warning title=AWS assist UI is public::" in proc.stdout


@pytest.mark.parametrize("profile,token", [("production", "token"), ("dev", "")])
def test_aws_assist_ui_up_non_public_deletes_public_and_prints_port_forward(tmp_path, profile, token):
    proc, record = _up(tmp_path, {"DEPLOY_PROFILE": profile, "AWS_ASSIST_UI_TOKEN": token})
    assert proc.returncode == 0, proc.stderr
    calls = [c["args"] for c in _calls(record)]
    assert ["apply", "-f", "kubernetes/aws-assist-ui-public.yaml"] not in calls
    assert ["delete", "service", "aws-assist-ui-public", "-n", "aws-assist", "--ignore-not-found"] in calls
    assert "AWS assist UI: kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80" in proc.stdout


def test_aws_assist_ui_up_public_timeout(tmp_path):
    proc, _ = _up(tmp_path, {"DEPLOY_PROFILE": "dev", "AWS_ASSIST_UI_TOKEN": "tok"}, hostname="")
    assert proc.returncode == 1 and "timed out" in proc.stderr and "AWS assist UI: http" not in proc.stdout


def test_aws_assist_ui_up_creates_the_namespace(tmp_path):
    _, record = _up(tmp_path, {"DEPLOY_PROFILE": "production"})
    calls = [c["args"] for c in _calls(record)]
    assert calls[0] == ["get", "namespace", "aws-assist"] and calls[1] == ["create", "namespace", "aws-assist"]


def test_aws_assist_ui_down_deletes_namespace(tmp_path):
    bin_dir, record, _ = _fake_kubectl(tmp_path)
    proc = _run_script("scripts/aws-assist-ui-down.sh", {}, bin_dir, record)
    assert proc.returncode == 0, proc.stderr
    assert [c["args"] for c in _calls(record)] == [
        ["delete", "namespace", "aws-assist", "--ignore-not-found", "--wait=true", "--timeout=300s"]]


@pytest.mark.parametrize("script", ["scripts/aws-assist-ui-up.sh", "scripts/aws-assist-ui-down.sh"])
def test_scripts_are_executable_and_parse(script):
    assert os.access(REPO_ROOT / script, os.X_OK)
    assert subprocess.run(["bash", "-n", script], cwd=REPO_ROOT, capture_output=True).returncode == 0


# ---------------------------------------------------------------- the workflow and the docs

def _job_block(text: str, job_id: str) -> str:
    lines = text.splitlines(keepends=True)
    start = lines.index(f"  {job_id}:\n")
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^  [A-Za-z0-9_-]+:\s*$", lines[i])), len(lines))
    return "".join(lines[start:end])


def _step_names(job_block: str) -> list:
    return re.findall(r"^      - name: (.+)$", job_block, re.M)


def _step_block(job_block: str, name: str) -> str:
    start = job_block.index(f"      - name: {name}\n")
    following = job_block.find("      - name: ", start + 1)
    return job_block[start:following if following != -1 else len(job_block)]


def _line_with(text: str, prefix: str) -> str:
    return next(line.strip() for line in text.splitlines() if line.strip().startswith(prefix))


WORKFLOW = ".github/workflows/deploy.yaml"


def test_workflow_deploy_step_position():
    names = _step_names(_job_block(_read(WORKFLOW), "deploy"))
    i = names.index("Deploy AWS assist UI")
    assert names[i - 1] == "Deploy pod inspector" and names[i + 1] == "Seed database fixture (idempotent)"


def test_workflow_deploy_step_env():
    block = _job_block(_read(WORKFLOW), "deploy")
    step = _step_block(block, "Deploy AWS assist UI")
    for part in ("AWS_ASSIST_UI_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}", "REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}",
                 "run: bash ./scripts/aws-assist-ui-up.sh"):
        assert part in step, part
    assert _line_with(step, "DEPLOY_PROFILE:") == _line_with(_step_block(block, "Deploy pod inspector"), "DEPLOY_PROFILE:")
    assert "if:" not in step


def test_workflow_destroy_delete_position():
    block = _job_block(_read(WORKFLOW), "destroy")
    names = _step_names(block)
    name = "Delete AWS assist UI (releases its load balancer)"
    assert names[names.index(name) - 1] == "Delete pod inspector (releases its load balancer)"
    assert names.index(name) < names.index("Delete node groups (EKS refuses to delete a cluster that has them)")
    assert 'run: bash ./scripts/aws-assist-ui-down.sh || echo "No AWS assist UI to delete."' in _step_block(block, name)


def test_workflow_destroy_sweep_position_and_settings():
    block = _job_block(_read(WORKFLOW), "destroy")
    names = _step_names(block)
    name = "Sweep orphaned AWS assist UI load balancer"
    assert names[names.index(name) - 1] == "Sweep orphaned pod inspector load balancer"
    step = _step_block(block, name)
    assert "if: always()" in step and "SERVICE_NAME: aws-assist/aws-assist-ui-public" in step
    assert _line_with(step, "run:") == _line_with(_step_block(block, "Sweep orphaned pod inspector load balancer"), "run:")


def test_readme_has_aws_assist_ui_heading():
    text = _read("README.md")
    section = text[text.index("## AWS assist UI"):text.index("## Prerequisites")]
    for part in ("aws-assist-ui/README.md", "aws-assist", "LITELLM_MASTER_KEY", "scripts/aws-assist-ui-up.sh",
                 "scripts/aws-assist-ui-down.sh", "kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80",
                 "aws-assist-mcp", "read-only"):
        assert part in section, part


def test_settings_doc_rows_and_allowed_users():
    doc = _read("docs/settings.md")
    rows = {re.match(r"^\| `(\w+)`", line).group(1): line for line in doc.splitlines() if re.match(r"^\| `\w+`", line)}
    for name in ("ASSIST_UI_TOKEN", "REGIONS", "LITELLM_MASTER_KEY", "DEPLOY_PROFILE", "PORT"):
        assert "aws-assist-ui" in rows[name], name
    assert '"aws-assist-ui"' in re.search(r"ALLOWED_USERS = \{.*?\}", _read("tests/test_settings_doc.py"), re.S).group(0)



def test_aws_assist_ui_up_public_poll_reads_sixty_times_without_a_last_sleep(tmp_path):
    bin_dir, record, _ = _fake_kubectl(tmp_path, "")
    (bin_dir / "sleep").write_text('#!/usr/bin/env bash\necho x >> "$RECORD/sleeps"\n')
    proc = _run_script("scripts/aws-assist-ui-up.sh", {"DEPLOY_PROFILE": "dev", "AWS_ASSIST_UI_TOKEN": "tok"}, bin_dir, record)
    reads = [c for c in _calls(record) if c["args"][:3] == ["get", "service", "aws-assist-ui-public"]]
    assert proc.returncode == 1 and len(reads) == 60
    assert len((record / "sleeps").read_text().split()) == 59
