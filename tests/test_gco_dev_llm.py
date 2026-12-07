"""gco dev instances and the LiteLLM gateway: scripts/gco-dev-up.sh settings and the gco dev workflow route.

Runs with fake kubectl and envsubst on PATH; no cluster, network or secrets.
"""
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
UP_SCRIPT = "scripts/gco-dev-up.sh"
GATEWAY_URL = "http://litellm.llm.svc.cluster.local:4000"
# Made-up key values, built at runtime so secret scanners do not read them as real keys.
KEY_VALUE = "-".join(("not", "a", "real", "key"))
UNIQUE_VALUE = "-".join(("never", "printed", "anywhere"))

FAKE_KUBECTL = """#!/usr/bin/env bash
# Records each call as <n>.args and, for the secret it builds, its stdin as <n>.stdin.
n=$(ls "$KUBECTL_RECORD_DIR" | grep -c '\\.args$' || true)
printf '%s' "$*" > "$KUBECTL_RECORD_DIR/$n.args"
case "$*" in
  *--from-file=secrets.toml=/dev/stdin*) cat > "$KUBECTL_RECORD_DIR/$n.stdin" ;;
  # Like the real kubectl, read a piped manifest to the end: exiting early kills the writer with
  # SIGPIPE, and under pipefail the script fails with 141 (an intermittent failure).
  *"-f -"*) cat > /dev/null ;;
esac
exit 0
"""
FAKE_ENVSUBST = "#!/usr/bin/env bash\ncat\n"
REQUIRED = {"NAMESPACE": "alice", "OWNER": "alice", "EXPIRES_AT": "1893456000",
            "GCO_IMAGE": "registry/gco:test", "ADMIN_TOKEN": "admin-token"}
CLEARED = ("OLLAMA_API_KEY", "OLLAMA_MODEL", "LITELLM_API_KEY", "LITELLM_BASE_URL")


