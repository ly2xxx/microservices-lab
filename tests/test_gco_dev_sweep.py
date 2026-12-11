"""gco dev instances, piece 4: the expiry sweep (with a fake kubectl), its workflow, and the destroy step."""
import os
import re
import subprocess
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (repo_root() / path).read_text(encoding="utf-8")


FAKE_KUBECTL = """#!/usr/bin/env bash
# The checkpoint-database drop's probes (gco-dev/deploy/db.sh) find no Postgres and aren't logged.
case "$*" in
  "get namespace llm"*|"get statefulset litellm-db"*) exit 1 ;;
esac
echo "$*" >> "$FAKE_KUBECTL_LOG"
case "$1" in
  get) cat "$FAKE_KUBECTL_NAMESPACES" ;;
  delete) exit 0 ;;
  *) exit 1 ;;
esac
"""
FAKE_DATE = '#!/usr/bin/env bash\necho "${FAKE_DATE_NOW:-2000}"\n'


def run_sweep(tmp_path: Path, namespace_lines: list[str], env: dict[str, str] | None = None,
              now: str | None = None) -> subprocess.CompletedProcess:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, body in (("kubectl", FAKE_KUBECTL), ("date", FAKE_DATE)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    (tmp_path / "namespaces").write_text("\n".join(namespace_lines))
    full = {k: v for k, v in os.environ.items() if k not in ("NOW", "ALL")}
    full.update(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", FAKE_KUBECTL_LOG=str(tmp_path / "kubectl.log"),
                FAKE_KUBECTL_NAMESPACES=str(tmp_path / "namespaces"), **(env or {}))
    if now is not None:
        full["NOW"] = now
    return subprocess.run(["bash", "gco-dev/deploy/sweep.sh"], cwd=repo_root(), env=full, text=True,
                          capture_output=True, check=False)


def kubectl_log(tmp_path: Path) -> str:
    log = tmp_path / "kubectl.log"
    return log.read_text() if log.exists() else ""


def test_sweep_deletes_expired_namespace(tmp_path):
    proc = run_sweep(tmp_path, ["gco-expired\t2000"], now="2000")
    assert proc.returncode == 0 and proc.stdout == "gco-expired deleted: expired at 2000 (now 2000)\n"
    assert "delete namespace gco-expired" in kubectl_log(tmp_path)
    # Only gco dev namespaces are ever listed, so nothing else can be swept.
    assert kubectl_log(tmp_path).splitlines()[0].startswith("get namespaces -l app.kubernetes.io/part-of=gco-dev ")


def test_sweep_keeps_future_namespace(tmp_path):
    proc = run_sweep(tmp_path, ["gco-future\t3000"], now="2000")
    assert proc.returncode == 0 and proc.stdout == "gco-future kept: expires at 3000 (now 2000)\n"
    assert "delete" not in kubectl_log(tmp_path)


def test_sweep_deletes_namespace_with_missing_expiry(tmp_path):
    proc = run_sweep(tmp_path, ["gco-missing\t<no value>", "gco-empty\t"], now="2000")
    assert proc.returncode == 0
    assert proc.stdout == "gco-missing deleted: expiry is missing\ngco-empty deleted: expiry is missing\n"
    assert "delete namespace gco-missing" in kubectl_log(tmp_path)


def test_sweep_deletes_namespace_with_non_numeric_expiry(tmp_path):
    proc = run_sweep(tmp_path, ["gco-bad\tsoon"], now="2000")
    assert proc.returncode == 0 and proc.stdout == "gco-bad deleted: expiry is non-numeric\n"
    assert "delete namespace gco-bad" in kubectl_log(tmp_path)


def test_sweep_all_deletes_every_namespace(tmp_path):
    proc = run_sweep(tmp_path, ["gco-a\t1000", "gco-b\t3000"], env={"ALL": "1"}, now="2000")
    lines = proc.stdout.splitlines()
    assert proc.returncode == 0 and len(lines) == 2 and all("deleted: ALL=1" in line for line in lines)
    log = kubectl_log(tmp_path)
    assert "delete namespace gco-a" in log and "delete namespace gco-b" in log


def test_sweep_no_namespaces_exits_zero(tmp_path):
    proc = run_sweep(tmp_path, [], now="2000")
    assert (proc.returncode, proc.stdout) == (0, "") and "delete" not in kubectl_log(tmp_path)


def test_sweep_default_now_uses_date_plus_s(tmp_path):
    proc = run_sweep(tmp_path, ["gco-past\t1999", "gco-future\t2001"], env={"FAKE_DATE_NOW": "2000"})
    assert proc.returncode == 0
    assert proc.stdout.splitlines() == ["gco-past deleted: expired at 1999 (now 2000)",
                                        "gco-future kept: expires at 2001 (now 2000)"]


def test_sweep_script_passes_bash_syntax_check():
    subprocess.run(["bash", "-n", "gco-dev/deploy/sweep.sh"], cwd=repo_root(), check=True)


# ---------------------------------------------------------------- the hourly sweep workflow

def workflow_text() -> str:
    return read(".github/workflows/gco-dev-sweep.yaml")


def run_blocks(text: str) -> list[str]:
    """The body of every `run: |` block."""
    blocks, lines = [], text.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^\s+run: \|\s*$", line):
            indent = len(line) - len(line.lstrip())
            body = []
            for following in lines[i + 1:]:
                if following.strip() and len(following) - len(following.lstrip()) <= indent:
                    break
                body.append(following)
            blocks.append("\n".join(body))
    return blocks


def test_sweep_workflow_has_schedule_and_dispatch():
    text = workflow_text()
    for part in ("schedule:", "cron: '17 * * * *'", "workflow_dispatch:"):
        assert part in text


def test_sweep_workflow_uses_concurrency():
    assert "concurrency: gco-dev-sweep" in workflow_text()


def test_sweep_workflow_env_and_credentials():
    text = workflow_text()
    for part in ("AWS_REGION: ${{ vars.AWS_REGION || secrets.AWS_REGION || 'eu-west-1' }}",
                 "EKS_CLUSTER_NAME: ${{ vars.EKS_CLUSTER_NAME || secrets.EKS_CLUSTER_NAME || 'flixtube' }}",
                 "uses: actions/checkout@v4", "uses: aws-actions/configure-aws-credentials@v4",
                 "aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}",
                 "aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}"):
        assert part in text


def test_sweep_workflow_missing_cluster_notice_and_success():
    text = workflow_text()
    for part in ('aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION"', "::notice::", "exit 0"):
        assert part in text


def test_sweep_workflow_success_path_updates_kubeconfig_and_runs_sweep():
    text = workflow_text()
    assert 'aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER_NAME"' in text
    assert "bash ./gco-dev/deploy/sweep.sh" in text
    assert text.count("if: steps.cluster.outputs.exists == 'true'") == 2


def test_sweep_workflow_has_no_secret_expressions_in_run_blocks():
    blocks = run_blocks(workflow_text())
    assert blocks and not any("secrets." in block for block in blocks)


# ---------------------------------------------------------------- the destroy step and the README

def step_names(text: str) -> list[str]:
    return re.findall(r"^\s*- name: (.+)$", text, re.MULTILINE)


def step_run_line(text: str, name: str) -> str:
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"- name: {name}")
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) < 8:
            break
        if line.strip().startswith("run:"):
            return line.strip()[len("run:"):].strip()
    raise AssertionError(f"no run line in step {name}")


