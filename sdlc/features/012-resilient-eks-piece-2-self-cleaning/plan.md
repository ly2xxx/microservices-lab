<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/resilient-eks.md#rules-for-every-piece,docs/resilient-eks.md#facts-the-plan-must-not-guess,docs/resilient-eks.md#done,docs/resilient-eks.md#piece-2@74478bf -->
## Approach
Add three small bash scripts under `scripts/` for reconciliation, deletion, and diagnostics, prove each with a new pytest module using a fake `aws` executable, then insert only the required steps into `.github/workflows/deploy.yaml` while leaving existing job order and tests untouched.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Setup reconciles node groups outside Terraform state: `CREATE_FAILED`, `DEGRADED`, or `DELETE_FAILED` orphans are deleted and waited on, while any other orphan status fails with the `terraform import` hint; a missing cluster exits successfully. | 1, 2, 3, 4, 5, 20 | Phase 1 |
| Destroy deletes all node groups on the cluster and waits for each to be gone, exiting successfully when the cluster is absent. | 1, 6, 7, 8 | Phase 2 |
| Diagnostics produce Markdown cluster status, node-group status and health issues, and, when an `ACTIVE` cluster has no `ACTIVE` node group, the ~$0.10/hour billing warning and destroy instruction; diagnostics never fail. | 1, 9, 10, 11, 12, 13 | Phase 3 |
| The deployment workflow runs reconciliation before Terraform plan, runs node-group deletion before Terraform setup in destroy, and appends diagnostics as the last step in both setup and destroy under the approved failure/cancelled condition. | 14, 15, 16, 17, 18 | Phase 4 |
| Tests in `tests/test_eks_cleanup.py` exercise each script with a fake `aws` and assert the workflow steps’ positions and conditions; every new script passes `bash -n`. | 19, 20 | Phases 1–4 |
| The existing tests still pass. | 21 | Phases 1–4 |

## Phase 1: Reconcile unmanaged node groups
<!-- phase: 1 -->
<!-- targets: scripts/reconcile-nodegroups.sh, tests/test_eks_cleanup.py -->
<!-- frozen: .github/workflows/deploy.yaml, tests/test_deploy_workflow.py, tests/test_gco_dev_sweep.py, tests/test_eks_preflight.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py -->

**Goal:** `scripts/reconcile-nodegroups.sh` deletes failed/degraded unmanaged node groups, rejects other unmanaged node groups with the import hint, and treats a missing cluster as success.

**Changes:**
- `scripts/reconcile-nodegroups.sh`: new executable bash script.
  - Start with `#!/usr/bin/env bash` and `set -euo pipefail`.
  - Require `AWS_REGION` and `EKS_CLUSTER_NAME`; each missing variable prints exactly `set <NAME>` to stderr and exits `2` before any `aws` call.
  - Parse optional `STATE_NODEGROUPS` into a bash array:
    ```bash
    state_names=()
    if [[ -n "${STATE_NODEGROUPS:-}" ]]; then
      read -r -a state_names <<< "${STATE_NODEGROUPS}"
    fi
    ```
  - Define `is_state_nodegroup() { local wanted="$1" item; for item in "${state_names[@]:-}"; do [[ "$item" == "$wanted" ]] && return 0; done; return 1; }`.
  - Check cluster existence without aborting under `set -e`:
    ```bash
    if ! aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" >/dev/null 2>&1; then
      echo "Cluster $EKS_CLUSTER_NAME does not exist; nothing to reconcile"
      exit 0
    fi
    ```
  - List node groups with `aws eks list-nodegroups --cluster-name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query nodegroups --output text`; split non-empty output with `read -r -a nodegroups <<< "$nodegroups_raw"`.
  - For each name, skip empty names; if `is_state_nodegroup "$name"` succeeds, `continue` without deleting or waiting.
  - Read status with `aws eks describe-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" --query 'nodegroup.status' --output text`.
  - For `CREATE_FAILED`, `DEGRADED`, or `DELETE_FAILED`: run `aws eks delete-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION"`, then `aws eks wait nodegroup-deleted --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION"`, then `echo "deleted $name ($status)"`.
  - For any other status: print exactly one stdout line beginning `::error::` that contains `terraform import aws_eks_node_group.default $EKS_CLUSTER_NAME:$name`, then `exit 1`. Do not delete or wait for that node group.
  - Exit `0` after the loop.
