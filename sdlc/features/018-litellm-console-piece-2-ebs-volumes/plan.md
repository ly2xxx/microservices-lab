<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#done,docs/litellm-console.md#piece-2@7b4f497 -->
## Approach
Add the EBS CSI addon, IAM role/policy, and pod identity association to Terraform; add two Bash cleanup scripts; wire those scripts into the existing `destroy` job in the exact required order; and create one pytest module that reads the Terraform/YAML as text and runs both scripts with fake `kubectl`/`aws` on `PATH`. No existing workload, gateway manifest, or unrelated workflow behavior changes.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Terraform declares the `aws-ebs-csi-driver` addon in `OVERWRITE` mode with `depends_on` the EBS CSI pod identity association; it also declares the `${var.app_name}-ebs-csi` role using the autoscaler trust, attaches `AmazonEBSCSIDriverPolicy`, and associates it with `kube-system`/`ebs-csi-controller-sa`. | 1, 2, 3, 4 | Phase 1 |
| `scripts/litellm-down.sh` runs `kubectl delete namespace llm --ignore-not-found --wait=true --timeout=600s`, then waits up to 300 s (every 10 s) until no PersistentVolume has `claimRef.namespace` `llm`, and exits 1 with a message on timeout. | 5, 6, 7, 8 | Phase 2 |
| `scripts/sweep-ebs-volumes.sh` deletes each available volume tagged `microservices-lab/cluster=$EKS_CLUSTER_NAME`, prints one line per volume, and treats no matching volumes as success. | 9, 10, 11, 12 | Phase 2 |
| The destroy job runs `Delete LiteLLM (releases its volume and load balancer)` immediately after `Delete application resources (releases the LoadBalancer)` using `bash ./scripts/litellm-down.sh || echo "No LiteLLM to delete."`, and runs `Sweep orphaned EBS volumes` with `if: always()` immediately after `Terraform destroy` and before `Diagnostics`. | 13, 14 | Phase 3 |
| `tests/test_litellm_storage.py` covers the EBS CSI Terraform, both cleanup scripts, their `bash -n` syntax checks, and the destroy-job ordering, with no network, cluster, or secrets. | 15, 16 (covering 1–14) | Phases 1–3 |
| The existing tests still pass. | 17 | Final verification |

## Phase 1: Terraform EBS CSI addon and identity
<!-- phase: 1 -->
<!-- targets: terraform/kubernetes-cluster.tf, terraform/iam.tf, tests/test_litellm_storage.py -->
<!-- frozen: tests/test_cluster_autoscaler.py, tests/test_eks_cleanup.py, tests/test_litellm_gateway.py, tests/test_deploy_workflow.py, .github/workflows/deploy.yaml, scripts/litellm-up.sh -->

**Goal:** Terraform declares the EBS CSI addon, its role, its managed-policy attachment, and its pod identity association exactly as the spec requires.

**Changes:**
- `terraform/kubernetes-cluster.tf`: append this resource after the existing `aws_eks_addon.pod_identity` block:
  ```hcl
  # Manages the EBS CSI driver as an EKS addon so PVCs can create gp3 volumes.
  resource "aws_eks_addon" "ebs_csi" {
    cluster_name                = aws_eks_cluster.cluster.name
    addon_name                  = "aws-ebs-csi-driver"
    resolve_conflicts_on_create = "OVERWRITE"
    resolve_conflicts_on_update = "OVERWRITE"

    depends_on = [aws_eks_pod_identity_association.ebs_csi]
  }
  ```
