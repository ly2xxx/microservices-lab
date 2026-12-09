"""gco dev instances, piece 3: the smoke script (with a fake curl) and the gco-dev workflow, read as text."""
from pathlib import Path
import os
import re
import subprocess

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SMOKE = REPO_ROOT / "gco-dev" / "deploy" / "smoke.sh"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "gco-dev.yaml"
FAKE_CURL = """#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  */_stcore/health) printf '%s' "$FAKE_HEALTH" ;;
  */) printf '%s' "$FAKE_ROOT_STATUS" ;;
  *) printf '000' ;;
esac
"""


def run_smoke(tmp_path, monkeypatch, health, root_status, args=None, timeout="0"):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    curl = bin_dir / "curl"
    curl.write_text(FAKE_CURL)
    curl.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    for name, value in (("SMOKE_TIMEOUT_SECONDS", timeout), ("SMOKE_INTERVAL_SECONDS", "0"),
                        ("FAKE_HEALTH", health), ("FAKE_ROOT_STATUS", root_status)):
        monkeypatch.setenv(name, value)
    return subprocess.run(["bash", str(SMOKE)] + (["http://gco.example"] if args is None else args),
                          text=True, capture_output=True)


def test_smoke_script_passes_when_health_ok_and_root_200(tmp_path, monkeypatch):
    proc = run_smoke(tmp_path, monkeypatch, "ok", "200")
    assert (proc.returncode, proc.stderr) == (0, "")


def test_smoke_script_fails_when_health_not_ok(tmp_path, monkeypatch):
    proc = run_smoke(tmp_path, monkeypatch, "not-ok", "200")
    assert proc.returncode != 0
    assert "gco dev smoke test failed" in proc.stderr and "health='not-ok'" in proc.stderr


def test_smoke_script_fails_when_root_not_200(tmp_path, monkeypatch):
    proc = run_smoke(tmp_path, monkeypatch, "ok", "503")
    assert proc.returncode != 0 and "root_status='503'" in proc.stderr


def test_smoke_script_requires_base_url(tmp_path, monkeypatch):
    for args in ([], [""]):
        proc = run_smoke(tmp_path, monkeypatch, "ok", "200", args=args)
        assert proc.returncode != 0 and "usage:" in proc.stderr


def test_smoke_script_passes_bash_syntax_check():
    assert subprocess.run(["bash", "-n", str(SMOKE)], capture_output=True).returncode == 0


# ---------------------------------------------------------------- the workflow, read as text

def workflow_text():
    return WORKFLOW.read_text(encoding="utf-8")


def steps(text):
    """Map each step name to its YAML text (the name line plus its body), like tests/test_deploy_workflow.py."""
    matches = list(re.finditer(r"^      - name: (.+)$", text, re.M))
    return {m.group(1): text[m.start():(matches[i + 1].start() if i + 1 < len(matches) else len(text))]
            for i, m in enumerate(matches)}


def run_text(block):
    """The step's `run:` line and everything after it."""
    start = block.find("run:")
    return block[start:] if start != -1 else ""


def job_env(text):
    return re.search(r"^    env:\n((?:      .+\n)+)", text, re.M).group(1)


def test_workflow_dispatch_inputs_and_defaults():
    text = workflow_text()
    action = re.search(r"^      action:\n((?:        .+\n)+)", text, re.M).group(1)
    gco_ref = re.search(r"^      gco_ref:\n((?:        .+\n)+)", text, re.M).group(1)
    ttl = re.search(r"^      ttl_hours:\n((?:        .+\n)+)", text, re.M).group(1)
    assert "type: choice" in action and "options: [up, down]" in action and "default: up" in action
    assert "type: string" in gco_ref and "default: main" in gco_ref
    assert "type: string" in ttl and 'default: "8"' in ttl


def test_concurrency_is_per_actor_without_cancellation():
    text = workflow_text()
    assert "group: gco-dev-${{ github.actor }}" in text and "cancel-in-progress" not in text