- `tests/test_eks_cleanup.py`: new pytest module using the repository’s pytest style.
  - Constants: `REPO_ROOT = Path(__file__).resolve().parents[1]`.
  - `FAKE_AWS` bash text, written to `bin/aws`, chmod `0o755`, containing:
    - `#!/usr/bin/env bash`
    - `set -euo pipefail`
    - `echo "$*" >> "$FAKE_AWS_LOG"`
    - If `FAKE_FAIL_COMMAND` is non-empty and `"$*"` contains it, `exit 1`.
    - `*"eks describe-cluster"*`: if `FAKE_CLUSTER_EXISTS` is not `1`, print `ResourceNotFoundException` to stderr and exit `1`; otherwise print `FAKE_CLUSTER_STATUS` (default `ACTIVE`).
    - `*"eks list-nodegroups"*`: `printf '%s\n' "${FAKE_NODEGROUPS:-}"`.
    - `*"eks describe-nodegroup"*`: extract the value after `--nodegroup-name` from `$@`; default status from `FAKE_DEFAULT_STATUS` (default `ACTIVE`); override by scanning space-separated `FAKE_STATUSES` entries of the form `name=STATUS`; if `"$*"` contains `nodegroup.status`, print the status; if it contains `nodegroup.health.issues`, `printf '%b' "${FAKE_ISSUES:-}"`; otherwise print the status.
    - `*"eks delete-nodegroup"*` and `*"eks wait nodegroup-deleted"*`: exit `0`.
    - Anything else: print `unexpected aws call: $*` to stderr and exit `1`.
  - `write_fake_aws(tmp_path: Path) -> tuple[Path, Path]`: create `tmp_path / "bin"`, write `FAKE_AWS` to `bin/aws`, chmod `0o755`, return `(bin_dir, tmp_path / "aws.log")`.
  - `run_script(tmp_path: Path, script: str, env: dict[str, str]) -> tuple[subprocess.CompletedProcess, list[str]]`: build a clean environment removing `AWS_REGION`, `EKS_CLUSTER_NAME`, `STATE_NODEGROUPS`, `FAKE_CLUSTER_EXISTS`, `FAKE_CLUSTER_STATUS`, `FAKE_NODEGROUPS`, `FAKE_STATUSES`, `FAKE_DEFAULT_STATUS`, `FAKE_ISSUES`, `FAKE_FAIL_COMMAND`; merge `env`; set `PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}"` and `FAKE_AWS_LOG=str(log)`; run `["bash", script]` with `cwd=REPO_ROOT`, `text=True`, `capture_output=True`; return `(proc, log.read_text().splitlines() if log.exists() else [])`.
  - `BASE_ENV = {"AWS_REGION": "eu-west-1", "EKS_CLUSTER_NAME": "flixtube"}`.
  - Tests:
    - `test_reconcile_requires_aws_region(tmp_path)`: env only `EKS_CLUSTER_NAME`; assert returncode `2`, stderr contains `set AWS_REGION`, `calls == []`.
    - `test_reconcile_requires_cluster_name(tmp_path)`: env only `AWS_REGION`; assert returncode `2`, stderr contains `set EKS_CLUSTER_NAME`, `calls == []`.
    - `test_reconcile_missing_cluster_exits_zero(tmp_path)`: `FAKE_CLUSTER_EXISTS="0"`; assert returncode `0`, `proc.stdout.strip()` non-empty and `"does not exist" in proc.stdout.lower()`, no call contains `delete-nodegroup` or `wait nodegroup-deleted`.
    - `@pytest.mark.parametrize("status", ["CREATE_FAILED", "DEGRADED", "DELETE_FAILED"])` `test_reconcile_deletes_failed_orphan(tmp_path, status)`: `FAKE_CLUSTER_EXISTS="1"`, `FAKE_NODEGROUPS="orphan"`, `FAKE_STATUSES=f"orphan={status}"`, `STATE_NODEGROUPS=""`; assert returncode `0`, stdout contains `f"deleted orphan ({status})"`, calls contain a `delete-nodegroup` with `--nodegroup-name orphan` and a later `wait nodegroup-deleted` with `--nodegroup-name orphan`.
    - `test_reconcile_skips_state_nodegroup(tmp_path)`: `FAKE_CLUSTER_EXISTS="1"`, `FAKE_NODEGROUPS="managed"`, `FAKE_STATUSES="managed=CREATE_FAILED"`, `STATE_NODEGROUPS="managed"`; assert returncode `0`, no delete or wait call for `managed`.
    - `test_reconcile_rejects_active_orphan_with_import_hint(tmp_path)`: `FAKE_CLUSTER_EXISTS="1"`, `FAKE_NODEGROUPS="other"`, `FAKE_STATUSES="other=ACTIVE"`; assert returncode `1`, stdout contains `::error::` and `terraform import aws_eks_node_group.default flixtube:other`, no delete or wait call for `other`.
    - `test_reconcile_script_passes_bash_syntax_check()`: `subprocess.run(["bash", "-n", "scripts/reconcile-nodegroups.sh"], cwd=REPO_ROOT, check=True)`.

