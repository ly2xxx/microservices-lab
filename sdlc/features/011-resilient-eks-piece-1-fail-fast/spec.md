<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/resilient-eks.md#rules-for-every-piece,docs/resilient-eks.md#facts-the-plan-must-not-guess,docs/resilient-eks.md#piece-1@04dcc8c -->
## Summary
Add a fast node-instance-type preflight to the EKS setup path and bound Terraform/workflow execution so unsupported or ineligible node types fail in seconds before plan/apply. Operators get one clear error naming the type and reason, while node-group and setup/destroy operations fail cleanly within timeouts.

## Behaviour
1. Given `AWS_REGION` is unset, when `bash scripts/preflight-node-type.sh` runs, then it exits 2, writes a `set AWS_REGION` message to standard error, and makes no `aws` invocation.
2. Given `NODE_INSTANCE_TYPE` is unset, when `bash scripts/preflight-node-type.sh` runs, then it exits 2, writes a `set NODE_INSTANCE_TYPE` message to standard error, and makes no `aws` invocation.
3. Given the default-subnet availability zones are `A` and `B`, `NODE_INSTANCE_TYPE` is offered in both, `FREE_TIER_ONLY` is unset or `true`, and `FreeTierEligible` is `True`, when the preflight runs, then it exits 0 and writes exactly one standard-output line naming the type and saying it is offered and free-tier eligible.
4. Given the type is offered in every default-subnet availability zone and `FREE_TIER_ONLY=false`, when the preflight runs, then it exits 0, does not query `FreeTierEligible`, and writes exactly one standard-output line saying the type is offered.
5. Given the type is offered in every default-subnet availability zone, `FREE_TIER_ONLY` is unset or `true`, and `FreeTierEligible` is not `True`, when the preflight runs, then it exits 1 and emits exactly one `::error::` line naming the type and the free-tier eligibility reason.
6. Given the type is not offered in one or more default-subnet availability zones, when the preflight runs, then it exits 1 and emits exactly one `::error::` line naming the type and every missing availability zone.
7. Given `scripts/preflight-node-type.sh`, when `bash -n scripts/preflight-node-type.sh` runs, then it exits 0.
8. Given the `node_instance_type` validation regex is evaluated against invalid values such as `C7i-flex.large`, `t3`, `t3.medium.extra`, and `t3_medium`, when validation is applied, then each value is rejected.
9. Given the `node_instance_type` validation regex is evaluated against valid values such as `t3.medium`, `c7i-flex.large`, and `m7g.xlarge`, when validation is applied, then each value is accepted.
10. Given `terraform/kubernetes-cluster.tf`, when `aws_eks_node_group.default` is inspected, then it has a `timeouts` block with `create = "15m"`, `update = "20m"`, and `delete = "15m"`.
11. Given `.github/workflows/deploy.yaml`, when the `setup` job is inspected, then its `timeout-minutes` is `60`.
12. Given `.github/workflows/deploy.yaml`, when the `destroy` job is inspected, then its `timeout-minutes` is `60`.
13. Given the `setup` job steps, when their order is read, then `Terraform validate` appears before `Resolve node instance type`, `Resolve node instance type` appears before `Preflight node instance type`, and both appear before `Terraform plan`.
14. Given the `Resolve node instance type` step, when its run text is inspected, then it writes `NODE_INSTANCE_TYPE` to `GITHUB_ENV` from `echo 'var.node_instance_type' | terraform console` with surrounding quotes stripped.
15. Given the `Preflight node instance type` step, when it is inspected, then its run text is `bash ../scripts/preflight-node-type.sh` and its `FREE_TIER_ONLY` environment value is `${{ vars.FREE_TIER_ONLY || 'true' }}`.
16. Given `tests/test_eks_preflight.py`, when pytest runs, then it proves the preflight success path, the not-free-tier-eligible path, the skipped eligibility check, the missing-in-one-zone path, and the missing-environment-variable path.
17. Given `tests/test_eks_preflight.py`, when pytest runs, then it proves the Terraform validation regex against good and bad names, the node-group timeouts block, and the workflow steps’ order and timeouts.
18. Given `tests/test_gco_dev_platform.py::test_terraform_node_instance_type_and_count_variables`, when pytest runs, then it expects `default = "c7i-flex.large"` and passes.
19. Given the existing test suite, when pytest runs without AWS, network, secrets, or manual steps, then all existing tests still pass.

