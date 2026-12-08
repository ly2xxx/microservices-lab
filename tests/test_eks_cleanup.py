"""Resilient EKS, piece 2: reconcile, delete and diagnostics scripts (fake aws), and their workflow steps."""
from pathlib import Path
import os
import re
import subprocess

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
FAKE_AWS = r'''#!/usr/bin/env bash
set -euo pipefail
echo "$*" >> "$FAKE_AWS_LOG"
if [[ -n "${FAKE_FAIL_COMMAND:-}" && "$*" == *"$FAKE_FAIL_COMMAND"* ]]; then
  exit 1
fi
if [[ -n "${FAKE_CLUSTER_ERROR:-}" && "$*" == *"eks describe-cluster"* ]]; then
  echo "$FAKE_CLUSTER_ERROR" >&2; exit 254
fi
nodegroup=""
prev=""
for arg in "$@"; do
  [[ "$prev" == "--nodegroup-name" ]] && nodegroup="$arg"
  prev="$arg"
done
status="${FAKE_DEFAULT_STATUS:-ACTIVE}"
for entry in ${FAKE_STATUSES:-}; do
  [[ "${entry%%=*}" == "$nodegroup" ]] && status="${entry#*=}"
done
# After a delete request for this group, report FAKE_STATUS_AFTER_DELETE when set.
if [[ -n "${FAKE_STATUS_AFTER_DELETE:-}" && "$*" != *"delete-nodegroup"* ]] \
   && grep -q "eks delete-nodegroup .*--nodegroup-name $nodegroup " "$FAKE_AWS_LOG"; then
  status="$FAKE_STATUS_AFTER_DELETE"
fi
case "$*" in
  *"eks describe-cluster"*)
    if [[ "${FAKE_CLUSTER_EXISTS:-0}" != "1" ]]; then echo "ResourceNotFoundException" >&2; exit 1; fi
    echo "${FAKE_CLUSTER_STATUS:-ACTIVE}" ;;
  *"eks list-nodegroups"*) printf '%b\n' "${FAKE_NODEGROUPS:-}" ;;
  *"eks describe-nodegroup"*)
    if [[ "$*" == *"nodegroup.health.issues"* ]]; then printf '%b' "${FAKE_ISSUES:-}"; else echo "$status"; fi ;;
  *"eks delete-nodegroup"* | *"eks wait nodegroup-deleted"*) exit 0 ;;
  *) echo "unexpected aws call: $*" >&2; exit 1 ;;
esac
'''
CLEARED = ("AWS_REGION", "EKS_CLUSTER_NAME", "STATE_NODEGROUPS", "FAKE_CLUSTER_EXISTS", "FAKE_CLUSTER_STATUS",
           "FAKE_NODEGROUPS", "FAKE_STATUSES", "FAKE_DEFAULT_STATUS", "FAKE_ISSUES", "FAKE_FAIL_COMMAND",
           "FAKE_CLUSTER_ERROR", "FAKE_STATUS_AFTER_DELETE")
BASE_ENV = {"AWS_REGION": "eu-west-1", "EKS_CLUSTER_NAME": "flixtube"}


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def write_fake_aws(tmp_path: Path) -> tuple[Path, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "aws").write_text(FAKE_AWS)
    (bin_dir / "aws").chmod(0o755)
    return bin_dir, tmp_path / "aws.log"


def run_script(tmp_path: Path, script: str, env: dict[str, str]) -> tuple[subprocess.CompletedProcess, list[str]]:
    bin_dir, log = write_fake_aws(tmp_path)
    full = {k: v for k, v in os.environ.items() if k not in CLEARED}
    full.update(env, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", FAKE_AWS_LOG=str(log))
    proc = subprocess.run(["bash", script], cwd=REPO_ROOT, env=full, text=True, capture_output=True)
    return proc, (log.read_text().splitlines() if log.exists() else [])


def deletes(calls: list[str]) -> list[str]:
    return [c for c in calls if "delete-nodegroup" in c or "wait nodegroup-deleted" in c]


RECONCILE = "platform/reconcile-nodegroups.sh"


def test_reconcile_requires_aws_region(tmp_path):
    proc, calls = run_script(tmp_path, RECONCILE, {"EKS_CLUSTER_NAME": "flixtube"})
    assert proc.returncode == 2 and "set AWS_REGION" in proc.stderr and calls == []


def test_reconcile_requires_cluster_name(tmp_path):
    proc, calls = run_script(tmp_path, RECONCILE, {"AWS_REGION": "eu-west-1"})
    assert proc.returncode == 2 and "set EKS_CLUSTER_NAME" in proc.stderr and calls == []


def test_reconcile_missing_cluster_exits_zero(tmp_path):
    proc, calls = run_script(tmp_path, RECONCILE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "0"})
    assert proc.returncode == 0 and "does not exist" in proc.stdout.lower() and deletes(calls) == []


