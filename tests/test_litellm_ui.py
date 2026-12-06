"""LiteLLM console, piece 4: the admin UI behind a CIDR-restricted load balancer."""
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "litellm-up.sh"
UI_DELETE = "delete service,networkpolicy litellm-ui -n llm --ignore-not-found"
HOST_LOOKUP = "get service litellm-ui -n llm -o jsonpath={.status.loadBalancer.ingress[0].hostname}"

FAKE_KUBECTL = r"""#!/usr/bin/env bash
data=""
case " $* " in *" -f - "*) data="$(cat)" ;; esac
exec 9>"$RECORD_DIR/lock"; flock 9
n=$(( $(cat "$RECORD_DIR/count" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$RECORD_DIR/count"
printf '%s' "$*" > "$RECORD_DIR/args-$n.txt"
[ -n "$data" ] && printf '%s' "$data" > "$RECORD_DIR/stdin-$n.yaml"
flock -u 9
case "$*" in
  "get secret litellm-db"*) exit 1 ;;
  "run litellm-healthcheck"*) printf '{"status":"healthy","db":"connected"}' ;;
  "get service litellm-ui"*) printf '%s' "${UI_HOSTNAME:-}" ;;
esac
exit 0
"""
CLEARED = ("LITELLM_MASTER_KEY", "LITELLM_OLLAMA_API_KEY", "LITELLM_SCORECARD_MODEL", "LITELLM_SUMMARY_MODEL",
           "EKS_CLUSTER_NAME", "LITELLM_UI_ALLOWED_CIDRS", "UI_HOSTNAME", "GITHUB_STEP_SUMMARY")