- `terraform/iam.tf`: append these three resources after `aws_eks_pod_identity_association.cluster_autoscaler`:
  ```hcl
  # The EBS CSI controller's AWS permissions, given through EKS Pod Identity.
  resource "aws_iam_role" "ebs_csi" {
    name = "${var.app_name}-ebs-csi"

    assume_role_policy = jsonencode({
      Version = "2012-10-17"
      Statement = [{
        Effect = "Allow"
        Action = [
          "sts:AssumeRole",
          "sts:TagSession",
        ]
        Principal = {
          Service = "pods.eks.amazonaws.com"
        }
      }]
    })
  }

  resource "aws_iam_role_policy_attachment" "ebs_csi" {
    role       = aws_iam_role.ebs_csi.name
    policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy"
  }

  resource "aws_eks_pod_identity_association" "ebs_csi" {
    cluster_name    = aws_eks_cluster.cluster.name
    namespace       = "kube-system"
    service_account = "ebs-csi-controller-sa"
    role_arn        = aws_iam_role.ebs_csi.arn

    depends_on = [aws_eks_addon.pod_identity]
  }
  ```
- `tests/test_litellm_storage.py`: create the module with `from pathlib import Path`, `REPO_ROOT = Path(__file__).resolve().parent.parent`, `def read(path: str | Path) -> str`, `def block(text: str, header: str) -> str`, and `def _compact(text: str) -> str`. `block` finds `header`, starts at the next `{`, counts brace depth, and returns through the matching `}`. `_compact` returns `" ".join(text.split())` so HCL alignment/newlines do not make assertions brittle.

**Definition of done:**
- [ ] `tests/test_litellm_storage.py`, test `test_terraform_ebs_csi_addon`: proves spec behaviour 1. Read `terraform/kubernetes-cluster.tf`, call `block(text, 'resource "aws_eks_addon" "ebs_csi"')`, compact it, and assert it contains `addon_name = "aws-ebs-csi-driver"`, `resolve_conflicts_on_create = "OVERWRITE"`, `resolve_conflicts_on_update = "OVERWRITE"`, `cluster_name = aws_eks_cluster.cluster.name`, and `depends_on = [aws_eks_pod_identity_association.ebs_csi]`.
- [ ] `tests/test_litellm_storage.py`, test `test_terraform_ebs_csi_iam_role`: proves spec behaviour 2. Read `terraform/iam.tf`, call `block(text, 'resource "aws_iam_role" "ebs_csi"')`, compact it, and assert it contains `name = "${var.app_name}-ebs-csi"`, `"pods.eks.amazonaws.com"`, `"sts:AssumeRole"`, and `"sts:TagSession"`.
- [ ] `tests/test_litellm_storage.py`, test `test_terraform_ebs_csi_policy_attachment`: proves spec behaviour 3. Read `terraform/iam.tf`, call `block(text, 'resource "aws_iam_role_policy_attachment" "ebs_csi"')`, compact it, and assert it contains `role = aws_iam_role.ebs_csi.name` and `policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy"`.
- [ ] `tests/test_litellm_storage.py`, test `test_terraform_ebs_csi_pod_identity_association`: proves spec behaviour 4. Read `terraform/iam.tf`, call `block(text, 'resource "aws_eks_pod_identity_association" "ebs_csi"')`, compact it, and assert it contains `cluster_name = aws_eks_cluster.cluster.name`, `namespace = "kube-system"`, `service_account = "ebs-csi-controller-sa"`, and `role_arn = aws_iam_role.ebs_csi.arn`.
- [ ] No subprocesses, cluster access, network, or fixtures are needed in this phase; pytest only reads files.

