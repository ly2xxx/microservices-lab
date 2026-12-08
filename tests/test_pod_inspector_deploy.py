"""The pod inspector's deployment (pod-inspector epic, piece 2): docs, manifests, scripts and workflow steps.

Offline: manifests, docs and workflows are read as text; scripts run with fake kubectl and aws on PATH.
"""
import base64
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _row(text: str, name: str) -> str:
    for line in text.splitlines():
        if re.match(r"^\|\s*`?" + re.escape(name) + r"`?\s*\|", line):
            return line
    raise AssertionError(f"no row for {name}")


# ---------------------------------------------------------------- docs

def test_readme_has_pod_inspector_section():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "## Pod inspector" in text
    for part in ("kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80", "LITELLM_MASTER_KEY",
                 "http://127.0.0.1:8080/", "python3 pod-inspector/app.py", "pod-inspector/README.md", "internet-facing"):
        assert part in text, part


def test_settings_doc_documents_pod_inspector():
    doc = (ROOT / "docs" / "settings.md").read_text(encoding="utf-8")
    for name in ("LITELLM_MASTER_KEY", "DEPLOY_PROFILE", "PORT"):
        assert "pod-inspector" in _row(doc, name), name
    for name in ("INSPECTOR_TOKEN", "K8S_API_URL", "K8S_TOKEN_FILE", "K8S_CA_FILE"):
        assert "pod-inspector" in _row(doc, name), name


