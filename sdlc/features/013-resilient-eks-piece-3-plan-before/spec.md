<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/resilient-eks.md#rules-for-every-piece,docs/resilient-eks.md#facts-the-plan-must-not-guess,docs/resilient-eks.md#done,docs/resilient-eks.md#piece-3@9e6ce6f -->
## Summary
A new non-environment `plan` job runs before `setup` for `aws-setup`, publishes the Terraform plan as artifact `tfplan`, and lists disruptive replacements in the run summary. The `setup` job then applies only that downloaded plan, Terraform is pinned to `1.10.5`, and the S3 backend enables `use_lockfile = true`.

## Behaviour
1. Given the workflow action is not `destroy`, when jobs are selected, then the `plan` job named `Plan cluster (Terraform)` is selected and has no `environment:` key.
2. Given the workflow action is `destroy`, when jobs are selected, then the `plan` job is skipped by `if: inputs.action != 'destroy'`.
3. Given the `plan` job, when its steps are read in order, then they are `Checkout`, `Configure AWS credentials`, `Set up Terraform`, `Terraform init`, `Terraform validate`, `Resolve node instance type`, `Preflight node instance type`, `Reconcile node groups outside state`, `Terraform plan`, the plan-summary step, the artifact-upload step, and `Diagnostics`.
4. Given the `plan` job’s `Terraform plan` step, when it runs, then it runs in `terraform/` and produces `terraform/tfplan` with `terraform plan -out=tfplan`.
5. Given the `plan` job succeeds, when the artifact-upload step runs, then `terraform/tfplan` is uploaded as artifact `tfplan`.
6. Given the `plan` job fails, when the `Diagnostics` step is evaluated, then it runs `bash ../scripts/eks-diagnostics.sh` under `if: failure()`.
7. Given the plan-summary step runs, when it writes the job summary, then the summary contains `### Terraform plan` followed by the full, untruncated output of `terraform show -no-color tfplan`.
8. Given `terraform show -json tfplan`, when a resource’s planned actions contain both `delete` and `create` in any order, then the summary contains one `**Will be replaced (disruptive):** <address>` line for that resource.
9. Given no resource’s planned actions contain both `delete` and `create`, when the replacement filter runs, then it emits no `**Will be replaced (disruptive):**` lines.
10. Given the plan JSON has no resource-change entries, when the replacement filter runs, then it emits no replacement lines and does not fail on the empty input.
11. Given the `setup` job, when read, then it keeps id `setup`, name `Setup cluster (Terraform)`, `environment: aws-setup`, and gains `needs: [plan]`.
12. Given the workflow job dependencies, when read, then `setup` needs `plan` and `deploy` needs `setup`, so the order is `plan` → `setup` → `deploy`.
13. Given the `setup` job, when its steps are read in order, then they are `Checkout`, `Configure AWS credentials`, `Set up Terraform`, `Terraform init`, the artifact-download step, `Terraform apply`, `Summary`, and `Diagnostics`.
14. Given the artifact-download step in `setup`, when it runs, then it downloads artifact `tfplan` into `terraform/` as `terraform/tfplan`.
15. Given the `setup` job, when `Terraform apply` runs, then it runs only `terraform apply -auto-approve tfplan` against the downloaded plan, and `setup` has no `terraform plan` step or command.
16. Given `.github/workflows/deploy.yaml`, when every `Set up Terraform` step is read, then each uses `hashicorp/setup-terraform@v3` with `terraform_version: 1.10.5`, and no other `terraform_version` value appears.
17. Given `terraform/backend.hcl`, when read, then it contains `use_lockfile = true` and still contains the existing `bucket`, `key`, `region`, and `encrypt` settings.
18. Given `tests/test_eks_plan_apply.py` runs with pytest, when it executes offline without AWS, network, secrets, or manual steps, then it asserts the `plan` → `setup` → `deploy` order and conditions, setup applying only the downloaded `tfplan`, the replacement filter against sample plan JSON, artifact names, Terraform version, and lockfile.
19. Given the existing test suite, when pytest runs, then the existing tests still pass.