**Verify:**
```bash
python -m pytest tests/test_litellm_storage.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: LiteLLM and EBS cleanup scripts
<!-- phase: 2 -->
<!-- targets: scripts/litellm-down.sh, scripts/sweep-ebs-volumes.sh, tests/test_litellm_storage.py -->
<!-- frozen: terraform/kubernetes-cluster.tf, terraform/iam.tf, tests/test_cluster_autoscaler.py, tests/test_eks_cleanup.py, tests/test_litellm_gateway.py, .github/workflows/deploy.yaml -->

**Goal:** Both cleanup scripts implement the required namespace/PV wait and tag/status-filtered EBS sweep behavior, and their tests prove it without a cluster or network.

**Changes:**
- `scripts/litellm-down.sh`: create this executable Bash script:
  ```bash
  #!/usr/bin/env bash
  #
  # Deletes the LiteLLM namespace and waits for its PersistentVolumes to be released.
  set -euo pipefail

  kubectl delete namespace llm --ignore-not-found --wait=true --timeout=600s

  # Check once per 10s, for at most 300s. Tests replace sleep with a no-op.
  for attempt in $(seq 0 30); do
    if ! pvs="$(kubectl get pv -o jsonpath='{range .items[?(@.claimRef.namespace=="llm")]}{.metadata.name}{"\n"}{end}')"; then
      echo "kubectl failed while listing PersistentVolumes" >&2
      exit 1
    fi

    if [ -z "${pvs//[[:space:]]/}" ]; then
      exit 0
    fi

    if [ "${attempt}" -eq 30 ]; then
      break
    fi
    sleep 10
  done

  echo "Timed out after 300s waiting for PersistentVolumes claimed by namespace llm" >&2
  exit 1
  ```
- `scripts/sweep-ebs-volumes.sh`: create this executable Bash script:
  ```bash
  #!/usr/bin/env bash
  #
  # Deletes available EBS volumes tagged for this EKS cluster.
  set -euo pipefail

  if [ -z "${EKS_CLUSTER_NAME:-}" ]; then
    echo "set EKS_CLUSTER_NAME" >&2
    exit 2
  fi

  volumes="$(aws ec2 describe-volumes \
    --filters \
      "Name=tag:microservices-lab/cluster,Values=${EKS_CLUSTER_NAME}" \
      "Name=status,Values=available" \
    --output json)"

  volume_ids="$(printf '%s\n' "${volumes}" | jq -r --arg cluster "${EKS_CLUSTER_NAME}" '
    .Volumes[]
    | select(.State == "available")
    | select(any(.Tags[]?; .Key == "microservices-lab/cluster" and .Value == $cluster))
    | .VolumeId
  ')"

  if [ -z "${volume_ids}" ]; then
    exit 0
  fi

  while IFS= read -r volume_id; do
    [ -n "${volume_id}" ] || continue
    aws ec2 delete-volume --volume-id "${volume_id}" >/dev/null
    printf 'Deleted EBS volume %s\n' "${volume_id}"
  done <<< "${volume_ids}"
  ```
- `tests/test_litellm_storage.py`: extend with `import os`, `import subprocess`, and shared helpers:
  - `def _write_executable(path: Path, text: str) -> None`: write text and `path.chmod(0o755)`.
  - `def _recorded_calls(record: Path) -> list[list[str]]`: read `args-*.txt`, sort by numeric suffix, and return each file split into lines.
  - `def _run_script(tmp_path: Path, script: str, fake_scripts: dict[str, str], env: dict[str, str] | None = None) -> tuple[subprocess.CompletedProcess, Path]`: create `bin/`, `record/`, write each fake into `bin/`, run `subprocess.run(["bash", str(REPO_ROOT / script)], cwd=REPO_ROOT, env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "RECORD_DIR": str(record), **(env or {})}, capture_output=True, text=True, timeout=10)`, and return `(result, record)`.
  - Fake `kubectl`: increment a global call counter, record all argv into `record/args-<n>.txt`, and for `get` use a separate `pv-count` file. With `FAKE_PV_MODE=none` or `other`, print nothing. With `once`, print `pv-llm` only on `pv-count == 1`. With `always`, always print `pv-llm`. The fake always exits 0 for `delete` and `get`.
  - Fake `sleep`: `#!/usr/bin/env bash` plus `exit 0`.
  - Fake `aws`: record argv into `record/args-<n>.txt`; for `ec2 describe-volumes`, `cat "${FAKE_AWS_JSON}"`; for `ec2 delete-volume`, exit 0.
  - Tests clean up because every fake is a short-lived subprocess under `tmp_path`; no background process or port is started.

