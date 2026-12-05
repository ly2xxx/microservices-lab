<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/resilient-eks.md#rules-for-every-piece,docs/resilient-eks.md#facts-the-plan-must-not-guess,docs/resilient-eks.md#done,docs/resilient-eks.md#piece-2@f39f16a -->
## Summary
The setup and destroy jobs of the deployment workflow gain self-cleaning EKS node-group handling and run-summary diagnostics. Setup removes or rejects unmanaged node groups that are outside Terraform state, and destroy removes every node group before Terraform teardown. Operators get Markdown cluster/node-group health in the run summary, including an idle-cost warning.

## Behaviour

1. Given any new script (`reconcile-nodegroups.sh`, `delete-nodegroups.sh`, `eks-diagnostics.sh`) is run without `AWS_REGION` or without `EKS_CLUSTER_NAME`, when it starts, then it exits 2, writes `set <NAME>` to stderr for the missing variable, and invokes no `aws` command.

2. Given `scripts/reconcile-nodegroups.sh` runs and `aws eks describe-cluster` reports the cluster does not exist, when it finishes, then it exits 0 and prints a non-empty stdout line stating the cluster does not exist.

3. Given `STATE_NODEGROUPS` is empty and AWS lists a node group whose status is `CREATE_FAILED`, `DEGRADED`, or `DELETE_FAILED`, when `scripts/reconcile-nodegroups.sh` runs, then it deletes that node group, waits with `aws eks wait nodegroup-deleted`, prints `deleted <name> (<status>)`, and exits 0.

4. Given a node group name appears in `STATE_NODEGROUPS`, when `scripts/reconcile-nodegroups.sh` runs, then it does not delete or wait for that node group and exits 0.

5. Given an AWS node group name is not in `STATE_NODEGROUPS` and its status is not `CREATE_FAILED`, `DEGRADED`, or `DELETE_FAILED`, when `scripts/reconcile-nodegroups.sh` runs, then it exits 1, prints an `::error::` line saying the node group exists outside Terraform state and containing `terraform import aws_eks_node_group.default <cluster>:<name>`, and does not delete that node group.

6. Given `scripts/delete-nodegroups.sh` runs and the cluster does not exist, when it finishes, then it exits 0 and makes no delete-nodegroup or wait call.

7. Given the cluster exists and AWS lists node groups, when `scripts/delete-nodegroups.sh` runs, then for every listed node group it deletes the node group, waits for it to be gone, and exits 0.

8. Given the cluster exists and AWS lists no node groups, when `scripts/delete-nodegroups.sh` runs, then it exits 0 and makes no delete-nodegroup or wait call.

9. Given `scripts/eks-diagnostics.sh` runs with required env and the cluster does not exist, when it finishes, then it exits 0 and prints Markdown stating the cluster does not exist.

10. Given `scripts/eks-diagnostics.sh` runs with required env and the cluster exists, when it finishes, then it exits 0 and its Markdown output contains the cluster status, each node group’s name and status, and each health issue formatted as `code: message`.

11. Given diagnostics finds an `ACTIVE` cluster with no `ACTIVE` node group, when `scripts/eks-diagnostics.sh` finishes, then its Markdown output contains a warning that the cluster bills about `$0.10/hour` and a destroy instruction, and exits 0.

12. Given diagnostics finds an `ACTIVE` cluster with at least one `ACTIVE` node group, when `scripts/eks-diagnostics.sh` finishes, then its Markdown output does not contain the `$0.10/hour` idle-cost warning and exits 0.

13. Given any AWS lookup inside `scripts/eks-diagnostics.sh` fails after required env are present, when it finishes, then it exits 0.

14. Given `.github/workflows/deploy.yaml` is read, when the `setup` job is inspected, then a step named `Reconcile node groups outside state` exists before `Terraform plan`, sets `STATE_NODEGROUPS` using `terraform show -json | jq -r '[.values.root_module.resources[]? | select(.type == "aws_eks_node_group") | .values.node_group_name] | join(" ")'`, and runs `bash ../scripts/reconcile-nodegroups.sh`.

15. Given `.github/workflows/deploy.yaml` is read, when the `setup` job is inspected, then its last step is named `Diagnostics`, has `if: failure() || cancelled()`, runs `bash ../scripts/eks-diagnostics.sh`, and appends that output to `$GITHUB_STEP_SUMMARY`.

16. Given `.github/workflows/deploy.yaml` is read, when the `destroy` job is inspected, then a step named `Delete node groups (EKS refuses to delete a cluster that has them)` appears immediately before `Set up Terraform` and runs `bash ./scripts/delete-nodegroups.sh`.

