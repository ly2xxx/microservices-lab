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
case "$*" in
  *"eks describe-cluster"*)
    if [[ "${FAKE_CLUSTER_EXISTS:-0}" != "1" ]]; then echo "ResourceNotFoundException" >&2; exit 1; fi
    echo "${FAKE_CLUSTER_STATUS:-ACTIVE}" ;;
  *"eks list-nodegroups"*) printf '%s\n' "${FAKE_NODEGROUPS:-}" ;;
  *"eks describe-nodegroup"*)
    if [[ "$*" == *"nodegroup.health.issues"* ]]; then printf '%b' "${FAKE_ISSUES:-}"; else echo "$status"; fi ;;
  *"eks delete-nodegroup"* | *"eks wait nodegroup-deleted"*) exit 0 ;;
  *) echo "unexpected aws call: $*" >&2; exit 1 ;;
esac
'''
CLEARED = ("AWS_REGION", "EKS_CLUSTER_NAME", "STATE_NODEGROUPS", "FAKE_CLUSTER_EXISTS", "FAKE_CLUSTER_STATUS",
           "FAKE_NODEGROUPS", "FAKE_STATUSES", "FAKE_DEFAULT_STATUS", "FAKE_ISSUES", "FAKE_FAIL_COMMAND")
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


RECONCILE = "scripts/reconcile-nodegroups.sh"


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


def test_reconcile_waits_even_when_the_delete_request_fails(tmp_path):
    proc, calls = run_script(tmp_path, RECONCILE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "orphan",
                                                   "FAKE_STATUSES": "orphan=DELETE_FAILED",
                                                   "FAKE_FAIL_COMMAND": "eks delete-nodegroup"})
    assert proc.returncode == 0 and "wait nodegroup-deleted" in deletes(calls)[-1]


def test_reconcile_script_passes_bash_syntax_check():
    subprocess.run(["bash", "-n", RECONCILE], cwd=REPO_ROOT, check=True)


DELETE = "scripts/delete-nodegroups.sh"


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


def test_delete_nodegroups_waits_even_when_the_delete_request_fails(tmp_path):
    proc, calls = run_script(tmp_path, DELETE, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1", "FAKE_NODEGROUPS": "busy",
                                                "FAKE_FAIL_COMMAND": "eks delete-nodegroup"})
    assert proc.returncode == 0 and "wait nodegroup-deleted" in deletes(calls)[-1]


def test_delete_nodegroups_script_passes_bash_syntax_check():
    subprocess.run(["bash", "-n", DELETE], cwd=REPO_ROOT, check=True)


DIAGNOSTICS = "scripts/eks-diagnostics.sh"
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


def test_diagnostics_never_fails_when_aws_lookup_fails(tmp_path):
    proc, _ = run_script(tmp_path, DIAGNOSTICS, {**BASE_ENV, "FAKE_CLUSTER_EXISTS": "1",
                                                 "FAKE_FAIL_COMMAND": "eks list-nodegroups"})
    assert proc.returncode == 0 and "- none" in proc.stdout and "$0.10/hour" in proc.stdout


def test_diagnostics_script_passes_bash_syntax_check():
    subprocess.run(["bash", "-n", DIAGNOSTICS], cwd=REPO_ROOT, check=True)
