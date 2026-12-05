# Resilient EKS setup and destroy

A node instance type the AWS account couldn't launch (`t3.medium` on the Free plan) made the
Deploy workflow's setup job wait 40 minutes until GitHub killed Terraform mid-create; the
failed node group never reached Terraform state, so the next destroy failed with "Cluster has
nodegroups attached". This epic makes setup fail fast, makes setup and destroy clean up what a
broken run left behind, and shows the Terraform plan before anyone approves it. It is built in
3 pieces, one SDLC feature each, in order, all in `ly2xxx/microservices-lab`. Each piece builds on
the code the earlier ones merged: extend those files, never redesign them. Every piece merges
into `epic/resilient-eks`.

## Rules for every piece

- **Scope**: `.github/workflows/deploy.yaml` (the setup and destroy jobs; the deploy job only where
  a piece says), `terraform/`, and new scripts in `scripts/`. The flixtube app, `kubernetes/`,
  the gco-dev workflows and their scripts are not changed.
- **Scripts** are bash with `set -euo pipefail`, take their inputs from environment variables,
  fail with exit 2 and a `set <NAME>` message when a required one is missing, print one line
  per decision, and never print credentials. They call `aws` (and `terraform`/`jq` only where a
  piece says) and work in the AWS region `AWS_REGION` and cluster `EKS_CLUSTER_NAME`.