@pytest.mark.parametrize("status", ["CREATE_FAILED", "DEGRADED", "DELETE_FAILED"])
def test_reconcile_deletes_failed_orphan(tmp_path, status):
    proc, calls = run_script(tmp_path, RECONCILE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "orphan",
                                                   "FAKE_STATUSES": f"orphan={status}", "STATE_NODEGROUPS": ""})
    assert proc.returncode == 0, proc.stderr
    assert f"deleted orphan ({status})" in proc.stdout
    acts = deletes(calls)
    assert len(acts) == 2 and "delete-nodegroup" in acts[0] and "wait nodegroup-deleted" in acts[1]
    assert all("--nodegroup-name orphan" in act for act in acts)


def test_reconcile_skips_state_nodegroup(tmp_path):
    proc, calls = run_script(tmp_path, RECONCILE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "managed",
                                                   "FAKE_STATUSES": "managed=CREATE_FAILED", "STATE_NODEGROUPS": "managed"})
    assert proc.returncode == 0 and deletes(calls) == []


def test_reconcile_rejects_active_orphan_with_import_hint(tmp_path):
    proc, calls = run_script(tmp_path, RECONCILE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "other",
                                                   "FAKE_STATUSES": "other=ACTIVE"})
    assert proc.returncode == 1
    assert "::error::" in proc.stdout and "terraform import aws_eks_node_group.default flixtube:other" in proc.stdout
    assert deletes(calls) == []


def test_reconcile_waits_when_the_group_is_already_deleting(tmp_path):
    proc, calls = run_script(tmp_path, RECONCILE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "orphan",
                                                   "FAKE_STATUSES": "orphan=DELETE_FAILED",
                                                   "FAKE_FAIL_COMMAND": "eks delete-nodegroup",
                                                   "FAKE_STATUS_AFTER_DELETE": "DELETING"})
    assert proc.returncode == 0 and "already being deleted" in proc.stdout
    assert "wait nodegroup-deleted" in deletes(calls)[-1]


def test_reconcile_fails_when_the_delete_request_fails_otherwise(tmp_path):
    proc, calls = run_script(tmp_path, RECONCILE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "orphan",
                                                   "FAKE_STATUSES": "orphan=DELETE_FAILED",
                                                   "FAKE_FAIL_COMMAND": "eks delete-nodegroup"})
    assert proc.returncode == 1 and "::error::Could not delete node group orphan (status DELETE_FAILED)" in proc.stdout
    assert not any("wait nodegroup-deleted" in c for c in calls)


@pytest.mark.parametrize("script", ["platform/reconcile-nodegroups.sh", "platform/delete-nodegroups.sh"])
def test_cluster_lookup_error_other_than_not_found_fails(tmp_path, script):
    error = "AccessDeniedException: no eks:DescribeCluster"
    proc, calls = run_script(tmp_path, script, {**BASE_ENV, "FAKE_CLUSTER_ERROR": error})
    assert proc.returncode == 1 and "::error::Could not describe cluster flixtube: AccessDeniedException" in proc.stdout
    assert deletes(calls) == []


def test_reconcile_reads_node_groups_from_every_output_line(tmp_path):
    proc, calls = run_script(tmp_path, RECONCILE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "a\\tb\\nc",
                                                   "FAKE_DEFAULT_STATUS": "CREATE_FAILED"})
    assert proc.returncode == 0
    assert proc.stdout.splitlines() == ["deleted a (CREATE_FAILED)", "deleted b (CREATE_FAILED)", "deleted c (CREATE_FAILED)"]


