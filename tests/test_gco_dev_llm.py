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


def test_litellm_preflight_checks_deployment_and_has_failure_message():
    block = _step_block(_workflow_text(), "Preflight LiteLLM gateway")
    assert LITELLM_ROUTE in block
    for part in ("kubectl get deployment litellm -n llm", "deploy the gateway or use", "llm: direct", "exit 1"):
        assert part in block


@pytest.mark.parametrize("deployed", [True, False])
def test_litellm_preflight_fails_only_without_the_deployment(tmp_path, deployed):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "kubectl").write_text(f"#!/usr/bin/env bash\nexit {0 if deployed else 1}\n")
    (bin_dir / "kubectl").chmod(0o755)
    run = _run_block(_step_block(_workflow_text(), "Preflight LiteLLM gateway"))
    proc = subprocess.run(["bash", "-e", "-c", run], env={**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"},
                          text=True, capture_output=True)
    assert (proc.returncode == 0) is deployed
    assert ("deploy the gateway or use llm: direct" in proc.stdout) is not deployed


def test_direct_skips_litellm_preflight():
    text = _workflow_text()
    assert LITELLM_ROUTE in _step_block(text, "Preflight LiteLLM gateway")
    assert DIRECT_ROUTE in _step_block(text, "Start or update gco dev instance")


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


def test_litellm_preflight_runs_after_kubeconfig_before_litellm_start():
    text = _workflow_text()
    order = [text.index(f"- name: {name}\n") for name in
             ("Update kubeconfig", "Preflight LiteLLM gateway", "Build and push gco image",
              "Start or update gco dev instance with LiteLLM")]
    assert order == sorted(order)