**Definition of done:**
- [ ] `tests/test_eks_cleanup.py`, reconcile tests above: prove spec behaviours 1–5 and `bash -n` for the reconcile script, using the fake `aws` log to assert delete/wait order and absence of calls for state-managed node groups.
- [ ] `bash -n scripts/reconcile-nodegroups.sh` exits `0`; the pytest test above runs it.

**Verify:**
```bash
python -m pytest tests/test_eks_cleanup.py -v
python -m pytest tests/test_eks_preflight.py tests/test_deploy_workflow.py tests/test_gco_dev_sweep.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Delete all node groups before destroy
<!-- phase: 2 -->
<!-- targets: scripts/delete-nodegroups.sh, tests/test_eks_cleanup.py -->
<!-- frozen: .github/workflows/deploy.yaml, scripts/reconcile-nodegroups.sh, tests/test_deploy_workflow.py, tests/test_gco_dev_sweep.py, tests/test_eks_preflight.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py -->

**Goal:** `scripts/delete-nodegroups.sh` deletes every node group on an existing cluster and waits for each deletion, and exits successfully with no delete/wait calls when the cluster is absent.

**Changes:**
- `scripts/delete-nodegroups.sh`: new executable bash script.
  - Start with `#!/usr/bin/env bash` and `set -euo pipefail`.
  - Require `AWS_REGION` and `EKS_CLUSTER_NAME`; missing values print `set <NAME>` to stderr and exit `2` before any `aws` call.
  - Check cluster existence with `if ! aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" >/dev/null 2>&1; then echo "Cluster $EKS_CLUSTER_NAME does not exist; no node groups to delete"; exit 0; fi`.
  - List node groups with `aws eks list-nodegroups --cluster-name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query nodegroups --output text`; split non-empty output into an array.
  - For each non-empty name: run `aws eks delete-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION"`, then `aws eks wait nodegroup-deleted --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION"`, then `echo "deleted $name"`.
  - Exit `0`.
- `tests/test_eks_cleanup.py`: append tests and do not change the existing helpers.
  - `test_delete_nodegroups_requires_aws_region(tmp_path)`: only `EKS_CLUSTER_NAME`; assert returncode `2`, stderr contains `set AWS_REGION`, `calls == []`.
  - `test_delete_nodegroups_requires_cluster_name(tmp_path)`: only `AWS_REGION`; assert returncode `2`, stderr contains `set EKS_CLUSTER_NAME`, `calls == []`.
  - `test_delete_nodegroups_missing_cluster_makes_no_delete_or_wait_calls(tmp_path)`: `FAKE_CLUSTER_EXISTS="0"`; assert returncode `0`, stdout contains `does not exist`, no call contains `delete-nodegroup` or `wait nodegroup-deleted`.
  - `test_delete_nodegroups_deletes_every_nodegroup_and_waits(tmp_path)`: `FAKE_CLUSTER_EXISTS="1"`, `FAKE_NODEGROUPS="one two"`; assert returncode `0`; assert calls contain `delete-nodegroup` for `one` and `two`, and `wait nodegroup-deleted` for `one` and `two`; assert index of delete `one` is before wait `one`, and wait `one` is before delete `two`.
  - `test_delete_nodegroups_no_nodegroups_makes_no_delete_or_wait_calls(tmp_path)`: `FAKE_CLUSTER_EXISTS="1"`, `FAKE_NODEGROUPS=""`; assert returncode `0`, no delete or wait call.
  - `test_delete_nodegroups_script_passes_bash_syntax_check()`: `subprocess.run(["bash", "-n", "scripts/delete-nodegroups.sh"], cwd=REPO_ROOT, check=True)`.

**Definition of done:**
- [ ] `tests/test_eks_cleanup.py`, delete tests above: prove spec behaviours 1, 6, 7, 8 and `bash -n` for the delete script.
- [ ] `bash -n scripts/delete-nodegroups.sh` exits `0` through the pytest test.

