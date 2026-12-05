<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/resilient-eks.md#rules-for-every-piece,docs/resilient-eks.md#facts-the-plan-must-not-guess,docs/resilient-eks.md#done,docs/resilient-eks.md#piece-2@149e2c3 -->
# Intent: Resilient EKS piece 2: self-cleaning

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The team running the EKS setup/destroy workflow can be blocked by a cancelled or failed run that leaves a node group behind outside Terraform state; the next setup or destroy then fails or needs manual cleanup. When a run does fail, the summary does not explain whether the cluster or its node groups are unhealthy, so diagnosing it costs time and can leave billable resources running unnoticed.

## Outcome
Setup and destroy clean up after themselves. During setup, node groups that exist in AWS but are not in Terraform state and are in a failed or degraded state are removed; other unmanaged node groups stop the run with a clear instruction to import them. Destroy removes every node group on the cluster before Terraform teardown, and both setup and destroy add diagnostics to the run summary so failures show cluster/node group status and any idle-cost warning. These changes belong in the deployment workflow and `scripts/`.

## Done when
- Setup reconciles node groups outside Terraform state: `CREATE_FAILED`, `DEGRADED`, or `DELETE_FAILED` orphans are deleted and waited on, while any other orphan status fails with the `terraform import` hint; a missing cluster exits successfully.
- Destroy deletes all node groups on the cluster and waits for each to be gone, exiting successfully when the cluster is absent.
- Diagnostics produce Markdown cluster status, node-group status and health issues, and, when an `ACTIVE` cluster has no `ACTIVE` node group, the ~$0.10/hour billing warning and destroy instruction; diagnostics never fail.
- The deployment workflow runs reconciliation before Terraform plan, runs node-group deletion before Terraform setup in destroy, and appends diagnostics as the last step in both setup and destroy under the approved failure/cancelled condition.
- Tests in `tests/test_eks_cleanup.py` exercise each script with a fake `aws` and assert the workflow steps' positions and conditions; every new script passes `bash -n`.
- The existing tests still pass.

## Not in scope
- Changing the flixtube app, `kubernetes/`, the gco-dev workflows, or their scripts.
- Changing node type or region defaults, autoscaling, Fargate, or the Terraform state backend.
- Deleting anything Terraform state manages outside `terraform destroy`, or changing the gco dev sweep.
- Changing the deploy job beyond what this piece explicitly requires.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/resilient-eks.md#rules-for-every-piece`
- `docs/resilient-eks.md#facts-the-plan-must-not-guess`
- `docs/resilient-eks.md#done`
- `docs/resilient-eks.md#piece-2`