def test_permissions_single_job_and_timeout():
    text = workflow_text()
    assert "permissions:\n  contents: read" in text
    jobs = text[text.index("\njobs:\n"):]
    assert re.findall(r"^  ([A-Za-z0-9_-]+):$", jobs, re.M) == ["instance"]
    assert "timeout-minutes: 30" in jobs


def test_environment_matches_deploy():
    text = workflow_text()
    assert "AWS_REGION: ${{ vars.AWS_REGION || secrets.AWS_REGION || 'eu-west-1' }}" in text
    assert "EKS_CLUSTER_NAME: ${{ vars.EKS_CLUSTER_NAME || secrets.EKS_CLUSTER_NAME || 'flixtube' }}" in text


def test_common_steps_run_in_order():
    text = workflow_text()
    names = ("Checkout repository", "Resolve namespace", "Configure AWS credentials",
             "Preflight cluster and gco ECR repository", "Update kubeconfig")
    positions = [text.index(f"name: {name}") for name in names]
    assert positions == sorted(positions)


def test_namespace_step_writes_github_env():
    block = steps(workflow_text())["Resolve namespace"]
    for part in ('gco-dev/deploy/namespace.sh "${{ github.actor }}"', "NAMESPACE=", '>> "$GITHUB_ENV"'):
        assert part in block


def test_aws_credentials_and_kubeconfig_steps():
    text = workflow_text()
    env = job_env(text)
    assert "secrets.AWS_ACCESS_KEY_ID" in env and "secrets.AWS_SECRET_ACCESS_KEY" in env
    creds = steps(text)["Configure AWS credentials"]
    assert "uses: aws-actions/configure-aws-credentials@v4" in creds
    for part in ("aws-access-key-id: ${{ env.AWS_ACCESS_KEY_ID }}",
                 "aws-secret-access-key: ${{ env.AWS_SECRET_ACCESS_KEY }}", "aws-region: ${{ env.AWS_REGION }}"):
        assert part in creds
    assert 'run: aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER_NAME"' in steps(text)[
        "Update kubeconfig"]


def test_preflight_uses_gco_ecr_repository():
    block = steps(workflow_text())["Preflight cluster and gco ECR repository"]
    assert "run: ECR_REPOSITORIES=gco bash platform/verify-cluster.sh" in block


def test_down_runs_script_and_one_line_summary():
    all_steps = steps(workflow_text())
    destroy, summary = all_steps["Destroy instance"], all_steps["Summarise destroy"]
    assert "if: inputs.action == 'down'" in destroy and "NAMESPACE: ${{ env.NAMESPACE }}" in destroy
    assert "run: bash gco-dev/deploy/down.sh" in destroy
    assert "if: inputs.action == 'down'" in summary and summary.count("echo ") == 1
    assert "gco dev instance destroyed: ${NAMESPACE}" in summary and "$GITHUB_STEP_SUMMARY" in summary
    assert "secrets." not in summary


def test_no_continue_on_error():
    assert "continue-on-error" not in workflow_text()


UP_STEPS = ("Validate up inputs", "Checkout gco source", "Resolve gco commit", "Login to Amazon ECR",
            "Build and push gco image", "Prepare instance settings", "Start or update gco dev instance",
            "Wait for LoadBalancer endpoint", "Smoke test instance")


def test_up_guards_run_before_gco_checkout_and_are_up_only():
    text = workflow_text()
    validate = steps(text)["Validate up inputs"]
    assert "if: inputs.action == 'up'" in validate
    for part in ("TTL_HOURS", "ADMIN_TOKEN", "1 to 72", "GCO_DEV_ADMIN_TOKEN"):
        assert part in validate
    order = [text.index(f"name: {name}") for name in
             ("Validate up inputs", "Checkout gco source", "Login to Amazon ECR", "Build and push gco image")]
    assert order == sorted(order)


