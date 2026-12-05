<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/resilient-eks.md#rules-for-every-piece,docs/resilient-eks.md#facts-the-plan-must-not-guess,docs/resilient-eks.md#piece-1@d2fe84f -->
# Intent: Resilient EKS Piece 1: Fail Fast

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
People launching the EKS cluster through the deploy workflow cannot tell up front whether the selected node instance type is available in the default subnets or acceptable under the account's constraints. They discover the problem only after Terraform has started applying, and the long-running job may be killed before Terraform can fail or clean up. That costs time, produces confusing AWS errors, and leaves operators to recover manually.

## Outcome
An EKS launch that the account cannot make fails in seconds with the type and reason, before Terraform plans or applies. Terraform configuration rejects malformed node instance types and lets node-group operations fail cleanly within bounded timeouts instead of the workflow being killed. The change belongs in the preflight script under `scripts/`, the Terraform node variables and node group, and the setup/destroy parts of `deploy.yaml`.

## Done when
- The node instance type preflight fails fast with one clear `::error::` line naming the type and reason when the type is not offered in every default-subnet availability zone, or when free-tier-only is enabled and the type is not free-tier eligible; otherwise it prints one success decision line.
- Missing required inputs to the preflight fail with the standard exit 2 and `set <NAME>` message before any AWS work is attempted.
- Terraform variable validation rejects values that do not look like EC2 instance type names and accepts valid names.
- The EKS default node group has bounded create, update, and delete timeouts so Terraform fails cleanly instead of being killed.
- The setup and destroy jobs each have a 60-minute timeout, and setup resolves the node instance type and runs the preflight before Terraform plan.
- The new tests cover the preflight cases, Terraform validation, node-group timeouts, workflow step order and timeouts, and the corrected node instance type default expectation.
- The existing tests still pass.

## Not in scope
Changing the default node instance type or region, autoscaling, Fargate, a different Terraform state backend, deleting anything Terraform state manages outside `terraform destroy`, and the gco dev sweep. Also left out: changes to the flixtube app, `kubernetes/`, the gco-dev workflows or their scripts, the deploy job, and other resilient-EKS pieces beyond this fail-fast preflight and timeout work.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/resilient-eks.md#rules-for-every-piece`
- `docs/resilient-eks.md#facts-the-plan-must-not-guess`
- `docs/resilient-eks.md#piece-1`