def test_reconcile_script_passes_bash_syntax_check():
    subprocess.run(["bash", "-n", RECONCILE], cwd=REPO_ROOT, check=True)


DELETE = "platform/delete-nodegroups.sh"


def test_delete_nodegroups_requires_aws_region(tmp_path):
    proc, calls = run_script(tmp_path, DELETE, {"EKS_CLUSTER_NAME": "flixtube"})
    assert proc.returncode == 2 and "set AWS_REGION" in proc.stderr and calls == []


def test_delete_nodegroups_requires_cluster_name(tmp_path):
    proc, calls = run_script(tmp_path, DELETE, {"AWS_REGION": "eu-west-1"})
    assert proc.returncode == 2 and "set EKS_CLUSTER_NAME" in proc.stderr and calls == []


def test_delete_nodegroups_missing_cluster_makes_no_delete_or_wait_calls(tmp_path):
    proc, calls = run_script(tmp_path, DELETE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "0"})
    assert proc.returncode == 0 and "does not exist" in proc.stdout and deletes(calls) == []


def test_delete_nodegroups_deletes_every_nodegroup_and_waits(tmp_path):
    proc, calls = run_script(tmp_path, DELETE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "one two"})
    assert proc.returncode == 0 and proc.stdout.splitlines() == ["deleted one", "deleted two"]
    acts = [("delete" if "delete-nodegroup" in c else "wait") + " " + c.split("--nodegroup-name ")[1].split()[0]
            for c in deletes(calls)]
    assert acts == ["delete one", "wait one", "delete two", "wait two"]


def test_delete_nodegroups_no_nodegroups_makes_no_delete_or_wait_calls(tmp_path):
    proc, calls = run_script(tmp_path, DELETE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": ""})
    assert proc.returncode == 0 and deletes(calls) == []


def test_delete_nodegroups_waits_when_the_group_is_already_deleting(tmp_path):
    proc, calls = run_script(tmp_path, DELETE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "busy",
                                                "FAKE_FAIL_COMMAND": "eks delete-nodegroup",
                                                "FAKE_STATUS_AFTER_DELETE": "DELETING"})
    assert proc.returncode == 0 and "wait nodegroup-deleted" in deletes(calls)[-1]


def test_delete_nodegroups_fails_when_the_delete_request_fails_otherwise(tmp_path):
    proc, calls = run_script(tmp_path, DELETE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "busy",
                                                "FAKE_FAIL_COMMAND": "eks delete-nodegroup"})
    assert proc.returncode == 1 and "::error::Could not delete node group busy" in proc.stdout


def test_delete_nodegroups_reads_every_output_line_and_skips_none(tmp_path):
    proc, _ = run_script(tmp_path, DELETE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "one\\ntwo"})
    assert proc.stdout.splitlines() == ["deleted one", "deleted two"]
    (tmp_path / "none").mkdir()
    proc, calls = run_script(tmp_path / "none", DELETE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "None"})
    assert proc.returncode == 0 and deletes(calls) == []


def test_delete_nodegroups_script_passes_bash_syntax_check():
    subprocess.run(["bash", "-n", DELETE], cwd=REPO_ROOT, check=True)


DIAGNOSTICS = "platform/eks-diagnostics.sh"
ACTIVE_CLUSTER = {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_CLUSTER_STATUS": "ACTIVE", "FAKE_NODEGROUPS": "default"}


def test_diagnostics_requires_aws_region(tmp_path):
    proc, calls = run_script(tmp_path, DIAGNOSTICS, {"EKS_CLUSTER_NAME": "flixtube"})
    assert proc.returncode == 2 and "set AWS_REGION" in proc.stderr and calls == []


def test_diagnostics_requires_cluster_name(tmp_path):
    proc, calls = run_script(tmp_path, DIAGNOSTICS, {"AWS_REGION": "eu-west-1"})
    assert proc.returncode == 2 and "set EKS_CLUSTER_NAME" in proc.stderr and calls == []


def test_diagnostics_missing_cluster_prints_markdown(tmp_path):
    proc, _ = run_script(tmp_path, DIAGNOSTICS, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "0"})
    assert proc.returncode == 0 and proc.stdout.startswith("## EKS cluster flixtube") and "does not exist" in proc.stdout