def _write_executable(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(0o755)


def _fake_kubectl(tmp_path: Path) -> tuple[Path, Path]:
    bin_dir, record = tmp_path / "bin", tmp_path / "record"
    bin_dir.mkdir()
    record.mkdir()
    _write_executable(bin_dir / "kubectl", FAKE_KUBECTL)
    _write_executable(bin_dir / "openssl", "#!/usr/bin/env bash\nprintf '%048d' 0\n")
    return bin_dir, record


def _run_up(tmp_path: Path, env: dict[str, str], ui_hostname: str | None = None, fake_sleep: bool = False):
    bin_dir, record = _fake_kubectl(tmp_path)
    if fake_sleep:
        _write_executable(bin_dir / "sleep", "#!/usr/bin/env bash\nexit 0\n")
    full = {k: v for k, v in os.environ.items() if k not in CLEARED}
    full.update(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", RECORD_DIR=str(record),
                LITELLM_MASTER_KEY="-".join(("fake", "master")), LITELLM_OLLAMA_API_KEY="-".join(("fake", "ollama")),
                EKS_CLUSTER_NAME="unit-test-cluster", UI_HOSTNAME=ui_hostname or "")
    full.update(env)
    proc = subprocess.run(["bash", str(SCRIPT)], cwd=REPO_ROOT, env=full, text=True, capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=30)
    return proc, record


def _recorded_calls(record_dir: Path) -> list[dict[str, str]]:
    count = int((record_dir / "count").read_text()) if (record_dir / "count").exists() else 0
    return [{"args": (record_dir / f"args-{n}.txt").read_text(),
             "stdin": (record_dir / f"stdin-{n}.yaml").read_text() if (record_dir / f"stdin-{n}.yaml").exists() else ""}
            for n in range(1, count + 1)]


def _ui_apply_stdin(calls: list[dict[str, str]]) -> str:
    (stdin,) = [call["stdin"] for call in calls if "name: litellm-ui" in call["stdin"]]
    return stdin


# ---------------------------------------------------------------- the manifest and the script

def test_ui_manifest_template_keeps_the_gateway_manifest_private():
    template = (REPO_ROOT / "kubernetes" / "litellm-ui.yaml").read_text()
    assert "__LITELLM_UI_SOURCE_RANGES__" in template and "__LITELLM_UI_IP_BLOCKS__" in template
    assert "LoadBalancer" not in (REPO_ROOT / "kubernetes" / "litellm.yaml").read_text()


def test_ui_manifest_service_and_networkpolicy_render_from_cidrs(tmp_path):
    proc, record = _run_up(tmp_path, {"LITELLM_UI_ALLOWED_CIDRS": "10.0.0.0/8, 192.168.1.0/24"}, "abc.elb.amazonaws.com")
    assert proc.returncode == 0, proc.stderr
    stdin = _ui_apply_stdin(_recorded_calls(record))
    service, policy = [part for part in re.split(r"(?m)^---\s*$", stdin) if "kind:" in part]
    for part in ("kind: Service", "name: litellm-ui", "namespace: llm", "type: LoadBalancer",
                 "service.beta.kubernetes.io/aws-load-balancer-type: nlb", "externalTrafficPolicy: Local",
                 "port: 80", "targetPort: 4000", "app: litellm"):
        assert part in service, part
    assert re.search(r'loadBalancerSourceRanges:\n    - "10\.0\.0\.0/8"\n    - "192\.168\.1\.0/24"\n', service)
    for part in ("kind: NetworkPolicy", "name: litellm-ui", "app: litellm", "- Ingress", "port: 4000"):
        assert part in policy, part
    assert re.findall(r'- ipBlock:\n\s+cidr: "([^"]+)"', policy) == ["10.0.0.0/8", "192.168.1.0/24"]
    assert "__LITELLM_UI_" not in stdin


def test_rendered_ui_manifest_is_valid_yaml(tmp_path):
    yaml = pytest.importorskip("yaml")
    proc, record = _run_up(tmp_path, {"LITELLM_UI_ALLOWED_CIDRS": "10.0.0.0/8,192.168.1.0/24"}, "abc.elb.amazonaws.com")
    assert proc.returncode == 0, proc.stderr
    service, policy = [doc for doc in yaml.safe_load_all(_ui_apply_stdin(_recorded_calls(record))) if doc]
    assert service["spec"]["loadBalancerSourceRanges"] == ["10.0.0.0/8", "192.168.1.0/24"]
    assert [entry["ipBlock"]["cidr"] for entry in policy["spec"]["ingress"][0]["from"]] == ["10.0.0.0/8", "192.168.1.0/24"]


@pytest.mark.parametrize("value", [None, "", "   "])
def test_script_deletes_ui_when_cidrs_unset_or_empty(tmp_path, value):
    proc, record = _run_up(tmp_path, {} if value is None else {"LITELLM_UI_ALLOWED_CIDRS": value})
    assert proc.returncode == 0, proc.stderr
    calls = _recorded_calls(record)
    assert calls[-1]["args"] == UI_DELETE
    assert not any("name: litellm-ui" in call["stdin"] for call in calls)
    assert "LiteLLM console:" not in proc.stdout


@pytest.mark.parametrize("value", ["10.0.0.0", "10.0.0.0/33", "300.0.0.0/8", "0.0.0.0/0", "10.0.0.0/8,,192.168.0.0/24",
                                   "1.2.3.4/0", "00.0.0.0/0", "0.0.0.00/0", "10.0.0.01/32", "203.0.113.7/32,0.0.0.0/0"])
def test_script_rejects_malformed_or_open_cidrs(tmp_path, value):
    proc, record = _run_up(tmp_path, {"LITELLM_UI_ALLOWED_CIDRS": value})
    assert proc.returncode == 2 and "LITELLM_UI_ALLOWED_CIDRS" in proc.stderr
    assert _recorded_calls(record) == []


def test_script_accepts_a_single_address(tmp_path):
    proc, record = _run_up(tmp_path, {"LITELLM_UI_ALLOWED_CIDRS": "203.0.113.7/32"}, "abc.elb.amazonaws.com")
    assert proc.returncode == 0, proc.stderr
    assert '- "203.0.113.7/32"' in _ui_apply_stdin(_recorded_calls(record))


def test_script_prints_and_appends_console_line(tmp_path):
    summary = tmp_path / "summary.md"
    proc, record = _run_up(tmp_path, {"LITELLM_UI_ALLOWED_CIDRS": "203.0.113.0/24", "GITHUB_STEP_SUMMARY": str(summary)},
                           "abc.elb.amazonaws.com")
    assert proc.returncode == 0, proc.stderr
    line = "LiteLLM console: http://abc.elb.amazonaws.com/ui"
    assert line in proc.stdout.splitlines()
    assert summary.read_text().splitlines() == [line]
    calls = _recorded_calls(record)
    assert not any(call["args"] == UI_DELETE for call in calls)
    assert calls[-1]["args"] == HOST_LOOKUP


def test_script_times_out_when_hostname_never_appears(tmp_path):
    proc, record = _run_up(tmp_path, {"LITELLM_UI_ALLOWED_CIDRS": "203.0.113.0/24"}, None, fake_sleep=True)
    assert proc.returncode == 1
    assert "Timed out after 300s" in proc.stderr and "LiteLLM console:" not in proc.stdout
    assert sum(call["args"] == HOST_LOOKUP for call in _recorded_calls(record)) == 31


def test_script_passes_bash_syntax_check():
    assert subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True).returncode == 0