**Definition of done:**
- [ ] `tests/test_litellm_storage.py`, test `test_litellm_down_deletes_namespace_even_when_absent`: proves spec behaviour 5. Run with fake `kubectl` mode `none`; assert exit 0 and first recorded call is exactly `["delete", "namespace", "llm", "--ignore-not-found", "--wait=true", "--timeout=600s"]`.
- [ ] `tests/test_litellm_storage.py`, test `test_litellm_down_waits_until_llm_pv_is_gone`: proves spec behaviour 6. Run with fake mode `once`; assert exit 0 and exactly two `kubectl get pv` calls were recorded.
- [ ] `tests/test_litellm_storage.py`, test `test_litellm_down_times_out_when_llm_pv_remains`: proves spec behaviour 7. Run with fake mode `always`; assert exit 1, stderr contains `Timed out after 300s`, and 31 `kubectl get pv` calls were recorded.
- [ ] `tests/test_litellm_storage.py`, test `test_litellm_down_ignores_pvs_for_other_namespaces`: proves spec behaviour 8. Run with fake mode `other`; assert exit 0, exactly one `kubectl get pv` call, and that call’s argv contains the jsonpath string selecting `claimRef.namespace=="llm"`.
- [ ] `tests/test_litellm_storage.py`, test `test_sweep_ebs_volumes_requests_cluster_tag_and_available_status`: proves spec behaviour 9. Run with `EKS_CLUSTER_NAME=test-cluster` and fake AWS returning `{"Volumes":[]}`; assert exit 0, first recorded call starts `["ec2", "describe-volumes", "--filters", ...]`, and argv contains `Name=tag:microservices-lab/cluster,Values=test-cluster` and `Name=status,Values=available`.
- [ ] `tests/test_litellm_storage.py`, test `test_sweep_ebs_volumes_deletes_each_matching_volume_and_prints_one_line`: proves spec behaviour 10. Fake AWS JSON has two `available` volumes with tag `microservices-lab/cluster=test-cluster`; assert exit 0, two `ec2 delete-volume --volume-id vol-...` calls, and stdout lines are exactly `Deleted EBS volume vol-1` and `Deleted EBS volume vol-2`.
- [ ] `tests/test_litellm_storage.py`, test `test_sweep_ebs_volumes_with_no_matches_is_success_without_deletes`: proves spec behaviour 11. Fake AWS JSON is `{"Volumes":[]}`; assert exit 0, zero delete calls, and empty stdout.
- [ ] `tests/test_litellm_storage.py`, test `test_sweep_ebs_volumes_ignores_untagged_or_non_available_volumes`: proves spec behaviour 12. Fake AWS JSON contains one `available` volume with no tag and one `in-use` volume with the cluster tag; assert exit 0, zero delete calls, empty stdout, and neither volume id appears in output.
- [ ] `tests/test_litellm_storage.py`, parametrized test `test_cleanup_scripts_pass_bash_syntax_check`: proves spec behaviour 15 for both `scripts/litellm-down.sh` and `scripts/sweep-ebs-volumes.sh`; run `subprocess.run(["bash", "-n", str(REPO_ROOT / script)], capture_output=True, text=True)` and assert return code 0.