def run_up(tmp_path: Path, extra_env: dict[str, str] | None = None) -> tuple[subprocess.CompletedProcess, Path]:
    bin_dir, record = tmp_path / "bin", tmp_path / "record"
    bin_dir.mkdir()
    record.mkdir()
    for name, body in (("kubectl", FAKE_KUBECTL), ("envsubst", FAKE_ENVSUBST)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in CLEARED}
    env.update(REQUIRED, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", KUBECTL_RECORD_DIR=str(record))
    env.update(extra_env or {})
    proc = subprocess.run(["bash", UP_SCRIPT], cwd=REPO_ROOT, env=env, text=True, capture_output=True,
                          stdin=subprocess.DEVNULL)
    return proc, record


def secrets_toml(record: Path) -> str:
    (stdin,) = record.glob("*.stdin")
    return stdin.read_text()


@pytest.mark.parametrize("extra", [{}, {"LITELLM_API_KEY": "", "LITELLM_BASE_URL": ""}])
def test_up_omits_litellm_settings_when_unset_or_empty(tmp_path, extra):
    proc, record = run_up(tmp_path, extra)
    assert proc.returncode == 0, proc.stderr
    content = secrets_toml(record)
    assert 'ADMIN_TOKEN = "admin-token"' in content
    assert "LITELLM_API_KEY" not in content and "LITELLM_BASE_URL" not in content


def test_up_writes_litellm_settings_when_set(tmp_path):
    proc, record = run_up(tmp_path, {"LITELLM_API_KEY": KEY_VALUE, "LITELLM_BASE_URL": GATEWAY_URL})
    assert proc.returncode == 0, proc.stderr
    lines = secrets_toml(record).splitlines()
    assert f'LITELLM_API_KEY = "{KEY_VALUE}"' in lines
    assert f'LITELLM_BASE_URL = "{GATEWAY_URL}"' in lines


@pytest.mark.parametrize("name", ["LITELLM_API_KEY", "LITELLM_BASE_URL"])
@pytest.mark.parametrize("bad", ['"', "\\", "\n", "\r"])
def test_up_rejects_invalid_litellm_values_before_kubectl(tmp_path, name, bad):
    proc, record = run_up(tmp_path, {name: f"a{bad}b"})
    assert proc.returncode == 2
    assert f"{name} must not contain a double quote, backslash or line break" in proc.stderr
    assert not list(record.glob("*.args"))


def test_up_does_not_print_litellm_secret(tmp_path):
    proc, record = run_up(tmp_path, {"LITELLM_API_KEY": UNIQUE_VALUE, "LITELLM_BASE_URL": GATEWAY_URL})
    assert proc.returncode == 0, proc.stderr
    assert UNIQUE_VALUE not in proc.stdout + proc.stderr
    assert f'LITELLM_API_KEY = "{UNIQUE_VALUE}"' in secrets_toml(record)


# ---------------------------------------------------------------- the gco dev workflow, read as text

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "gco-dev.yaml"
LITELLM_ROUTE = "if: inputs.action == 'up' && inputs.llm != 'direct'"
DIRECT_ROUTE = "if: inputs.action == 'up' && inputs.llm == 'direct'"


def _workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def _step_block(text: str, name: str) -> str:
    match = re.compile(rf"(?ms)^\s*- name: {re.escape(name)}\n(.*?)(?=^\s*- name: |\Z)").search(text)
    assert match, name
    return match.group(1)


def _input_block(text: str, name: str) -> str:
    """The lines indented under `<name>:` in workflow_dispatch inputs."""
    return re.search(rf"^      {name}:\n((?:        .+\n)+)", text, re.M).group(1)


def _run_block(block: str) -> str:
    """The body of a step's `run: |`, dedented."""
    body = block[block.index("run: |") + len("run: |"):].splitlines()[1:]
    lines = [line for line in body if line.strip()]
    indent = min(len(line) - len(line.lstrip()) for line in lines)
    return "\n".join(line[indent:] for line in body) + "\n"


def test_workflow_exposes_llm_choice_input():
    block = _input_block(_workflow_text(), "llm")
    for part in ("type: choice", "options: [litellm, direct]", "default: litellm"):
        assert part in block


def test_litellm_start_step_env():
    block = _step_block(_workflow_text(), "Start or update gco dev instance with LiteLLM")
    assert LITELLM_ROUTE in block
    for part in ("NAMESPACE: ${{ env.NAMESPACE }}", "OWNER: ${{ env.OWNER }}", "EXPIRES_AT: ${{ env.EXPIRES_AT }}",
                 "GCO_IMAGE: ${{ env.GCO_IMAGE }}", "ADMIN_TOKEN: ${{ secrets.GCO_DEV_ADMIN_TOKEN }}",
                 "LITELLM_API_KEY: ${{ secrets.LITELLM_MASTER_KEY }}",
                 f"LITELLM_BASE_URL: {GATEWAY_URL}", "run: bash scripts/gco-dev-up.sh"):
        assert part in block
    assert "OLLAMA_API_KEY" not in block and "OLLAMA_MODEL" not in block


def test_direct_start_step_env():
    block = _step_block(_workflow_text(), "Start or update gco dev instance")
    assert "OLLAMA_API_KEY: ${{ secrets.GCO_OLLAMA_API_KEY }}" in block
    assert "LITELLM_API_KEY" not in block and "LITELLM_BASE_URL" not in block


def test_exactly_one_start_step_runs_per_route():
    text = _workflow_text()
    conditions = [_step_block(text, name).splitlines()[0].strip() for name in
                  ("Start or update gco dev instance", "Start or update gco dev instance with LiteLLM")]
    assert conditions == [DIRECT_ROUTE, LITELLM_ROUTE]


@pytest.mark.parametrize("route, expected, absent", [
    ("litellm", "the instance uses LiteLLM and not direct Ollama", "the instance uses direct Ollama"),
    ("direct", "the instance uses direct Ollama and not LiteLLM", "the instance uses LiteLLM"),
])
def test_summary_reports_llm_route(tmp_path, route, expected, absent):
    block = _step_block(_workflow_text(), "Write job summary")
    assert "LLM_ROUTE: ${{ inputs.llm }}" in block
    summary = tmp_path / "summary.md"
    proc = subprocess.run(["bash", "-e", "-c", _run_block(block)], text=True, capture_output=True,
                          env={**os.environ, "LLM_ROUTE": route, "GITHUB_STEP_SUMMARY": str(summary)})
    assert proc.returncode == 0, proc.stderr
    assert expected in summary.read_text() and absent not in summary.read_text()


# ---------------------------------------------------------------- gco dev deploys and checks the gateway

SECRETS_ERROR = "::error::Add the LITELLM_MASTER_KEY and LITELLM_OLLAMA_API_KEY repository secrets, or use llm: direct."
GATEWAY_STEPS = ("Check gco supports LiteLLM", "Deploy LiteLLM gateway", "Check instance reaches LiteLLM")


def _step_names(text: str) -> list[str]:
    return re.findall(r"(?m)^      - name: (.+)$", text)


def _fake_kubectl(tmp_path: Path, exit_code: int = 0) -> tuple[Path, Path]:
    bin_dir, record_file = tmp_path / "bin", tmp_path / "kubectl-args.txt"
    bin_dir.mkdir()
    (bin_dir / "kubectl").write_text(f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "$RECORD_FILE"\nexit {exit_code}\n')
    (bin_dir / "kubectl").chmod(0o755)
    return bin_dir, record_file


def _run(script: str, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-e", "-c", script], cwd=cwd, env={**os.environ, **env}, text=True, capture_output=True)


@pytest.mark.parametrize("route, master, ollama, fails", [
    ("litellm", "", "set", True),
    ("litellm", "set", "", True),
    ("", "", "", True),            # a dispatch without the input takes the gateway route
    ("litellm", "set", "set", False),
    ("direct", "", "", False),
])
def test_validate_up_inputs_litellm_secret_guard(tmp_path, route, master, ollama, fails):
    block = _step_block(_workflow_text(), "Validate up inputs")
    for part in ("LLM_ROUTE: ${{ inputs.llm }}", "LITELLM_MASTER_KEY: ${{ secrets.LITELLM_MASTER_KEY }}",
                 "LITELLM_OLLAMA_API_KEY: ${{ secrets.LITELLM_OLLAMA_API_KEY }}"):
        assert part in block
    (guard,) = [line.strip() for line in _run_block(block).splitlines() if "LLM_ROUTE" in line]
    proc = _run(guard, tmp_path, {"LLM_ROUTE": route, "LITELLM_MASTER_KEY": master, "LITELLM_OLLAMA_API_KEY": ollama})
    assert (proc.returncode != 0) is fails
    assert (SECRETS_ERROR in proc.stdout) is fails


def test_check_gco_supports_litellm_requires_file(tmp_path):
    run = _run_block(_step_block(_workflow_text(), "Check gco supports LiteLLM"))
    proc = _run(run, tmp_path, {"GCO_REF": "feature/test"})
    assert proc.returncode != 0
    assert ("::error::gco ref feature/test has no llm_route.py, so it cannot use LiteLLM; "
            "build a newer ref or use llm: direct.") in proc.stdout
    (tmp_path / "gco-src").mkdir()
    (tmp_path / "gco-src" / "llm_route.py").write_text("")
    proc = _run(run, tmp_path, {"GCO_REF": "feature/test"})
    assert proc.returncode == 0 and "::error::" not in proc.stdout


def test_gateway_steps_are_in_required_order():
    names = _step_names(_workflow_text())
    assert names[names.index("Checkout gco source") + 1:names.index("Checkout gco source") + 3] == list(GATEWAY_STEPS[:2])
    assert names.index("Deploy LiteLLM gateway") < names.index("Build and push gco image")
    assert names.index("Deploy LiteLLM gateway") < names.index("Start or update gco dev instance with LiteLLM")
    assert names[names.index("Smoke test instance") + 1] == "Check instance reaches LiteLLM"
    assert "Preflight LiteLLM gateway" not in names
    assert names[-1] == "Write job summary"


def test_deploy_litellm_gateway_step_env_and_run():
    block = _step_block(_workflow_text(), "Deploy LiteLLM gateway")
    for part in ("LITELLM_MASTER_KEY: ${{ secrets.LITELLM_MASTER_KEY }}",
                 "LITELLM_OLLAMA_API_KEY: ${{ secrets.LITELLM_OLLAMA_API_KEY }}"):
        assert part in block
    assert re.search(r"(?m)^\s+run: bash \./scripts/litellm-up\.sh$", block)


@pytest.mark.parametrize("exit_code", [0, 1])
def test_check_instance_reaches_litellm_succeeds_and_fails(tmp_path, exit_code):
    bin_dir, record_file = _fake_kubectl(tmp_path, exit_code)
    run = _run_block(_step_block(_workflow_text(), "Check instance reaches LiteLLM"))
    proc = _run(run, tmp_path, {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "NAMESPACE": "test-ns",
                                "RECORD_FILE": str(record_file)})
    assert proc.returncode == exit_code
    assert ("::error::The instance cannot reach the LiteLLM gateway." in proc.stdout) is bool(exit_code)
    args = record_file.read_text()
    for part in ("exec -n test-ns deploy/gco -- python -c", f"{GATEWAY_URL}/health/liveliness", "timeout=10"):
        assert part in args


def test_reach_check_python_is_valid():
    run = _run_block(_step_block(_workflow_text(), "Check instance reaches LiteLLM"))
    code = re.search(r"python -c '([^']+)'", run).group(1)
    compile(code, "<reach-check>", "exec")


def test_new_gateway_steps_are_up_and_litellm_only():
    text = _workflow_text()
    for name in GATEWAY_STEPS:
        assert LITELLM_ROUTE in _step_block(text, name), name