- **Setup steps run in `terraform/`** (the job's `defaults.run.working-directory`), so they call
  scripts as `bash ../scripts/<name>.sh`; destroy steps run at the repository root
  (`bash ./scripts/<name>.sh`) unless they set `working-directory: terraform`.
- **Approvals stay**: applying Terraform waits on `aws-setup`, destroying on `aws-destroy`.
- **Tests**: pytest under `tests/`, reading workflow and Terraform files as text like
  `tests/test_deploy_workflow.py`, and running scripts with `subprocess` and fake `aws` /
  `terraform` executables on `PATH` like `tests/test_gco_dev_platform.py`. No AWS, network or
  docker. `bash -n` every new script. Each phase's Verify runs its pytest files.
- **Never in scope**: changing the node type or region defaults, autoscaling, Fargate, a
  different state backend, deleting anything that Terraform state manages outside
  `terraform destroy`, and the gco dev sweep.

## Facts the plan must not guess

Read from the code on 2026-12-05. Use these exactly.

- `deploy.yaml` job ids: `setup` (name `Setup cluster (Terraform)`, `if: inputs.action !=
  'destroy'`, `timeout-minutes: 40`, `environment: aws-setup`, steps `Checkout`, `Configure
  AWS credentials`, `Set up Terraform` (`hashicorp/setup-terraform@v3`, `terraform_version:
  1.9.8`, `terraform_wrapper: false`), `Terraform init` (`terraform init
  -backend-config=backend.hcl`), `Terraform validate`, `Terraform plan` (`terraform plan
  -out=tfplan`), `Terraform apply` (`terraform apply -auto-approve tfplan`), `Summary`);
  `deploy` (`needs: [setup]`); `destroy` (`needs: [deploy]`, `timeout-minutes: 45`,
  `environment: aws-destroy`; steps in order: `Checkout`, `Configure AWS credentials`, `Resolve
  ECR registry`, `Update kubeconfig for EKS (tolerate a missing cluster)`, `Delete gco dev
  instances (releases their load balancers)`, `Delete application resources (releases the
  LoadBalancer)`, `Sweep orphaned Kubernetes Classic ELBs`, `Set up Terraform`, `Terraform
  init`, `Terraform destroy`). Workflow env has `AWS_REGION` and `EKS_CLUSTER_NAME`.
- Pinned by existing tests that must keep passing: the deploy job's steps
  (`tests/test_deploy_workflow.py`) and the three destroy steps from `Update kubeconfig for EKS
  (tolerate a missing cluster)` to `Delete application resources (releases the LoadBalancer)`
  in that order (`tests/test_gco_dev_sweep.py`).
- `terraform/variables.tf`: `node_instance_type` (string, default `"c7i-flex.large"`),
  `node_count` (number, default 1), `app_name` (default `"flixtube"`).
  `tests/test_gco_dev_platform.py::test_terraform_node_instance_type_and_count_variables`
  still expects `t3.medium` and fails on `main`; piece 1 fixes it.
- `terraform/kubernetes-cluster.tf`: `aws_eks_cluster.cluster`, `aws_eks_node_group.default`
  (`node_group_name = "default"`, `subnet_ids = data.aws_subnets.default_public.ids`, no
  `timeouts` block), `aws_eks_addon.vpc_cni`. Subnets: the default VPC's
  `default-for-az = true` subnets (`terraform/network.tf`).
- `terraform/backend.tf` is `backend "s3" {}`; `terraform/backend.hcl` sets `bucket`, `key`,
  `region`, `encrypt` and no lock. S3 native locking (`use_lockfile = true`) needs Terraform
  1.10 or later.
- AWS CLI shapes: `aws ec2 describe-instance-types --instance-types T --query
  'InstanceTypes[0].FreeTierEligible'` prints `True`/`False`; `aws ec2
  describe-instance-type-offerings --location-type availability-zone --filters
  Name=instance-type,Values=T --query 'InstanceTypeOfferings[].Location' --output text`;
  `aws ec2 describe-subnets --filters Name=default-for-az,Values=true --query
  'Subnets[].AvailabilityZone' --output text`; `FreeTierEligible` needs `--output text` to print
  `True`/`False` (JSON prints `true`/`false`); `aws eks list-nodegroups --cluster-name C
  --query nodegroups --output text`; `aws eks describe-nodegroup ... --query
  'nodegroup.status'` (`CREATING`, `ACTIVE`, `CREATE_FAILED`, `DEGRADED`, `DELETING`,
  `DELETE_FAILED`, `UPDATING`) and `nodegroup.health.issues` (list of `code`, `message`);
  `aws eks delete-nodegroup` and `aws eks wait nodegroup-deleted` take `--cluster-name` and
  `--nodegroup-name`. `aws eks describe-cluster` fails when the cluster doesn't exist.

## Done

- Piece 1 (#76): `scripts/preflight-node-type.sh` (env `AWS_REGION`, `NODE_INSTANCE_TYPE`,
  `FREE_TIER_ONLY`; uses `--output text` for `FreeTierEligible`, compared case-insensitively; fails
  when there are no default subnets). `node_instance_type` has a `validation` block; the node group
  has `timeouts` 15m/20m/15m. Setup job (`timeout-minutes: 60`) steps now: `Checkout`, `Configure
  AWS credentials`, `Set up Terraform`, `Terraform init`, `Terraform validate`, `Resolve node
  instance type`, `Preflight node instance type` (`env: FREE_TIER_ONLY`), `Terraform plan`,
  `Terraform apply`, `Summary`. Destroy job `timeout-minutes: 60`. Tests:
  `tests/test_eks_preflight.py` (helpers `read`, `job_block`, `step_block`, fake `aws`).
  Checked with Terraform 1.9.8: `fmt`, `validate`, and `terraform console` printing the quoted type.
- Piece 2 (#84, hardened in the record PR): `scripts/reconcile-nodegroups.sh`, `scripts/delete-nodegroups.sh`,
  `scripts/eks-diagnostics.sh`. All three treat only `ResourceNotFoundException` as "no cluster"
  (other `describe-cluster` errors fail reconcile/delete with `::error::`), read every line of
  `list-nodegroups --output text` and skip `None`; a failed delete request continues only when the
  group is `DELETING`. Diagnostics prints `- could not list node groups` (and no cost warning) when
  listing fails. Setup steps: … `Preflight node instance type`, `Reconcile node groups outside state`
  (`STATE_NODEGROUPS` from `terraform show -json | jq`), `Terraform plan`, `Terraform apply`,
  `Summary`, `Diagnostics` (`if: failure() || cancelled()`). Destroy: `Delete node groups (EKS
  refuses to delete a cluster that has them)` right before `Set up Terraform`, `Diagnostics` last.
  Tests: `tests/test_eks_cleanup.py` (fake `aws` with `FAKE_*` variables, `job_block`, `step_names`,
  `step_block`).
- Piece 3 (#92): job `plan` (`Plan cluster (Terraform)`, no environment, `runs-on: ubuntu-latest`,
  `timeout-minutes: 30`): checkout, credentials, Terraform 1.10.5, init, validate, resolve node type,
  preflight, reconcile, `terraform plan -out=tfplan`, `Publish plan summary` (`### Terraform plan`
  plus `**Will be replaced (disruptive):** <address>` lines), `Upload plan artifact` (`tfplan` with
  `terraform/tfplan` and `terraform/.terraform.lock.hcl`), Diagnostics. `setup` (`needs: [plan]`,
  `aws-setup`): checkout, credentials, Terraform, `Download plan artifact` (before init, for the lock
  file), init, `terraform apply -auto-approve tfplan`, Summary, Diagnostics. `backend.hcl` has
  `use_lockfile = true`. Tests: `tests/test_eks_plan_apply.py`. Checked with Terraform 1.10.5.

## Piece 1: Fail fast before apply

A launch the account can't make fails in seconds with the reason, and Terraform always fails
cleanly instead of being killed.

- `scripts/preflight-node-type.sh`: requires `AWS_REGION`, `NODE_INSTANCE_TYPE`; `FREE_TIER_ONLY`
  defaults to `true`. Fails (exit 1, one `::error::` line naming the type and the reason) when the
  type isn't offered in every availability zone of the default subnets (names the missing ones),
  or when `FREE_TIER_ONLY=true` and `FreeTierEligible` isn't `True`. Otherwise prints one line
  saying the type is offered and (when checked) free-tier eligible.
- `terraform/variables.tf`: `node_instance_type` gets a `validation` block: the value matches
  `^[a-z][a-z0-9-]*\.[a-z0-9]+$` (an EC2 instance type name).
- `terraform/kubernetes-cluster.tf`: `aws_eks_node_group.default` gets `timeouts { create =
  "15m", update = "20m", delete = "15m" }`.
- `deploy.yaml` setup job: `timeout-minutes: 60`; after `Terraform validate`, a step `Resolve
  node instance type` writes `NODE_INSTANCE_TYPE` to `GITHUB_ENV` from `echo
  'var.node_instance_type' | terraform console` (quotes stripped), then `Preflight node instance
  type` runs `bash ../scripts/preflight-node-type.sh` with `FREE_TIER_ONLY: ${{
  vars.FREE_TIER_ONLY || 'true' }}`, both before `Terraform plan`. Destroy job:
  `timeout-minutes: 60`.
- Tests `tests/test_eks_preflight.py`: the script with a fake `aws` (offered and eligible; not
  eligible; eligible check skipped with `FREE_TIER_ONLY=false`; missing in one zone; missing env),
  the validation block and its regex against good and bad names, the timeouts block, and the
  workflow steps' order and timeouts. Update
  `test_terraform_node_instance_type_and_count_variables` to expect `"c7i-flex.large"`.

## Piece 2: Setup and destroy clean up after themselves

A failed node group left by a cancelled run no longer blocks the next setup or destroy, and a
failed run says why in its summary.

- `scripts/reconcile-nodegroups.sh`: requires `AWS_REGION`, `EKS_CLUSTER_NAME`;
  `STATE_NODEGROUPS` (space-separated node group names Terraform state holds, may be empty).
  Exits 0 with a line when the cluster doesn't exist. For each node group in AWS but not in
  `STATE_NODEGROUPS`: status `CREATE_FAILED`, `DEGRADED` or `DELETE_FAILED` → delete it, wait
  for `nodegroup-deleted`, print `deleted <name> (<status>)`; any other status → exit 1 with
  `::error::` saying it exists outside Terraform state and giving the `terraform import
  aws_eks_node_group.default <cluster>:<name>` command.
- `scripts/delete-nodegroups.sh`: requires `AWS_REGION`, `EKS_CLUSTER_NAME`; exits 0 when the
  cluster doesn't exist; deletes every node group on the cluster and waits for each to be gone.
- `scripts/eks-diagnostics.sh`: requires `AWS_REGION`, `EKS_CLUSTER_NAME`; prints Markdown: the
  cluster status (or that it doesn't exist), each node group's status and health issues
  (`code: message`), and, when the cluster is `ACTIVE` with no `ACTIVE` node group, a warning
  that it bills about $0.10/hour and how to run destroy. Never fails (exit 0).
- `deploy.yaml` setup job, before `Terraform plan`: `Reconcile node groups outside state` sets
  `STATE_NODEGROUPS` from `terraform show -json | jq -r '[.values.root_module.resources[]? |
  select(.type == "aws_eks_node_group") | .values.node_group_name] | join(" ")'` and runs the
  reconcile script. Last step `Diagnostics` with `if: failure() || cancelled()` appends the
  diagnostics script's output to `$GITHUB_STEP_SUMMARY`.
- Destroy job: `Delete node groups (EKS refuses to delete a cluster that has them)` right before
  `Set up Terraform`, running `bash ./scripts/delete-nodegroups.sh`; and `Diagnostics` (same as
  setup) as the last step.
- Tests `tests/test_eks_cleanup.py`: each script with a fake `aws` (orphan CREATE_FAILED deleted;
  orphan ACTIVE fails with the import hint; group in state left alone; missing cluster; delete
  all; diagnostics output and the cost warning), and the workflow steps' positions and
  conditions.

## Piece 3: Plan before approval

The person approving `aws-setup` can read the Terraform plan, with replacements called out,
before approving; and two Terraform runs can't write the state at once.

- `deploy.yaml`: new job `plan` (name `Plan cluster (Terraform)`, `if: inputs.action !=
  'destroy'`, no environment, working directory `terraform`): checkout, credentials, Terraform,
  init, validate, the piece 1 and piece 2 steps that come before the plan, `terraform plan
  -out=tfplan`, a step writing `terraform show -no-color tfplan` to the summary under `### Terraform
  plan` and, for every resource whose actions include both `delete` and `create` (`terraform
  show -json tfplan | jq`), a `**Will be replaced (disruptive):** <address>` line; upload
  `terraform/tfplan` as artifact `tfplan`; Diagnostics on failure.
- Job `setup` keeps its id and name, gains `needs: [plan]`, keeps `environment: aws-setup`, and
  runs checkout, credentials, Terraform, init, download artifact `tfplan` into `terraform/`,
  `terraform apply -auto-approve tfplan`, `Summary`, Diagnostics. It no longer plans.
- `terraform_version: 1.10.5` everywhere; `terraform/backend.hcl` adds `use_lockfile = true`.
- Tests `tests/test_eks_plan_apply.py`: job order and conditions (`plan` → `setup` → `deploy`),
  setup applies only the downloaded plan, the summary step's replacement filter (run `jq` on a
  sample plan JSON), the artifact names, version and lockfile.