## Interfaces

### `.github/workflows/deploy.yaml`
- Add job `plan`:
  - `name: Plan cluster (Terraform)`
  - `if: inputs.action != 'destroy'`
  - no `environment:` key
  - `defaults.run.working-directory: terraform`
  - steps in order: `Checkout`, `Configure AWS credentials`, `Set up Terraform`, `Terraform init`, `Terraform validate`, `Resolve node instance type`, `Preflight node instance type`, `Reconcile node groups outside state`, `Terraform plan`, plan-summary step, artifact-upload step, `Diagnostics`
  - `Set up Terraform`: `hashicorp/setup-terraform@v3` with `terraform_version: 1.10.5`
  - `Terraform init`: `terraform init -backend-config=backend.hcl`
  - `Terraform plan`: `terraform plan -out=tfplan`
  - artifact-upload step: upload `terraform/tfplan` as artifact `tfplan`
  - plan-summary step: write `### Terraform plan`, then the full `terraform show -no-color tfplan` output, then the replacement lines from `terraform show -json tfplan | jq`
  - `Diagnostics`: `run: bash ../scripts/eks-diagnostics.sh`, `if: failure()`
- Change job `setup`:
  - keep `name: Setup cluster (Terraform)`, `if: inputs.action != 'destroy'`, `timeout-minutes: 60`, `environment: aws-setup`
  - add `needs: [plan]`
  - steps in order: `Checkout`, `Configure AWS credentials`, `Set up Terraform`, `Terraform init`, artifact-download step, `Terraform apply`, `Summary`, `Diagnostics`
  - `Set up Terraform`: `hashicorp/setup-terraform@v3` with `terraform_version: 1.10.5`
  - `Terraform init`: `terraform init -backend-config=backend.hcl`
  - artifact-download step: download artifact `tfplan` into `terraform/`
  - `Terraform apply`: `terraform apply -auto-approve tfplan`
  - remove `Terraform validate`, `Resolve node instance type`, `Preflight node instance type`, `Reconcile node groups outside state`, and `Terraform plan` from `setup`
- Change job `destroy`:
  - `Set up Terraform` uses `terraform_version: 1.10.5`; all other destroy steps remain unchanged.
- Keep job dependencies `deploy: needs: [setup]` and `destroy: needs: [deploy]`.

### `terraform/backend.hcl`
- Add `use_lockfile = true`; keep `bucket`, `key`, `region`, and `encrypt` unchanged.

### `tests/test_eks_plan_apply.py`
- New pytest module. It contains offline assertions for the behaviour above; no production Python functions, parameters, or return types are added.

## Out of scope
- Changing the flixtube app, `kubernetes/`, the gco-dev workflows, or their scripts.
- Changing the node type or region defaults, autoscaling, Fargate, or the state backend type.
- Deleting anything Terraform state manages outside `terraform destroy`, or the gco dev sweep.
- Changing the `aws-setup` or `aws-destroy` approval environments, or adding an environment to `plan`.
- Changing any Terraform resources, variables, or existing scripts.
- Updating README or other documentation examples for Terraform version or locking.

## Open questions
- The approved design does not name the plan-summary step or the artifact-upload/download steps. Assumption: tests identify them by their `run`/`uses` content and artifact name `tfplan`, not by step name.
- The approved design does not give the Terraform plan JSON field path for “planned actions include both delete and create.” Assumption: the jq filter uses the standard `terraform show -json` plan shape (`resource_changes[].change.actions` and `.address`) and treats action order as irrelevant.
- The approved design says “Terraform is pinned to 1.10.5 everywhere.” Assumption: this means every `Set up Terraform` step in `.github/workflows/deploy.yaml` (plan, setup, destroy), not documentation or local examples.