def test_diagnostics_reports_cluster_nodegroup_and_issues(tmp_path):
    proc, _ = run_script(tmp_path, DIAGNOSTICS, {**ACTIVE_CLUSTER, "FAKE_STATUSES": "default=CREATE_FAILED",
                                                 "FAKE_ISSUES": "AsgInstanceLaunchFailures\\tnot eligible for Free Tier\\n"})
    assert proc.returncode == 0
    for part in ("Cluster status: ACTIVE", "default: CREATE_FAILED", "AsgInstanceLaunchFailures: not eligible for Free Tier"):
        assert part in proc.stdout


def test_diagnostics_warns_on_active_cluster_without_active_nodegroup(tmp_path):
    proc, _ = run_script(tmp_path, DIAGNOSTICS, {**ACTIVE_CLUSTER, "FAKE_STATUSES": "default=DEGRADED"})
    assert proc.returncode == 0 and "$0.10/hour" in proc.stdout and "destroy" in proc.stdout.lower()


def test_diagnostics_does_not_warn_with_active_nodegroup(tmp_path):
    proc, _ = run_script(tmp_path, DIAGNOSTICS, {**ACTIVE_CLUSTER, "FAKE_STATUSES": "default=ACTIVE"})
    assert proc.returncode == 0 and "$0.10/hour" not in proc.stdout


def test_diagnostics_list_failure_is_reported_without_a_cost_warning(tmp_path):
    proc, _ = run_script(tmp_path, DIAGNOSTICS, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1",
                                                 "FAKE_FAIL_COMMAND": "eks list-nodegroups"})
    assert proc.returncode == 0 and "- could not list node groups" in proc.stdout and "$0.10/hour" not in proc.stdout


def test_diagnostics_warns_when_there_are_no_node_groups(tmp_path):
    proc, _ = run_script(tmp_path, DIAGNOSTICS, {**ACTIVE_CLUSTER, "FAKE_NODEGROUPS": ""})
    assert proc.returncode == 0 and "- none" in proc.stdout and "$0.10/hour" in proc.stdout


@pytest.mark.parametrize("failing", ["nodegroup.status", "nodegroup.health.issues"])
def test_diagnostics_never_fails_when_a_node_group_lookup_fails(tmp_path, failing):
    proc, _ = run_script(tmp_path, DIAGNOSTICS, {**ACTIVE_CLUSTER, "FAKE_STATUSES": "default=ACTIVE",
                                                 "FAKE_FAIL_COMMAND": failing})
    assert proc.returncode == 0 and "- default:" in proc.stdout


def test_diagnostics_reports_a_cluster_lookup_error(tmp_path):
    proc, _ = run_script(tmp_path, DIAGNOSTICS, {**BASE_ENV, "FAKE_CLUSTER_ERROR": "AccessDeniedException: denied"})
    assert proc.returncode == 0 and "Could not describe the cluster: AccessDeniedException: denied" in proc.stdout


def test_diagnostics_script_passes_bash_syntax_check():
    subprocess.run(["bash", "-n", DIAGNOSTICS], cwd=REPO_ROOT, check=True)


# ---------------------------------------------------------------- workflow wiring

JQ_STATE_NODEGROUPS = ('[.values.root_module.resources[]? | select(.type == "aws_eks_node_group") | '
                       '.values.node_group_name] | join(" ")')


def workflow_text() -> str:
    return read(".github/workflows/deploy.yaml")


def job_block(text: str, job: str) -> str:
    match = re.search(rf"^  {re.escape(job)}:\n(.*?)(?=^  [a-zA-Z0-9_-]+:\n|\Z)", text, re.M | re.S)
    assert match is not None
    return match.group(0)


def step_names(block: str) -> list[str]:
    return re.findall(r"^      - name: (.+)$", block, re.M)