**Verify:**
```bash
python -m pytest tests/test_eks_cleanup.py -v
python -m pytest tests/test_eks_preflight.py tests/test_deploy_workflow.py tests/test_gco_dev_sweep.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Markdown diagnostics
<!-- phase: 3 -->
<!-- targets: scripts/eks-diagnostics.sh, tests/test_eks_cleanup.py -->
<!-- frozen: .github/workflows/deploy.yaml, scripts/reconcile-nodegroups.sh, scripts/delete-nodegroups.sh, tests/test_deploy_workflow.py, tests/test_gco_dev_sweep.py, tests/test_eks_preflight.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py -->

**Goal:** `scripts/eks-diagnostics.sh` always exits `0` after required env are present and prints Markdown with cluster status, node-group statuses, health issues, and the idle-cost warning only when an `ACTIVE` cluster has no `ACTIVE` node group.

**Changes:**
- `scripts/eks-diagnostics.sh`: new executable bash script.
  - Start with `#!/usr/bin/env bash` and `set -euo pipefail`.
  - Require `AWS_REGION` and `EKS_CLUSTER_NAME`; missing values print `set <NAME>` to stderr and exit `2` before any `aws` call.
  - Read cluster status without aborting:
    ```bash
    cluster_status="$(aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query 'cluster.status' --output text 2>/dev/null || true)"
    ```
  - If `cluster_status` is empty, print Markdown containing `## EKS cluster $EKS_CLUSTER_NAME`, a blank line, and `Cluster does not exist.`; then `exit 0`.
  - Otherwise print `## EKS cluster $EKS_CLUSTER_NAME`, `- Cluster status: $cluster_status`, and a node-group heading.
  - List node groups with `aws eks list-nodegroups --cluster-name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query nodegroups --output text 2>/dev/null || true`; split non-empty output.
  - Track `active_found=0`. For each non-empty node-group name:
    - `status="$(aws eks describe-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" --query 'nodegroup.status' --output text 2>/dev/null || true)"`; if empty set `status="UNKNOWN"`.
    - Print `- $name: $status`.
    - If `status == "ACTIVE"`, set `active_found=1`.
    - Read issues with `aws eks describe-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" --query 'nodegroup.health.issues[].[code,message]' --output text 2>/dev/null || true`.
    - Parse lines with `while IFS=$'\t' read -r code message; do [[ -z "${code:-}" ]] && continue; echo "  - $code: $message"; done <<< "$issues_raw"`.
  - After the loop, if `cluster_status == "ACTIVE"` and `active_found == 0`, print exactly one warning line containing the literal text `$0.10/hour` and an instruction to run the destroy workflow (or `terraform destroy`). Use single-quoted `echo` so the dollar sign is not expanded:
    ```bash
    echo '> **Idle cost warning:** the cluster is ACTIVE but has no ACTIVE node group. It bills about $0.10/hour. Run the destroy workflow (or `terraform destroy`) to stop the charges.'
    ```
  - Exit `0` at the end.
- `tests/test_eks_cleanup.py`: append tests and do not change existing helpers.
  - `test_diagnostics_requires_aws_region(tmp_path)`: only `EKS_CLUSTER_NAME`; assert returncode `2`, stderr contains `set AWS_REGION`, `calls == []`.
  - `test_diagnostics_requires_cluster_name(tmp_path)`: only `AWS_REGION`; assert returncode `2`, stderr contains `set EKS_CLUSTER_NAME`, `calls == []`.
  - `test_diagnostics_missing_cluster_prints_markdown(tmp_path)`: `FAKE_CLUSTER_EXISTS="0"`; assert returncode `0`, stdout contains `does not exist` and starts with or contains `## EKS cluster`.
  - `test_diagnostics_reports_cluster_nodegroup_and_issues(tmp_path)`: `FAKE_CLUSTER_EXISTS="1"`, `FAKE_CLUSTER_STATUS="ACTIVE"`, `FAKE_NODEGROUPS="default"`, `FAKE_STATUSES="default=ACTIVE"`, `FAKE_ISSUES="AccessDenied\\tcannot describe\\n"`; assert returncode `0`, stdout contains `Cluster status: ACTIVE`, `default: ACTIVE`, and `AccessDenied: cannot describe`.
  - `test_diagnostics_warns_on_active_cluster_without_active_nodegroup(tmp_path)`: `FAKE_CLUSTER_EXISTS="1"`, `FAKE_CLUSTER_STATUS="ACTIVE"`, `FAKE_NODEGROUPS="default"`, `FAKE_STATUSES="default=DEGRADED"`; assert returncode `0`, stdout contains `$0.10/hour` and `destroy` in lower case.
  - `test_diagnostics_does_not_warn_with_active_nodegroup(tmp_path)`: `FAKE_CLUSTER_EXISTS="1"`, `FAKE_CLUSTER_STATUS="ACTIVE"`, `FAKE_NODEGROUPS="default"`, `FAKE_STATUSES="default=ACTIVE"`; assert returncode `0`, `$0.10/hour` not in stdout.
  - `test_diagnostics_never_fails_when_aws_lookup_fails(tmp_path)`: `FAKE_CLUSTER_EXISTS="1"`, `FAKE_FAIL_COMMAND="eks list-nodegroups"`; assert returncode `0`.
  - `test_diagnostics_script_passes_bash_syntax_check()`: `subprocess.run(["bash", "-n", "scripts/eks-diagnostics.sh"], cwd=REPO_ROOT, check=True)`.