def readme_section(text: str) -> str:
    return text[text.index("## Personal gco instances"):].split("\n## ", 1)[0]


def test_destroy_job_has_gco_dev_step_between_existing_steps():
    names = step_names(read(".github/workflows/deploy.yaml"))
    i = names.index("Update kubeconfig for EKS (tolerate a missing cluster)")
    # The AWS assist tutor's backup runs first, before anything is deleted (aws-assist-ui/deploy/backup.sh).
    assert names[i + 1:i + 4] == ["Back up AWS assist history",
                                  "Delete gco dev instances (releases their load balancers)",
                                  "Delete application resources (releases the LoadBalancer)"]


def test_destroy_gco_dev_step_has_exact_run_text():
    run = step_run_line(read(".github/workflows/deploy.yaml"), "Delete gco dev instances (releases their load balancers)")
    assert run == 'ALL=1 bash ./gco-dev/deploy/sweep.sh || echo "No gco dev instances to delete."'


def test_readme_has_personal_gco_instances_section():
    section = readme_section(read("README.md"))
    for part in ("**gco dev**", "`action: up`", "`action: down`", "`gco_ref`", "`ttl_hours`", "`GCO_DEV_ADMIN_TOKEN`",
                 "`GCO_OLLAMA_API_KEY`", "`GCO_OLLAMA_MODEL`", "The EKS cluster must be up", "hourly sweep",
                 "own load balancer", "$0.03/hour"):
        assert part in section
    # The workflow's name in the Actions tab is the one in .github/workflows/gco-dev.yaml.
    assert "name: gco dev\n" in read(".github/workflows/gco-dev.yaml")