def step_block(block: str, name: str) -> str:
    matches = list(re.finditer(r"^      - name: (.+)$", block, re.M))
    for i, m in enumerate(matches):
        if m.group(1) == name:
            return block[m.start():(matches[i + 1].start() if i + 1 < len(matches) else len(block))]
    raise AssertionError(f"no step {name}")


def test_plan_reconcile_step_runs_before_terraform_plan():
    block = job_block(workflow_text(), "plan")  # piece 3 moved planning into the plan job
    names = step_names(block)
    assert names.index("Preflight node instance type") < names.index("Reconcile node groups outside state") \
        < names.index("Terraform plan")
    step = step_block(block, "Reconcile node groups outside state")
    for part in ("terraform show -json | grep -m1 '^{'", JQ_STATE_NODEGROUPS,
                 "bash ../platform/reconcile-nodegroups.sh"):
        assert part in step


def test_reconcile_state_json_extraction_ignores_state_lock_notices():
    """`terraform show -json` can surround its JSON with lock notices; only the JSON must be parsed."""
    noisy = ('Acquiring state lock. This may take a few moments...\n'
             '{"values": {"root_module": {"resources": [{"type": "aws_eks_node_group", '
             '"values": {"node_group_name": "default"}}]}}}\n'
             'Releasing state lock. This may take a few moments...')
    script = 'STATE_IN="$1"; tf_show() { printf \'%s\\n\' "$STATE_IN"; }; ' \
             'STATE_JSON="$(tf_show | grep -m1 \'^{\')"; ' \
             f'printf \'%s\\n\' "$STATE_JSON" | jq -er \'{JQ_STATE_NODEGROUPS}\''
    out = subprocess.run(["bash", "-c", script, "_", noisy], text=True, capture_output=True, check=True)
    assert out.stdout == "default\n"


@pytest.mark.parametrize("state, names", [
    ('{"format_version": "1.0"}', ""),  # no state yet: `terraform show -json` has no values
    ('{"values": {"root_module": {"resources": [{"type": "aws_eks_node_group", "values": {"node_group_name": "default"}},'
     ' {"type": "aws_eks_cluster", "values": {"name": "flixtube"}}]}}}', "default"),
])
def test_state_nodegroups_jq_expression(state, names):
    out = subprocess.run(["jq", "-r", JQ_STATE_NODEGROUPS], input=state, text=True, capture_output=True, check=True)
    assert out.stdout == names + "\n"


def test_setup_diagnostics_is_last_and_conditional():
    block = job_block(workflow_text(), "setup")
    assert step_names(block)[-1] == "Diagnostics"
    step = step_block(block, "Diagnostics")
    for part in ("if: failure() || cancelled()", "bash ../platform/eks-diagnostics.sh", "$GITHUB_STEP_SUMMARY"):
        assert part in step


def test_destroy_delete_nodegroups_step_is_immediately_before_set_up_terraform():
    block = job_block(workflow_text(), "destroy")
    names = step_names(block)
    index = names.index("Delete node groups (EKS refuses to delete a cluster that has them)")
    assert names[index + 1] == "Set up Terraform"
    assert "bash ./platform/delete-nodegroups.sh" in step_block(block, names[index])


def test_destroy_diagnostics_is_last_and_conditional():
    block = job_block(workflow_text(), "destroy")
    assert step_names(block)[-1] == "Diagnostics"
    step = step_block(block, "Diagnostics")
    for part in ("if: failure() || cancelled()", "bash ./platform/eks-diagnostics.sh", "$GITHUB_STEP_SUMMARY"):
        assert part in step


def test_destroy_existing_three_steps_remain_in_order():
    names = step_names(job_block(workflow_text(), "destroy"))
    order = ["Update kubeconfig for EKS (tolerate a missing cluster)",
             "Delete gco dev instances (releases their load balancers)",
             "Delete application resources (releases the LoadBalancer)"]
    assert [names.index(n) for n in order] == sorted(names.index(n) for n in order)


def test_all_new_scripts_pass_bash_syntax_check():
    for script in (RECONCILE, DELETE, DIAGNOSTICS):
        subprocess.run(["bash", "-n", script], cwd=REPO_ROOT, check=True)