# ---------------------------------------------------------------- the NLB sweep and the workflows

SWEEP = REPO_ROOT / "scripts" / "sweep-litellm-ui-lb.sh"
CIDR_LINE = "LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}"
FAKE_AWS = r"""#!/usr/bin/env bash
n=$(( $(cat "$RECORD_DIR/count" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$RECORD_DIR/count"
printf '%s' "$*" > "$RECORD_DIR/args-$n.txt"
if [ -n "${FAIL_ON:-}" ] && printf '%s' "$*" | grep -qF -- "$FAIL_ON"; then exit 1; fi
case "$1 $2" in
  "elbv2 describe-load-balancers") cat "$FAKE_LBS" ;;
  "elbv2 describe-tags") cat "$FAKE_TAGS" ;;
  "elbv2 delete-load-balancer") shift 2; while [ $# -gt 0 ]; do [ "$1" = "--load-balancer-arn" ] && echo "$2" >> "$RECORD_DIR/deletes.txt"; shift; done ;;
esac
exit 0
"""


def _fake_aws(tmp_path: Path, load_balancers: list[dict], tags: list[dict], fail_on: str | None = None):
    import json
    bin_dir, record = tmp_path / "bin", tmp_path / "record"
    bin_dir.mkdir()
    record.mkdir()
    _write_executable(bin_dir / "aws", FAKE_AWS)
    (tmp_path / "lbs.json").write_text(json.dumps({"LoadBalancers": load_balancers}))
    (tmp_path / "tags.json").write_text(json.dumps({"TagDescriptions": tags}))
    env = {k: v for k, v in os.environ.items() if k not in ("AWS_REGION", "FAIL_ON")}
    env.update(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", RECORD_DIR=str(record), AWS_REGION="eu-west-1",
               FAKE_LBS=str(tmp_path / "lbs.json"), FAKE_TAGS=str(tmp_path / "tags.json"))
    if fail_on:
        env["FAIL_ON"] = fail_on
    return env, record


def _sweep(env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(SWEEP)], cwd=REPO_ROOT, env=env, text=True, capture_output=True, timeout=30)


def _ui_tags(arn: str, value: str = "llm/litellm-ui") -> dict:
    return {"ResourceArn": arn, "Tags": [{"Key": "kubernetes.io/service-name", "Value": value}]}


def test_sweep_requires_aws_region(tmp_path):
    env, record = _fake_aws(tmp_path, [], [])
    env.pop("AWS_REGION")
    proc = _sweep(env)
    assert proc.returncode == 2 and "set AWS_REGION" in proc.stderr
    assert not (record / "count").exists()