def test_preflight_runs_before_gco_build():
    text = workflow_text()
    preflight = text.index("name: Preflight cluster and gco ECR repository")
    assert preflight < text.index("name: Login to Amazon ECR") < text.index("name: Build and push gco image")


def test_up_checkout_uses_requested_ref_and_path():
    block = steps(workflow_text())["Checkout gco source"]
    for part in ("if: inputs.action == 'up'", "repository: ly2xxx/gco", "ref: ${{ inputs.gco_ref }}", "path: gco-src"):
        assert part in block


def test_resolve_gco_commit_uses_12_character_sha():
    block = steps(workflow_text())["Resolve gco commit"]
    for part in ("git -C gco-src rev-parse HEAD | cut -c1-12", "GCO_COMMIT=", '"$GITHUB_ENV"'):
        assert part in block


def test_ecr_login_and_image_tag_use_registry_namespace_and_commit():
    all_steps = steps(workflow_text())
    login, build = all_steps["Login to Amazon ECR"], all_steps["Build and push gco image"]
    assert "id: login-ecr" in login and "uses: aws-actions/amazon-ecr-login@v2" in login
    for part in ("REGISTRY: ${{ steps.login-ecr.outputs.registry }}", "NAMESPACE: ${{ env.NAMESPACE }}",
                 "GCO_COMMIT: ${{ env.GCO_COMMIT }}", 'image="${REGISTRY}/gco:${NAMESPACE}-${GCO_COMMIT}"',
                 'docker build -t "$image" gco-src', 'docker push "$image"', "GCO_IMAGE=${image}"):
        assert part in build


def test_prepare_instance_settings_computes_owner_and_expiry():
    block = steps(workflow_text())["Prepare instance settings"]
    for part in ('owner="${NAMESPACE#gco-}"', 'hours=$((10#${TTL_HOURS}))', 'expires_at="$(( $(date +%s) + hours * 3600 ))"',
                 "EXPIRES_UTC",
                 "OWNER=", "EXPIRES_AT=", "EXPIRES_UTC=", '"$GITHUB_ENV"'):
        assert part in block


def test_up_script_env_contains_required_and_optional_values():
    block = steps(workflow_text())["Start or update gco dev instance"]
    for line in ("if: inputs.action == 'up'", "NAMESPACE: ${{ env.NAMESPACE }}", "OWNER: ${{ env.OWNER }}",
                 "EXPIRES_AT: ${{ env.EXPIRES_AT }}", "GCO_IMAGE: ${{ env.GCO_IMAGE }}",
                 "ADMIN_TOKEN: ${{ secrets.GCO_DEV_ADMIN_TOKEN }}", "OLLAMA_API_KEY: ${{ secrets.GCO_OLLAMA_API_KEY }}",
                 "OLLAMA_MODEL: ${{ vars.GCO_OLLAMA_MODEL }}", "run: bash gco-dev/deploy/up.sh"):
        assert line in block
    assert "OLLAMA" not in block.split("env:")[0]  # the condition doesn't need the Ollama settings


def test_wait_for_endpoint_before_smoke():
    text = workflow_text()
    wait, smoke = steps(text)["Wait for LoadBalancer endpoint"], steps(text)["Smoke test instance"]
    for part in ("SERVICE: gco", "NAMESPACE: ${{ env.NAMESPACE }}", 'TIMEOUT_SECONDS: "600"',
                 "bash platform/wait-for-endpoint.sh", "INSTANCE_URL=", '"$GITHUB_ENV"'):
        assert part in wait
    assert 'run: bash gco-dev/deploy/smoke.sh "$INSTANCE_URL"' in smoke
    assert text.index("name: Wait for LoadBalancer endpoint") < text.index("name: Smoke test instance")