**Definition of done:**
- [ ] `tests/test_eks_cleanup.py`, diagnostics tests above: prove spec behaviours 1, 9–13 and `bash -n` for the diagnostics script.
- [ ] `bash -n scripts/eks-diagnostics.sh` exits `0` through the pytest test.

**Verify:**
```bash
python -m pytest tests/test_eks_cleanup.py -v
python -m pytest tests/test_eks_preflight.py tests/test_deploy_workflow.py tests/test_gco_dev_sweep.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Wire scripts into the deployment workflow
<!-- phase: 4 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_eks_cleanup.py -->
<!-- frozen: scripts/reconcile-nodegroups.sh, scripts/delete-nodegroups.sh, scripts/eks-diagnostics.sh, tests/test_deploy_workflow.py, tests/test_gco_dev_sweep.py, tests/test_eks_preflight.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py -->

**Goal:** The `setup` job reconciles before `Terraform plan` and appends diagnostics last on failure/cancellation; the `destroy` job deletes node groups immediately before `Set up Terraform` and appends diagnostics last on failure/cancellation.

**Changes:**
- `.github/workflows/deploy.yaml`:
  - In the `setup` job, insert before the existing `- name: Terraform plan` step, at the same six-space step indentation:
    ```yaml
          - name: Reconcile node groups outside state
            run: |
              STATE_NODEGROUPS="$(terraform show -json | jq -r '[.values.root_module.resources[]? | select(.type == "aws_eks_node_group") | .values.node_group_name] | join(" ")')"
              export STATE_NODEGROUPS
              bash ../scripts/reconcile-nodegroups.sh
    ```
  - In the `setup` job, append after the existing `- name: Summary` step so it becomes the last step:
    ```yaml
          - name: Diagnostics
            if: failure() || cancelled()
            run: |
              bash ../scripts/eks-diagnostics.sh >> "$GITHUB_STEP_SUMMARY"
    ```
  - In the `destroy` job, insert immediately before the existing `- name: Set up Terraform` step:
    ```yaml
          - name: Delete node groups (EKS refuses to delete a cluster that has them)
            run: bash ./scripts/delete-nodegroups.sh
    ```
  - In the `destroy` job, append after the existing `- name: Terraform destroy` step so it becomes the last step:
    ```yaml
          - name: Diagnostics
            if: failure() || cancelled()
            run: |
              bash ./scripts/eks-diagnostics.sh >> "$GITHUB_STEP_SUMMARY"
    ```
- `tests/test_eks_cleanup.py`: append workflow helpers and tests; do not modify existing helpers or tests.
  - `def workflow_text() -> str: return read(".github/workflows/deploy.yaml")` (reuse or define `read(path: str) -> str: return (REPO_ROOT / path).read_text(encoding="utf-8")`).
  - `def job_block(text: str, job: str) -> str`: regex `rf"^  {re.escape(job)}:\n(.*?)(?=^  [a-zA-Z0-9_-]+:\n|\Z)"` with `re.M | re.S`; assert match and return `match.group(0)`.
  - `def step_names(block: str) -> list[str]: return re.findall(r"^      - name: (.+)$", block, re.M)`.
  - `def step_block(block: str, name: str) -> str`: find all `^      - name: (.+)$` matches; for the matching name slice from its start to the next match start (or end of block); raise `AssertionError` if absent.
  - `test_setup_reconcile_step_runs_before_terraform_plan()`: `block = job_block(workflow_text(), "setup")`; assert `"Reconcile node groups outside state"` and `"Terraform plan"` are in `step_names(block)` and reconcile index is less than plan index; `step = step_block(block, "Reconcile node groups outside state")`; assert it contains `terraform show -json | jq -r`, the exact jq expression `[.values.root_module.resources[]? | select(.type == "aws_eks_node_group") | .values.node_group_name] | join(" ")`, and `bash ../scripts/reconcile-nodegroups.sh`.
  - `test_setup_diagnostics_is_last_and_conditional()`: `names = step_names(job_block(workflow_text(), "setup"))`; assert `names[-1] == "Diagnostics"`; `step = step_block(job_block(workflow_text(), "setup"), "Diagnostics")`; assert `if: failure() || cancelled()` in step, `bash ../scripts/eks-diagnostics.sh` in step, and `$GITHUB_STEP_SUMMARY` in step.
  - `test_destroy_delete_nodegroups_step_is_immediately_before_set_up_terraform()`: `names = step_names(job_block(workflow_text(), "destroy"))`; `index = names.index("Delete node groups (EKS refuses to delete a cluster that has them)")`; assert `names[index + 1] == "Set up Terraform"`; assert `bash ./scripts/delete-nodegroups.sh` in `step_block(..., "Delete node groups (EKS refuses to delete a cluster that has them)")`.
  - `test_destroy_diagnostics_is_last_and_conditional()`: same pattern as setup, but assert `bash ./scripts/eks-diagnostics.sh` in the last `Diagnostics` step.
  - `test_destroy_existing_three_steps_remain_in_order()`: names = destroy step names; assert index of `Update kubeconfig for EKS (tolerate a missing cluster)` < index of `Delete gco dev instances (releases their load balancers)` < index of `Delete application resources (releases the LoadBalancer)`.
  - `test_all_new_scripts_pass_bash_syntax_check()`: for `scripts/reconcile-nodegroups.sh`, `scripts/delete-nodegroups.sh`, `scripts/eks-diagnostics.sh`, run `subprocess.run(["bash", "-n", script], cwd=REPO_ROOT, check=True)`.

**Definition of done:**
- [ ] `tests/test_eks_cleanup.py`, workflow tests above: prove spec behaviours 14–18 and 19–20 across all scripts.
- [ ] `python -m pytest tests/test_deploy_workflow.py tests/test_gco_dev_sweep.py tests/test_eks_preflight.py -v` still passes after the workflow edits, proving spec behaviour 21 for the existing files this phase touches.

**Verify:**
```bash
python -m pytest tests/test_eks_cleanup.py -v
python -m pytest tests/test_deploy_workflow.py tests/test_gco_dev_sweep.py tests/test_eks_preflight.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Fake `aws` parsing may not match the real CLI argument shapes; Phase 1–3 tests catch missing env handling, delete/wait ordering, import hints, diagnostics output, and warnings.
- `set -euo pipefail` may abort diagnostics on an AWS lookup failure; Phase 3’s `test_diagnostics_never_fails_when_aws_lookup_fails` catches it.
- Duplicate `Diagnostics` step names in setup and destroy could confuse text-based helpers; Phase 4 uses job-scoped `job_block`/`step_block`, and the existing `tests/test_deploy_workflow.py`/`tests/test_gco_dev_sweep.py` still run in Phase 4 Verify.
- Inserting the destroy delete step in the wrong place could reorder the three protected destroy steps; Phase 4’s ordering test and `tests/test_gco_dev_sweep.py` catch it.
- `terraform show -json` could fail if state is empty; Phase 4 only asserts the workflow text, so runtime failure remains a workflow-level risk, mitigated by running after `Terraform init` in the same job.

## Open questions
- The exact missing-cluster sentence and destroy-instruction wording are unspecified; tests assert semantic content (`does not exist`, `$0.10/hour`, `destroy`) rather than an invented exact sentence.
- `STATE_NODEGROUPS` unset is treated as empty, matching the design’s required-env list.
- Diagnostics missing required env still exits `2` per the global rule; after required env are present, AWS/cluster lookup failures exit `0`.
- The exact JMESPath for health issues is assumed to be `nodegroup.health.issues[].[code,message]` with `--output text` producing tab-separated `code` and `message`; the fact sheet gives the list shape but not this query text.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/012-resilient-eks-piece-2-self-cleaning/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/012-resilient-eks-piece-2-self-cleaning`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