def test_settings_doc_allows_pod_inspector_user():
    assert '"pod-inspector"' in (ROOT / "tests" / "test_settings_doc.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- manifests

IMAGE = "python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e"


def _text(name: str) -> str:
    return (ROOT / "pod-inspector" / "deploy" / name).read_text(encoding="utf-8")


def _manifest(name: str) -> list:
    yaml = pytest.importorskip("yaml")  # not installed in every environment; the text test below always runs
    return [d for d in yaml.safe_load_all(_text(name)) if d]


def test_manifests_as_text_read_only_rbac_pinned_image_and_internet_facing_nlb():
    text = _text("pod-inspector.yaml")
    verbs = re.findall(r"^\s*verbs:\s*(.+)$", text, re.MULTILINE)
    assert verbs == ['["get", "list"]', '["get"]']
    assert re.findall(r"^\s*resources:\s*(\[.+)$", text, re.MULTILINE) == ['["namespaces", "pods"]', '["pods/log"]']
    for line in (f"image: {IMAGE}", 'command: ["python", "-B", "/app/app.py"]', 'pod-inspector/app-checksum: "__APP_CHECKSUM__"',
                 "serviceAccountName: pod-inspector", "runAsNonRoot: true", "runAsUser: 65534",
                 "readOnlyRootFilesystem: true", "allowPrivilegeEscalation: false", 'drop: ["ALL"]', "type: ClusterIP",
                 "name: pod-inspector-app", "mountPath: /app", "readOnly: true", "- containerPort: 8080"):
        assert line in text, line
    # The token comes from the Secret; the probes hit /healthz; requests and the memory limit are set.
    assert re.search(r"- name: INSPECTOR_TOKEN\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: pod-inspector\n\s+key: token\n", text)
    assert re.search(r"- name: AUDIT_REGIONS\n\s+value: \"__AUDIT_REGIONS__\"\n", text)
    for probe in ("readinessProbe", "livenessProbe"):
        assert re.search(probe + r":\n\s+httpGet:\n\s+path: /healthz\n\s+port: 8080\n", text), probe
    assert re.search(r"requests:\n\s+cpu: 25m\n\s+memory: 48Mi\n\s+limits:\n\s+memory: 128Mi\n", text)
    public = _text("public.yaml")
    for line in ("name: pod-inspector-public", "namespace: pod-inspector", "type: LoadBalancer", "app: pod-inspector",
                 "port: 80", "targetPort: 8080", "service.beta.kubernetes.io/aws-load-balancer-type: nlb",
                 "service.beta.kubernetes.io/aws-load-balancer-scheme: internet-facing"):
        assert line in public, line
    for text_ in (text, public):  # both Services send port 80 to the app's 8080
        assert re.search(r"port: 80\n\s+targetPort: 8080\n", text_)


def _find(docs, kind, name=None) -> dict:
    for doc in docs:
        if doc["kind"] == kind and (name is None or doc["metadata"]["name"] == name):
            return doc
    raise AssertionError(f"no {kind} {name}")


def test_pod_inspector_manifest_has_expected_resources():
    pairs = {(d["kind"], d["metadata"]["name"]) for d in _manifest("pod-inspector.yaml")}
    assert pairs == {("Namespace", "pod-inspector"), ("ServiceAccount", "pod-inspector"), ("ClusterRole", "pod-inspector"),
                     ("ClusterRoleBinding", "pod-inspector"), ("Deployment", "pod-inspector"), ("Service", "pod-inspector")}
    namespaced = [d for d in _manifest("pod-inspector.yaml") if d["kind"] not in ("Namespace", "ClusterRole", "ClusterRoleBinding")]
    assert all(d["metadata"]["namespace"] == "pod-inspector" for d in namespaced)


def test_pod_inspector_clusterrole_grants_only_get_and_list():
    rules = _find(_manifest("pod-inspector.yaml"), "ClusterRole", "pod-inspector")["rules"]
    flat = {(tuple(r["apiGroups"]), tuple(r["resources"]), tuple(sorted(r["verbs"]))) for r in rules}
    assert flat == {(("",), ("namespaces", "pods"), ("get", "list")), (("",), ("pods/log",), ("get",))}
    binding = _find(_manifest("pod-inspector.yaml"), "ClusterRoleBinding", "pod-inspector")
    assert binding["roleRef"] == {"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": "pod-inspector"}
    assert binding["subjects"] == [{"kind": "ServiceAccount", "name": "pod-inspector", "namespace": "pod-inspector"}]


def _deployment() -> dict:
    return _find(_manifest("pod-inspector.yaml"), "Deployment", "pod-inspector")


def test_pod_inspector_deployment_spec():
    deployment = _deployment()
    spec, template = deployment["spec"], deployment["spec"]["template"]
    assert spec["replicas"] == 1 and spec["selector"]["matchLabels"] == {"app": "pod-inspector"}
    assert template["metadata"]["labels"] == {"app": "pod-inspector"}
    assert template["metadata"]["annotations"]["pod-inspector/app-checksum"] == "__APP_CHECKSUM__"
    assert template["spec"]["serviceAccountName"] == "pod-inspector"
    [container] = template["spec"]["containers"]
    assert container["image"] == IMAGE and container["command"] == ["python", "-B", "/app/app.py"]
    assert [p["containerPort"] for p in container["ports"]] == [8080]
    assert container["env"] == [{"name": "INSPECTOR_TOKEN",
                                 "valueFrom": {"secretKeyRef": {"name": "pod-inspector", "key": "token"}}},
                                {"name": "AUDIT_REGIONS", "value": "__AUDIT_REGIONS__"}]
    assert container["volumeMounts"] == [{"name": "app", "mountPath": "/app", "readOnly": True}]
    for probe in ("readinessProbe", "livenessProbe"):
        assert container[probe]["httpGet"] == {"path": "/healthz", "port": 8080}
    assert template["spec"]["volumes"] == [{"name": "app", "configMap": {"name": "pod-inspector-app"}}]


def test_pod_inspector_deployment_security_and_resources():
    pod = _deployment()["spec"]["template"]
    assert pod["spec"]["securityContext"]["runAsNonRoot"] is True and pod["spec"]["securityContext"]["runAsUser"] == 65534
    [container] = pod["spec"]["containers"]
    security = container["securityContext"]
    assert security["readOnlyRootFilesystem"] is True and security["allowPrivilegeEscalation"] is False
    assert security["capabilities"]["drop"] == ["ALL"]
    assert container["resources"] == {"requests": {"cpu": "25m", "memory": "48Mi"}, "limits": {"memory": "128Mi"}}
    assert pod["metadata"]["annotations"]["pod-inspector/app-checksum"] == "__APP_CHECKSUM__"


def test_pod_inspector_clusterip_service():
    service = _find(_manifest("pod-inspector.yaml"), "Service", "pod-inspector")["spec"]
    assert service["type"] == "ClusterIP" and service["selector"] == {"app": "pod-inspector"}
    assert [(p["port"], p["targetPort"]) for p in service["ports"]] == [(80, 8080)]


def test_pod_inspector_public_service_manifest():
    [service] = _manifest("public.yaml")
    assert (service["kind"], service["metadata"]["name"], service["metadata"]["namespace"]) == (
        "Service", "pod-inspector-public", "pod-inspector")
    spec = service["spec"]
    assert spec["type"] == "LoadBalancer" and spec["selector"] == {"app": "pod-inspector"}
    assert (spec["ports"][0]["port"], spec["ports"][0]["targetPort"]) == (80, 8080)
    annotations = service["metadata"]["annotations"]
    assert annotations["service.beta.kubernetes.io/aws-load-balancer-type"] == "nlb"
    assert annotations["service.beta.kubernetes.io/aws-load-balancer-scheme"] == "internet-facing"


# ---------------------------------------------------------------- the up and down scripts

FAKE_KUBECTL = r"""#!/usr/bin/env bash
n=$(find "$RECORD" -maxdepth 1 -name '*.args' -type f | wc -l)
printf '%s\n' "$@" > "$RECORD/$n.args"
for arg in "$@"; do
  if [ "$arg" = "-" ]; then cat > "$RECORD/$n.stdin"; fi
done
case "$*" in
  "get service pod-inspector-public"*) printf '%s' "$FAKE_HOSTNAME" ;;
esac
exit 0
"""
TOKEN = "SENTINEL-TOKEN-123"
PORT_FORWARD = "Pod inspector: kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80"


def _write_executable(path: pathlib.Path, text: str) -> None:
    path.write_text(text)
    path.chmod(0o755)


def _fake_env(tmp_path, overrides, hostname="inspector.example"):
    bin_dir, record = tmp_path / "bin", tmp_path / "record"
    bin_dir.mkdir(exist_ok=True)
    record.mkdir(exist_ok=True)
    _write_executable(bin_dir / "kubectl", FAKE_KUBECTL)
    _write_executable(bin_dir / "sleep", "#!/usr/bin/env bash\nexit 0\n")
    env = {k: v for k, v in os.environ.items() if k not in ("DEPLOY_PROFILE", "POD_INSPECTOR_TOKEN", "GITHUB_STEP_SUMMARY",
                                                                 "AUDIT_REGIONS")}
    env.update(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", RECORD=str(record), FAKE_HOSTNAME=hostname)
    env.update(overrides)
    return env, record


def _run_up(tmp_path, overrides, hostname="inspector.example"):
    env, record = _fake_env(tmp_path, overrides, hostname)
    proc = subprocess.run(["bash", "pod-inspector/deploy/up.sh"], cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=60)
    return proc, record


def _calls(record) -> list:
    calls = []
    for path in sorted(record.glob("*.args"), key=lambda p: int(p.stem)):
        stdin = record / f"{path.stem}.stdin"
        calls.append({"args": path.read_text().splitlines(), "stdin": stdin.read_text() if stdin.exists() else ""})
    return calls


def test_up_invalid_profile_exits_2_without_kubectl(tmp_path):
    proc, record = _run_up(tmp_path, {"DEPLOY_PROFILE": "staging", "POD_INSPECTOR_TOKEN": "x"})
    assert proc.returncode == 2 and "DEPLOY_PROFILE" in proc.stderr
    assert _calls(record) == []


def test_up_empty_profile_with_token_applies_public_service(tmp_path):
    proc, record = _run_up(tmp_path, {"POD_INSPECTOR_TOKEN": "tok"})
    assert proc.returncode == 0, proc.stderr
    assert any(c["args"][:2] == ["apply", "-f"] and c["args"][2] == "pod-inspector/deploy/public.yaml" for c in _calls(record))


def _order(calls) -> list:
    steps = []
    for call in calls:
        args, stdin = call["args"], call["stdin"]
        if args[:2] == ["rollout", "status"]:
            steps.append("rollout")
        elif "pod-inspector-public" in " ".join(args) or "pod-inspector/deploy/public.yaml" in args:
            if "public" not in steps:
                steps.append("public")
        elif "kind: Deployment" in stdin:
            steps.append("manifest")
        elif "kind: ConfigMap" in stdin:
            steps.append("configmap-secret")
        elif "kind: Namespace" in stdin:
            steps.append("namespace")
    return steps


def test_up_dev_with_token_applies_in_order(tmp_path):
    proc, record = _run_up(tmp_path, {"DEPLOY_PROFILE": "dev", "POD_INSPECTOR_TOKEN": "tok"})
    assert proc.returncode == 0, proc.stderr
    assert _order(_calls(record)) == ["namespace", "configmap-secret", "manifest", "rollout", "public"]
    assert ["rollout", "status", "deployment/pod-inspector", "-n", "pod-inspector", "--timeout=180s"] in [
        c["args"] for c in _calls(record)]


def test_up_dev_with_token_prints_url_and_warning(tmp_path):
    proc, _ = _run_up(tmp_path, {"DEPLOY_PROFILE": "dev", "POD_INSPECTOR_TOKEN": "tok"})
    lines = proc.stdout.splitlines()
    assert "Pod inspector: http://inspector.example/ (log in with any user name and LITELLM_MASTER_KEY)" in lines
    assert any(line.startswith("::warning title=Pod inspector is public::") for line in lines)


def test_up_dev_with_token_appends_url_to_step_summary(tmp_path):
    summary = tmp_path / "summary.md"
    summary.write_text("")
    _run_up(tmp_path, {"DEPLOY_PROFILE": "dev", "POD_INSPECTOR_TOKEN": "tok", "GITHUB_STEP_SUMMARY": str(summary)})
    assert "Pod inspector: http://inspector.example/ (log in with any user name and LITELLM_MASTER_KEY)" in summary.read_text()


def test_up_times_out_without_hostname(tmp_path):
    proc, _ = _run_up(tmp_path, {"POD_INSPECTOR_TOKEN": "tok"}, hostname="")
    assert proc.returncode == 1 and "Timed out" in proc.stderr


def _deleted_public_service(calls) -> bool:
    return any(c["args"][:2] == ["delete", "service"] and "pod-inspector-public" in c["args"]
               and "--ignore-not-found" in c["args"] for c in calls)


def test_up_production_with_token_prints_port_forward_with_reason(tmp_path):
    proc, record = _run_up(tmp_path, {"DEPLOY_PROFILE": "production", "POD_INSPECTOR_TOKEN": "tok"})
    assert proc.returncode == 0, proc.stderr
    assert _deleted_public_service(_calls(record))
    assert PORT_FORWARD in proc.stdout and "production" in proc.stdout


def test_up_dev_without_token_prints_port_forward_with_reason(tmp_path):
    proc, record = _run_up(tmp_path, {"DEPLOY_PROFILE": "dev"})
    assert proc.returncode == 0, proc.stderr
    assert _deleted_public_service(_calls(record))
    assert PORT_FORWARD in proc.stdout and "no token is set" in proc.stdout


@pytest.mark.parametrize("overrides", [{"DEPLOY_PROFILE": "production", "POD_INSPECTOR_TOKEN": "tok"},
                                       {"DEPLOY_PROFILE": "dev"}])
def test_up_production_and_no_token_do_not_apply_public_service_or_read_hostname(tmp_path, overrides):
    proc, record = _run_up(tmp_path, overrides)
    assert proc.returncode == 0, proc.stderr
    for call in _calls(record):
        assert not (call["args"][:2] == ["apply", "-f"] and call["args"][2] == "pod-inspector/deploy/public.yaml")
        assert call["args"][:3] != ["get", "service", "pod-inspector-public"]
    assert "::warning" not in proc.stdout


@pytest.mark.parametrize("overrides", [{"DEPLOY_PROFILE": "dev"}, {"DEPLOY_PROFILE": "production"}, {}])
def test_up_never_leaks_token_in_args_stdout_stderr_or_summary(tmp_path, overrides):
    summary = tmp_path / "summary.md"
    summary.write_text("")
    proc, record = _run_up(tmp_path, {**overrides, "POD_INSPECTOR_TOKEN": TOKEN, "GITHUB_STEP_SUMMARY": str(summary)})
    assert proc.returncode == 0, proc.stderr
    assert TOKEN not in proc.stdout and TOKEN not in proc.stderr and TOKEN not in summary.read_text()
    for call in _calls(record):
        assert TOKEN not in " ".join(call["args"])
    # It reaches the cluster only as the Secret's base64 value, through stdin.
    encoded = base64.b64encode(TOKEN.encode()).decode()
    assert any(f'token: "{encoded}"' in c["stdin"] for c in _calls(record))


def test_up_renders_app_checksum_into_manifest(tmp_path):
    _, record = _run_up(tmp_path, {"DEPLOY_PROFILE": "dev", "POD_INSPECTOR_TOKEN": "tok"})
    [manifest] = [c["stdin"] for c in _calls(record) if "kind: Deployment" in c["stdin"]]
    assert "__APP_CHECKSUM__" not in manifest
    assert re.search(r"pod-inspector/app-checksum:\s*\"?([0-9a-f]{64})\b", manifest)
    paths = sorted((ROOT / "pod-inspector").glob("*.py")) + [ROOT / "pod-inspector" / "index.html"]
    expected = hashlib.sha256(b"".join(path.read_bytes() for path in paths)).hexdigest()
    assert f'pod-inspector/app-checksum: "{expected}"' in manifest


def test_up_configmap_holds_the_code_exactly(tmp_path):
    yaml = pytest.importorskip("yaml")
    _, record = _run_up(tmp_path, {"DEPLOY_PROFILE": "dev", "POD_INSPECTOR_TOKEN": "tok"})
    [stdin] = [c["stdin"] for c in _calls(record) if "kind: ConfigMap" in c["stdin"]]
    configmap, secret = list(yaml.safe_load_all(stdin))
    names = {p.name for p in (ROOT / "pod-inspector").glob("*.py")} | {"index.html"}
    assert {"app.py", "aws.py", "audit.py", "index.html"} <= names
    assert set(configmap["data"]) == names
    for name in names:
        assert configmap["data"][name] == (ROOT / "pod-inspector" / name).read_text(encoding="utf-8"), name
    assert (secret["kind"], secret["metadata"]["name"], base64.b64decode(secret["data"]["token"])) == (
        "Secret", "pod-inspector", b"tok")


def test_up_configmap_survives_a_last_line_without_newline(tmp_path):
    # A copy of the files the script reads, with app.py missing its final newline.
    root = tmp_path / "repo"
    for rel in ("pod-inspector/deploy/up.sh", "pod-inspector/deploy/pod-inspector.yaml", "pod-inspector/deploy/public.yaml",
                "pod-inspector/index.html"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text((ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
    (root / "pod-inspector" / "app.py").write_text("print('no newline at the end')", encoding="utf-8")
    env, record = _fake_env(tmp_path, {"DEPLOY_PROFILE": "production", "POD_INSPECTOR_TOKEN": "tok"})
    proc = subprocess.run(["bash", "pod-inspector/deploy/up.sh"], cwd=root, env=env, capture_output=True, text=True,
                          timeout=60)
    assert proc.returncode == 0, proc.stderr
    [stdin] = [c["stdin"] for c in _calls(record) if "kind: ConfigMap" in c["stdin"]]
    assert "  app.py: |-\n    print('no newline at the end')\n  index.html: |\n" in stdin
    yaml = pytest.importorskip("yaml")
    configmap = next(yaml.safe_load_all(stdin))
    assert configmap["data"]["app.py"] == "print('no newline at the end')"
    assert configmap["data"]["index.html"] == (ROOT / "pod-inspector" / "index.html").read_text(encoding="utf-8")


def test_down_deletes_namespace_and_cluster_scoped_rbac_in_order(tmp_path):
    env, record = _fake_env(tmp_path, {})
    proc = subprocess.run(["bash", "pod-inspector/deploy/down.sh"], cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert [c["args"] for c in _calls(record)] == [
        ["delete", "namespace", "pod-inspector", "--ignore-not-found", "--wait=true", "--timeout=300s"],
        ["delete", "clusterrole", "pod-inspector", "--ignore-not-found"],
        ["delete", "clusterrolebinding", "pod-inspector", "--ignore-not-found"],
    ]


# ---------------------------------------------------------------- the NLB sweep with SERVICE_NAME

FAKE_AWS = r"""#!PYTHON
import json, sys
state = json.load(open(sys.argv[0] + ".json"))
args = sys.argv[1:]
if args[:2] == ["elbv2", "describe-load-balancers"]:
    print(json.dumps({"LoadBalancers": [{"LoadBalancerArn": a, "Type": "network"} for a in state["arns"]]}))
elif args[:2] == ["elbv2", "describe-tags"]:
    arn = args[args.index("--resource-arns") + 1]
    print(json.dumps({"TagDescriptions": [{"ResourceArn": arn, "Tags": state["tags"].get(arn, [])}]}))
elif args[:2] == ["elbv2", "delete-load-balancer"]:
    with open(sys.argv[0] + ".deletes", "a") as out:
        out.write(args[args.index("--load-balancer-arn") + 1] + "\n")
"""


def _setup_fake_aws(tmp_path, tags_by_arn):
    bin_dir = tmp_path / "aws-bin"
    bin_dir.mkdir()
    shim = bin_dir / "aws"
    _write_executable(shim, FAKE_AWS.replace("PYTHON", sys.executable, 1))
    state = {"arns": list(tags_by_arn),
             "tags": {arn: [{"Key": "kubernetes.io/service-name", "Value": v}] for arn, v in tags_by_arn.items()}}
    pathlib.Path(f"{shim}.json").write_text(json.dumps(state))
    deletes = pathlib.Path(f"{shim}.deletes")
    deletes.write_text("")
    env = {k: v for k, v in os.environ.items() if k not in ("AWS_REGION", "SERVICE_NAME")}
    env["PATH"] = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
    return env, deletes


def _sweep(env):
    return subprocess.run(["bash", "scripts/sweep-litellm-ui-lb.sh"], cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=60)


SWEEP_TAGS = {"arn:pi": "pod-inspector/pod-inspector-public", "arn:ui": "llm/litellm-ui"}


def test_sweep_deletes_only_service_name_nlb(tmp_path):
    env, deletes = _setup_fake_aws(tmp_path, SWEEP_TAGS)
    proc = _sweep({**env, "AWS_REGION": "eu-west-1", "SERVICE_NAME": "pod-inspector/pod-inspector-public"})
    assert proc.returncode == 0, proc.stderr
    assert deletes.read_text().split() == ["arn:pi"]


def test_sweep_defaults_to_litellm_ui(tmp_path):
    env, deletes = _setup_fake_aws(tmp_path, SWEEP_TAGS)
    proc = _sweep({**env, "AWS_REGION": "eu-west-1"})
    assert proc.returncode == 0, proc.stderr
    assert deletes.read_text().split() == ["arn:ui"]


def test_sweep_requires_aws_region(tmp_path):
    env, deletes = _setup_fake_aws(tmp_path, SWEEP_TAGS)
    assert _sweep(env).returncode == 2
    assert deletes.read_text() == ""


@pytest.mark.parametrize("script", ["pod-inspector/deploy/up.sh", "pod-inspector/deploy/down.sh"])
def test_scripts_pass_bash_syntax_check(script):
    assert subprocess.run(["bash", "-n", script], cwd=ROOT, capture_output=True, text=True).returncode == 0


# ---------------------------------------------------------------- the deploy workflow

WORKFLOW = ROOT / ".github" / "workflows" / "deploy.yaml"


def _job_block(text: str, job: str) -> str:
    lines = text.splitlines(keepends=True)
    start = lines.index(f"  {job}:\n")
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"^  [A-Za-z0-9_-]+:\s*$", lines[i])), len(lines))
    return "".join(lines[start:end])


def _step_names(block: str) -> list:
    return re.findall(r"^      - name: (.+)$", block, re.MULTILINE)


def _step_block(block: str, name: str) -> str:
    start = block.index(f"      - name: {name}\n")
    following = block.find("      - name: ", start + 1)
    return block[start:following if following != -1 else len(block)]


def test_deploy_step_follows_the_controller_and_litellm():
    # After the AWS Load Balancer Controller (it makes the NLB); tests in test_aws_load_balancer_controller.py and
    # test_litellm_gateway.py keep "Deploy LiteLLM gateway" directly after the controller, so this comes next.
    block = _job_block(WORKFLOW.read_text(encoding="utf-8"), "deploy")
    names = _step_names(block)
    assert names.index("Deploy pod inspector") == names.index("Deploy LiteLLM gateway") + 1
    assert names.index("Install AWS Load Balancer Controller") < names.index("Deploy pod inspector")
    step = _step_block(block, "Deploy pod inspector")
    for part in ("POD_INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}", "DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}",
                 "run: bash pod-inspector/deploy/up.sh"):
        assert part in step, part
    assert "if:" not in step


def test_destroy_delete_step_is_immediately_after_litellm_delete():
    block = _job_block(WORKFLOW.read_text(encoding="utf-8"), "destroy")
    names = _step_names(block)
    name = "Delete pod inspector (releases its load balancer)"
    assert names.index(name) == names.index("Delete LiteLLM (releases its volume and load balancer)") + 1
    assert 'run: bash pod-inspector/deploy/down.sh || echo "No pod inspector to delete."' in _step_block(block, name)
    assert names.index(name) < names.index("Delete node groups (EKS refuses to delete a cluster that has them)")


def test_sweep_step_is_immediately_after_litellm_sweep_and_always_runs():
    block = _job_block(WORKFLOW.read_text(encoding="utf-8"), "destroy")
    names = _step_names(block)
    name = "Sweep orphaned pod inspector load balancer"
    assert names.index(name) == names.index("Sweep orphaned LiteLLM UI load balancer") + 1
    step = _step_block(block, name)
    for part in ("if: always()", "SERVICE_NAME: pod-inspector/pod-inspector-public", "run: bash scripts/sweep-litellm-ui-lb.sh"):
        assert part in step, part


# ---------------------------------------------------------------- the AWS cost audit's role (Terraform)

AUDIT_ACTIONS = ["sts:GetCallerIdentity", "ce:GetCostAndUsage", "ec2:DescribeInstances", "ec2:DescribeVolumes",
                 "ec2:DescribeAddresses", "ec2:DescribeNatGateways", "elasticloadbalancing:DescribeLoadBalancers",
                 "eks:ListClusters"]


def _block(text: str, header: str) -> str:
    start = text.index(header)
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise AssertionError(f"unterminated block: {header}")


def _terraform() -> str:
    return (ROOT / "terraform" / "iam.tf").read_text(encoding="utf-8")


def test_terraform_pod_inspector_iam_role_and_policy():
    role = _block(_terraform(), 'resource "aws_iam_role" "pod_inspector"')
    for part in ('name = "${var.app_name}-pod-inspector-role"', '"pods.eks.amazonaws.com"', '"sts:AssumeRole"',
                 '"sts:TagSession"'):
        assert part in role, part
    policy = _block(_terraform(), 'resource "aws_iam_role_policy" "pod_inspector"')
    assert "role = aws_iam_role.pod_inspector.id" in policy and 'Resource = "*"' in policy
    actions = re.search(r"Action\s*=\s*\[(.*?)\]", policy, re.S).group(1)
    assert re.findall(r'"([^"]+)"', actions) == AUDIT_ACTIONS
    assert policy.count("Action") == 1  # one statement, nothing that writes


def test_terraform_pod_inspector_pod_identity_association():
    association = _block(_terraform(), 'resource "aws_eks_pod_identity_association" "pod_inspector"')
    for part in ("cluster_name    = aws_eks_cluster.cluster.name", 'namespace       = "pod-inspector"',
                 'service_account = "pod-inspector"', "role_arn        = aws_iam_role.pod_inspector.arn",
                 "depends_on = [aws_eks_addon.pod_identity]"):
        assert part in association, part


def test_audit_actions_match_what_the_audit_calls():
    # Every Action/Target the audit sends has its IAM action in the role, so a new check can't ship without it.
    # It reads the calls the way audit.py makes them: EC2 through _ec2_pages, ELB through _elb_pages, STS, Cost
    # Explorer and EKS by name, so a call made any other way fails the "every call is known" count below.
    code = (ROOT / "pod-inspector" / "audit.py").read_text(encoding="utf-8")
    calls = {f"ec2:{a}" for a in re.findall(r'_ec2_pages\(client, region, "(\w+)"', code)}
    if "_elb_pages(" in code:
        calls.add("elasticloadbalancing:DescribeLoadBalancers")
    if '"Action": "GetCallerIdentity"' in code:
        calls.add("sts:GetCallerIdentity")
    if "AWSInsightsIndexService.GetCostAndUsage" in code:
        calls.add("ce:GetCostAndUsage")
    if 'client.rest("eks", region, path)' in code and '"/clusters"' in code:
        calls.add("eks:ListClusters")
    assert calls == set(AUDIT_ACTIONS), calls ^ set(AUDIT_ACTIONS)
    # Every AWS call in audit.py goes through one of those helpers or names.
    assert code.count("client.query(") == 3 and code.count("client.json(") == 1 and code.count("client.rest(") == 1


# ---------------------------------------------------------------- the audit's regions and no AWS keys

def _applied_manifest(record) -> str:
    [manifest] = [c["stdin"] for c in _calls(record) if "kind: Deployment" in c["stdin"]]
    return manifest


def test_up_audit_regions_defaults_to_eu_west_1(tmp_path):
    proc, record = _run_up(tmp_path, {})
    assert proc.returncode == 0, proc.stderr
    manifest = _applied_manifest(record)
    assert 'value: "eu-west-1"' in manifest and "__AUDIT_REGIONS__" not in manifest


def test_up_audit_regions_custom_value_is_rendered(tmp_path):
    proc, record = _run_up(tmp_path, {"AUDIT_REGIONS": "eu-west-1,ap-east-1"})
    assert proc.returncode == 0, proc.stderr
    manifest = _applied_manifest(record)
    assert 'value: "eu-west-1,ap-east-1"' in manifest and "__AUDIT_REGIONS__" not in manifest


@pytest.mark.parametrize("value", ["", "EU-west-1", "eu_west_1", "eu-west-1 ", " eu-west-1", ",eu-west-1", "eu-west-1,",
                                   "eu-west-1,,ap-east-1", "eu-west-1/x", 'eu-west-1"'])
def test_up_invalid_audit_regions_exits_2_without_kubectl(tmp_path, value):
    proc, record = _run_up(tmp_path, {"AUDIT_REGIONS": value})
    assert proc.returncode == 2 and "Invalid AUDIT_REGIONS" in proc.stderr
    assert _calls(record) == []


def test_deploy_pod_inspector_step_sets_audit_regions():
    step = _step_block(_job_block(WORKFLOW.read_text(encoding="utf-8"), "deploy"), "Deploy pod inspector")
    assert "AUDIT_REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}" in step
    assert "POD_INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}" in step and "DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}" in step


def test_pod_inspector_manifest_has_no_aws_key_env():
    keys = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN")
    manifest = (ROOT / "pod-inspector" / "deploy" / "pod-inspector.yaml").read_text(encoding="utf-8")
    step = _step_block(_job_block(WORKFLOW.read_text(encoding="utf-8"), "deploy"), "Deploy pod inspector")
    script = (ROOT / "pod-inspector" / "deploy" / "up.sh").read_text(encoding="utf-8")
    for key in keys:
        assert key not in manifest and key not in step and key not in script, key


# ---------------------------------------------------------------- the audit's docs

def test_readme_pod_inspector_documents_the_audit():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text[text.index("## Pod inspector"):text.index("## Prerequisites")]
    for part in ("Run audit", "$0.01", "EKS Pod Identity", "aws-cost-audit.ps1", "aws_iam_role.pod_inspector"):
        assert part in section, part


def test_settings_doc_documents_audit_regions_and_endpoint():
    doc = (ROOT / "docs" / "settings.md").read_text(encoding="utf-8")
    for name in ("AUDIT_REGIONS", "AWS_ENDPOINT_URL"):
        assert "pod-inspector" in _row(doc, name), name


def test_pod_inspector_readme_documents_audit_routes_and_iam_actions():
    text = (ROOT / "pod-inspector" / "README.md").read_text(encoding="utf-8")
    for part in ("/api/audit", "?refresh=1", "AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… python3 pod-inspector/app.py",
                 "AUDIT_REGIONS", "CHECKS", *AUDIT_ACTIONS):
        assert part in text, part


def test_readmes_document_before_credits_summary_and_three_requests():
    root_readme = (ROOT / "README.md").read_text(encoding="utf-8")
    start = root_readme.index("## Pod inspector")
    end = root_readme.find("\n## ", start + 1)
    section = root_readme[start:end if end != -1 else None]
    inspector_readme = (ROOT / "pod-inspector" / "README.md").read_text(encoding="utf-8")
    for text in (section, inspector_readme):
        for part in ("Usage … · credits … · refunds … · you pay …", "3 Cost Explorer requests", "$0.03"):
            assert part in text, part
        assert "before credits" in text.lower() and "refunds only when non-zero" in text.lower()


def test_readmes_document_inclusive_dates_and_today_so_far():
    for path in (ROOT / "README.md", ROOT / "pod-inspector" / "README.md"):
        text = path.read_text(encoding="utf-8")
        for part in ("side-by-side usage-type table for yesterday and today so far", "Dates are inclusive",
                     "Cost Explorer updates a few times a day", "`–` means no amount"):
            assert part in text, (path.name, part)
        assert "yesterday's usage by usage type" not in text