def test_up_only_steps_are_guarded_in_phase_3():
    all_steps = steps(workflow_text())
    for name in UP_STEPS:
        assert "if: inputs.action == 'up'" in all_steps[name], name
    for name in ("Destroy instance", "Summarise destroy"):
        assert "if: inputs.action == 'down'" in all_steps[name]


def test_up_steps_do_not_put_secrets_in_run_text():
    all_steps = steps(workflow_text())
    for name in UP_STEPS:
        assert "secrets." not in run_text(all_steps[name]), name


def test_workflow_is_valid_yaml():
    yaml = pytest.importorskip("yaml")
    workflow = yaml.safe_load(workflow_text())
    assert [step["name"] for step in workflow["jobs"]["instance"]["steps"]][-1] == "Write job summary"


def test_up_summary_contains_required_details_and_destroy_hint():
    block = steps(workflow_text())["Write job summary"]
    assert "if: inputs.action == 'up'" in block and "$GITHUB_STEP_SUMMARY" in block
    for key in ("NAMESPACE", "INSTANCE_URL", "GCO_REF", "GCO_COMMIT", "EXPIRES_UTC"):
        assert f"{key}: ${{{{" in block
    for part in ("${INSTANCE_URL}/?admin=TOKEN", "${INSTANCE_URL}/Scorecard_Lab?admin=TOKEN",
                 "Replace TOKEN with the GCO_DEV_ADMIN_TOKEN repository secret", "action: down"):
        assert part in block
    assert "secrets." not in block


def _env_lines(text):
    """Line numbers inside any `env:` block (top level, job or step)."""
    lines, inside, indent = set(), False, 0
    for number, line in enumerate(text.splitlines()):
        stripped = line.lstrip()
        if stripped == "env:":
            inside, indent = True, len(line) - len(stripped)
            continue
        if inside and stripped and len(line) - len(stripped) <= indent:
            inside = False
        if inside:
            lines.add(number)
    return lines


def test_secrets_expressions_are_only_in_env_blocks():
    text = workflow_text()
    in_env = _env_lines(text)
    secret_lines = [n for n, line in enumerate(text.splitlines()) if "secrets." in line]
    assert secret_lines and all(n in in_env for n in secret_lines)
    # Which secrets the workflow may read, by name, rather than how many lines mention them.
    assert set(re.findall(r"secrets\.([A-Z0-9_]+)", text)) <= {
        "AWS_REGION", "EKS_CLUSTER_NAME", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
        "GCO_DEV_ADMIN_TOKEN", "GCO_OLLAMA_API_KEY", "LITELLM_MASTER_KEY", "LITELLM_OLLAMA_API_KEY", "GCO_LEAGUE_UPLOAD_CODE",
    }


def test_no_secrets_in_any_run_text_or_summary():
    for name, block in steps(workflow_text()).items():
        assert "secrets." not in run_text(block), name


def test_down_summary_is_one_line_and_has_no_secret():
    block = steps(workflow_text())["Summarise destroy"]
    assert block.count("echo ") == 1 and "$GITHUB_STEP_SUMMARY" in block
    assert "gco dev instance destroyed: ${NAMESPACE}" in block and "secrets." not in block


def test_all_up_only_steps_are_guarded_including_summary():
    all_steps = steps(workflow_text())
    for name in UP_STEPS + ("Write job summary",):
        assert "if: inputs.action == 'up'" in all_steps[name], name
    for name in ("Destroy instance", "Summarise destroy"):
        assert "if: inputs.action == 'down'" in all_steps[name]


def test_ttl_with_leading_zero_is_decimal():
    """The expiry arithmetic from "Prepare instance settings", run with bash for 08 and 010."""
    for ttl, hours in (("08", 8), ("010", 10), ("72", 72)):
        out = subprocess.run(["bash", "-c", 'TTL_HOURS="$1"; hours=$((10#${TTL_HOURS})); echo "$hours"', "_", ttl],
                             text=True, capture_output=True, check=True).stdout
        assert int(out) == hours