17. Given `.github/workflows/deploy.yaml` is read, when the `destroy` job is inspected, then its last step is named `Diagnostics`, has `if: failure() || cancelled()`, runs `bash ./scripts/eks-diagnostics.sh`, and appends that output to `$GITHUB_STEP_SUMMARY`.

18. Given `.github/workflows/deploy.yaml` is read, when the `destroy` job is inspected, then the existing steps `Update kubeconfig for EKS (tolerate a missing cluster)`, `Delete gco dev instances (releases their load balancers)`, and `Delete application resources (releases the LoadBalancer)` remain in that order.

19. Given `tests/test_eks_cleanup.py` is run with pytest, when it executes, then it exercises each new script with a fake `aws` executable and asserts the workflow steps’ positions and conditions, without network access, secrets, or manual steps.

20. Given each new script, when `bash -n` is run on it, then it exits 0.

21. Given the existing test suite, when pytest runs, then the existing tests still pass.

## Interfaces

### New scripts

All new scripts are bash scripts in `scripts/`, use `set -euo pipefail`, take inputs from environment variables, fail with exit 2 and `set <NAME>` when a required variable is missing, print one line per decision, and never print credentials.

- `scripts/reconcile-nodegroups.sh`
  - Required env: `AWS_REGION: string`, `EKS_CLUSTER_NAME: string`.
  - Input env: `STATE_NODEGROUPS: string` — space-separated node group names Terraform state holds; empty/unset means no state-held names.
  - Exit status: `0` when the cluster is absent or all unmanaged deletable node groups are handled; `1` when an unmanaged node group has a status other than `CREATE_FAILED`, `DEGRADED`, or `DELETE_FAILED`; `2` when a required env var is missing.
  - Stdout: `deleted <name> (<status>)` for deleted orphans; an `::error::` line containing `terraform import aws_eks_node_group.default <cluster>:<name>` for an unmanaged non-deletable status.

- `scripts/delete-nodegroups.sh`
  - Required env: `AWS_REGION: string`, `EKS_CLUSTER_NAME: string`.
  - Exit status: `0` when the cluster is absent or every node group has been deleted and waited on; `2` when a required env var is missing.

- `scripts/eks-diagnostics.sh`
  - Required env: `AWS_REGION: string`, `EKS_CLUSTER_NAME: string`.
  - Exit status: `0` after required env are present, including when the cluster is absent or AWS lookups fail; `2` when a required env var is missing.
  - Stdout: Markdown containing cluster status or absence, node-group statuses, health issues as `code: message`, and the idle-cost warning with destroy instruction when applicable.

### `.github/workflows/deploy.yaml`

- `setup` job:
  - Add step `Reconcile node groups outside state` before `Terraform plan`; its run block sets `STATE_NODEGROUPS` from `terraform show -json | jq -r '[.values.root_module.resources[]? | select(.type == "aws_eks_node_group") | .values.node_group_name] | join(" ")'` and runs `bash ../scripts/reconcile-nodegroups.sh`.
  - Add last step `Diagnostics` with `if: failure() || cancelled()`, running `bash ../scripts/eks-diagnostics.sh` and appending stdout to `$GITHUB_STEP_SUMMARY`.

- `destroy` job:
  - Add step `Delete node groups (EKS refuses to delete a cluster that has them)` immediately before `Set up Terraform`, running `bash ./scripts/delete-nodegroups.sh`.
  - Add last step `Diagnostics` with `if: failure() || cancelled()`, running `bash ./scripts/eks-diagnostics.sh` and appending stdout to `$GITHUB_STEP_SUMMARY`.

### `tests/test_eks_cleanup.py`

Add a new pytest module at `tests/test_eks_cleanup.py`. The approved design does not specify Python function names or signatures; the module must exercise each new script with a fake `aws` executable and assert the workflow step positions and conditions, with every new script also covered by `bash -n`.

## Out of scope

- Changing the flixtube app, `kubernetes/`, the gco-dev workflows, or their scripts.
- Changing node type or region defaults, autoscaling, Fargate, or the Terraform state backend.
- Deleting anything Terraform state manages outside `terraform destroy`.
- Changing the gco dev sweep.
- Changing the `deploy` job beyond what this piece explicitly requires.
- Automatically importing unmanaged node groups; only the `terraform import` hint is produced.
- Terraform configuration changes for this piece.

## Open questions

- The exact missing-cluster stdout sentence and the exact destroy-instruction wording are not specified. Assumption: tests assert the required semantic content only, not an invented exact sentence.
- `STATE_NODEGROUPS` unset versus empty is not explicitly distinguished. Assumption: unset is treated as empty, because the design lists only `AWS_REGION` and `EKS_CLUSTER_NAME` as required.
- “Diagnostics never fails” conflicts with the global missing-required-env rule. Assumption: missing required env still exits 2 with `set <NAME>`; after required env are present, AWS or cluster-state failures still exit 0.