def test_sweep_deletes_each_matching_nlb(tmp_path):
    arns = ["arn:aws:elasticloadbalancing:eu-west-1:1:loadbalancer/net/a/1",
            "arn:aws:elasticloadbalancing:eu-west-1:1:loadbalancer/net/b/2"]
    env, record = _fake_aws(tmp_path, [{"LoadBalancerArn": arn, "Type": "network"} for arn in arns],
                            [_ui_tags(arn) for arn in arns])
    proc = _sweep(env)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [f"Deleted NLB {arn}" for arn in arns]
    assert (record / "deletes.txt").read_text().splitlines() == arns


def test_sweep_does_not_delete_when_no_nlb_matches(tmp_path):
    arn = "arn:aws:elasticloadbalancing:eu-west-1:1:loadbalancer/net/other/3"
    env, record = _fake_aws(tmp_path, [{"LoadBalancerArn": arn, "Type": "network"},
                                       {"LoadBalancerArn": "arn:app", "Type": "application"}],
                            [_ui_tags(arn, "default/video-streaming")])
    proc = _sweep(env)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "" and not (record / "deletes.txt").exists()


def test_sweep_fails_when_aws_call_fails(tmp_path):
    env, _ = _fake_aws(tmp_path, [], [], fail_on="describe-load-balancers")
    assert _sweep(env).returncode != 0


def _workflow_text(name: str = "deploy.yaml") -> str:
    return (REPO_ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")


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


def test_deploy_workflow_passes_ui_cidrs():
    text = _workflow_text()
    step = _step_block(_job_block(text, "deploy"), "Deploy LiteLLM gateway")
    assert CIDR_LINE in step and "scripts/litellm-up.sh" in step
    # Every step that runs litellm-up.sh passes the variable, or that run would delete the UI.
    for job in ("deploy", "destroy"):
        block = _job_block(text, job)
        for name in _step_names(block):
            if "litellm-up.sh" in _step_block(block, name):
                assert CIDR_LINE in _step_block(block, name), name


def test_gco_dev_workflow_passes_ui_cidrs():
    text = _workflow_text("gco-dev.yaml")
    step = _step_block(text, "Deploy LiteLLM gateway")
    assert CIDR_LINE in step and "scripts/litellm-up.sh" in step
    # Every step that runs litellm-up.sh passes the variable, or that run would delete the UI.
    for name in _step_names(text):
        block = _step_block(text, name)
        if "litellm-up.sh" in block:
            assert CIDR_LINE in block, name


def test_destroy_sweep_step_is_immediately_after_classic_elb_and_runs_script():
    block = _job_block(_workflow_text(), "destroy")
    names = _step_names(block)
    assert names[names.index("Sweep orphaned Kubernetes Classic ELBs") + 1] == "Sweep orphaned LiteLLM UI load balancer"
    step = _step_block(block, "Sweep orphaned LiteLLM UI load balancer")
    assert "scripts/sweep-litellm-ui-lb.sh" in step and "if: always()" in step


def test_sweep_script_passes_bash_syntax_check():
    assert subprocess.run(["bash", "-n", str(SWEEP)], capture_output=True).returncode == 0


# ---------------------------------------------------------------- the README

def test_readme_litellm_console_section_documents_operator_details():
    section = (REPO_ROOT / "README.md").read_text(encoding="utf-8").split("## LiteLLM console", 1)[1].split("\n## ", 1)[0]
    for part in ("LITELLM_UI_ALLOWED_CIDRS", "http://<host>/ui", "admin", "LITELLM_MASTER_KEY", "models", "usage",
                 "keys", "plain HTTP", "tight", "kubectl port-forward -n llm svc/litellm 4000:4000",
                 "http://localhost:4000/ui", "empty", "0.0.0.0/0"):
        assert part in section, part
