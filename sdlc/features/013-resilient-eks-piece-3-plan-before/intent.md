<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/resilient-eks.md#rules-for-every-piece,docs/resilient-eks.md#facts-the-plan-must-not-guess,docs/resilient-eks.md#done,docs/resilient-eks.md#piece-3@68816b6 -->
# Intent: Resilient EKS piece 3: plan before approval

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The person approving `aws-setup` currently cannot see the Terraform plan before approving, so they must approve infrastructure changes blind and may miss a disruptive replacement. Terraform state also has no lock, so two Terraform runs can write it at the same time and risk lost or conflicting state updates.

## Outcome
The person approving `aws-setup` can read the Terraform plan, with every replacement called out, before approving, and the approved setup applies exactly that reviewed plan. Terraform state writes are mutually exclusive, so concurrent runs cannot write the state at once. The changes belong in `.github/workflows/deploy.yaml` and `terraform/backend.hcl`.

## Done when
- The workflow has a `plan` job named `Plan cluster (Terraform)` that runs before `setup` and only when the action is not `destroy`, has no environment, publishes the planned file as artifact `tfplan`, and reports diagnostics on failure.
- The `setup` job keeps its id and name and `environment: aws-setup`, requires `plan`, applies only the downloaded `tfplan`, and no longer plans.
- The plan summary contains the full `terraform show -no-color tfplan` output under `### Terraform plan` and a `**Will be replaced (disruptive):** <address>` line for every resource whose planned actions include both delete and create.
- Terraform is pinned to 1.10.5 everywhere and `terraform/backend.hcl` sets `use_lockfile = true`.
- `tests/test_eks_plan_apply.py` verifies the job order and conditions (`plan` → `setup` → `deploy`), setup applying only the downloaded plan, the replacement filter on sample plan JSON, artifact names, version and lockfile.
- The existing tests still pass.

## Not in scope
- Changes to the flixtube app, `kubernetes/`, or the gco-dev workflows and their scripts.
- Changing the node type or region defaults, autoscaling, Fargate, or a different state backend.
- Deleting anything that Terraform state manages outside `terraform destroy`, or the gco dev sweep.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/resilient-eks.md#rules-for-every-piece`
- `docs/resilient-eks.md#facts-the-plan-must-not-guess`
- `docs/resilient-eks.md#done`
- `docs/resilient-eks.md#piece-3`