**Verify:**
```bash
python -m pytest tests/test_litellm_storage.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Destroy workflow ordering
<!-- phase: 3 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_litellm_storage.py -->
<!-- frozen: terraform/kubernetes-cluster.tf, terraform/iam.tf, scripts/litellm-down.sh, scripts/sweep-ebs-volumes.sh, tests/test_cluster_autoscaler.py, tests/test_eks_cleanup.py, tests/test_litellm_gateway.py, tests/test_deploy_workflow.py -->

**Goal:** The `destroy` job runs LiteLLM cleanup and EBS sweeping at exactly the required positions, with `Diagnostics` still last.

**Changes:**
- `.github/workflows/deploy.yaml`: in the `destroy` job, immediately after the step named `Delete application resources (releases the LoadBalancer)`, insert:
  ```yaml
        - name: Delete LiteLLM (releases its volume and load balancer)
          run: bash ./scripts/litellm-down.sh || echo "No LiteLLM to delete."
  ```
  In the same `destroy` job, immediately after the step named `Terraform destroy` and before `Diagnostics`, insert:
  ```yaml
        - name: Sweep orphaned EBS volumes
          if: always()
          run: bash ./scripts/sweep-ebs-volumes.sh
  ```
  Use the existing indentation of sibling steps under `steps:`; do not reorder any other destroy step. `Diagnostics` remains the final step.
- `tests/test_litellm_storage.py`: add workflow helpers:
  - `def _workflow_text() -> str`: read `.github/workflows/deploy.yaml`.
  - `def _job_block(text: str, job: str) -> str`: split on `f"\n  {job}:\n"`, collect lines until a line starts with exactly two spaces and not four spaces.
  - `def _step_names(block: str) -> list[str]`: return `re.findall(r"^      - name: (.+)$", block, re.MULTILINE)`.
  - `def _step_block(block: str, name: str) -> str`: split on `f"      - name: {name}\n"` and stop before the next `"\n      - name:"`.
  Add `import re` to the module.

**Definition of done:**
- [ ] `tests/test_litellm_storage.py`, test `test_destroy_job_deletes_litellm_immediately_after_application_resources`: proves spec behaviour 13. Get the `destroy` job block, get `names = _step_names(block)`, assert the entry immediately after `Delete application resources (releases the LoadBalancer)` is `Delete LiteLLM (releases its volume and load balancer)`, and assert that step block contains the exact line `run: bash ./scripts/litellm-down.sh || echo "No LiteLLM to delete."`.
- [ ] `tests/test_litellm_storage.py`, test `test_destroy_job_sweeps_ebs_volumes_after_terraform_destroy_before_diagnostics`: proves spec behaviour 14. Assert the entry immediately after `Terraform destroy` is `Sweep orphaned EBS volumes`; assert `names.index("Sweep orphaned EBS volumes") < names.index("Diagnostics")`; assert `names[-1] == "Diagnostics"`; and assert the sweep step block contains `if: always()` and `scripts/sweep-ebs-volumes.sh`.
- [ ] `tests/test_litellm_storage.py` still contains all Phase 1 and Phase 2 tests, so the same file proves the full spec’s storage tests.

**Verify:**
```bash
python -m pytest tests/test_litellm_storage.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Inserting the LiteLLM step between existing destroy steps could break an adjacency pinned by `tests/test_eks_cleanup.py`. Phase 3’s ordering tests plus the final existing-suite run catch it; the plan inserts only after `Delete application resources` and before `Sweep orphaned Kubernetes Classic ELBs`, leaving the existing three pinned steps in order.
- The Bash timeout test could hang for 300 seconds if `sleep` is not faked. Phase 2’s helper puts a no-op `sleep` first on `PATH`, and `_run_script` uses `timeout=10`.
- The EBS sweep may delete or print non-matching volumes if it trusts only the AWS filter. Phase 2’s jq re-checks both `State == "available"` and the exact cluster tag, and the untagged/non-available test catches regressions.
- The EBS sweep depends on `jq` and the AWS CLI shape `{"Volumes":[...]}`. Phase 2’s fake JSON uses that real shape, so parsing failures are caught locally.
- Terraform text tests will not prove HCL syntax. The resources are small and exact; the final repository verification still runs the existing Terraform-related tests and whole suite.
- `scripts/litellm-down.sh` exits non-zero if `kubectl delete` fails. The destroy workflow intentionally tolerates that with `|| echo "No LiteLLM to delete."`, as required.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/018-litellm-console-piece-2-ebs-volumes/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/018-litellm-console-piece-2-ebs-volumes`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