## Interfaces
**`.github/workflows/deploy.yaml`**
- Job `setup`: change `timeout-minutes` from `40` to `60`.
- Add step `Resolve node instance type` after `Terraform validate` and before `Terraform plan`; it writes `NODE_INSTANCE_TYPE=<value>` to `$GITHUB_ENV`, where `<value>` is the output of `echo 'var.node_instance_type' | terraform console` with surrounding quotes stripped.
- Add step `Preflight node instance type` after `Resolve node instance type` and before `Terraform plan`; `run: bash ../scripts/preflight-node-type.sh`; `env.FREE_TIER_ONLY: ${{ vars.FREE_TIER_ONLY || 'true' }}`; it inherits `AWS_REGION` from workflow env and `NODE_INSTANCE_TYPE` from `$GITHUB_ENV`.
- Job `destroy`: change `timeout-minutes` from `45` to `60`.

**`scripts/preflight-node-type.sh` (new)**
- Bash script with `set -euo pipefail`.
- Environment inputs: `AWS_REGION` (required string), `NODE_INSTANCE_TYPE` (required string), `FREE_TIER_ONLY` (optional string, default `true`).
- Exit/output contract:
  - missing required input: exit 2; standard error contains `set <NAME>` for the missing variable; no AWS call.
  - unsupported type: exit 1; exactly one `::error::` line naming the type and reason, including every missing default-subnet availability zone or the free-tier ineligibility reason.
  - supported type: exit 0; exactly one standard-output success line naming the type and stating it is offered and, when checked, free-tier eligible.
- AWS reads:
  - `aws ec2 describe-subnets --filters Name=default-for-az,Values=true --query 'Subnets[].AvailabilityZone' --output text`
  - `aws ec2 describe-instance-type-offerings --location-type availability-zone --filters Name=instance-type,Values=T --query 'InstanceTypeOfferings[].Location' --output text`
  - `aws ec2 describe-instance-types --instance-types T --query 'InstanceTypes[0].FreeTierEligible'` only when the free-tier check is enabled.

**`terraform/variables.tf`**
- Existing `variable "node_instance_type"`: add a `validation` block whose condition applies the regular expression `^[a-z][a-z0-9-]*\.[a-z0-9]+$` to `var.node_instance_type`; the block’s `error_message` is a human-readable string.

**`terraform/kubernetes-cluster.tf`**
- Existing `resource "aws_eks_node_group" "default"`: add `timeouts { create = "15m", update = "20m", delete = "15m" }`.

**Tests**
- New file `tests/test_eks_preflight.py`: pytest coverage for the preflight script with a fake `aws`, Terraform validation regex good/bad names, the node-group timeouts block, workflow step order, workflow timeouts, and the new script’s `bash -n` check.
- Existing `tests/test_gco_dev_platform.py::test_terraform_node_instance_type_and_count_variables`: update the expected default to `"c7i-flex.large"`.

## Out of scope
- Changing the default node instance type or region.
- Autoscaling, Fargate, or a different Terraform state backend.
- Deleting anything Terraform state manages outside `terraform destroy`.
- The gco dev sweep.
- Changes to the flixtube app, `kubernetes/`, the gco-dev workflows or their scripts, and the deploy job.
- Other resilient-EKS pieces beyond this fail-fast preflight and timeout work.
- Changing the `aws-setup` / `aws-destroy` approval gates.

## Open questions
None.
