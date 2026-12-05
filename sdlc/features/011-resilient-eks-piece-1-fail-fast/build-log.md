# Build log: 011-resilient-eks-piece-1-fail-fast

## Phase 1: Preflight node type script

- Files: `scripts/preflight-node-type.sh`, `tests/test_eks_preflight.py`. PR #73.
- Verify: `python -m pytest tests/test_eks_preflight.py -v` → 7 passed.
- Deviations: the free-tier query adds `--output text`. Without it the AWS CLI's default JSON output prints `true`/`false`, so the script's `True` comparison would reject every type (the design's Facts listed the command without `--output text`). The success test also checks the call carries `--output text`. A header comment was added.

## Phase 2: Terraform node type validation and node-group timeouts

- Files: `terraform/variables.tf`, `terraform/kubernetes-cluster.tf`, `tests/test_eks_preflight.py`, `tests/test_gco_dev_platform.py`. PR #74.
- Verify: both commands → passed (74 tests across the two files).
- Checked with Terraform 1.9.8: `terraform fmt -check` and `terraform validate` pass; `terraform console` with `-var node_instance_type=BAD_type` fails with the validation message.
- Deviations: a comment above the `timeouts` block; a phase 1 test line was wrapped (E501).

## Phase 3: Workflow timeouts and setup preflight wiring

- Files: `.github/workflows/deploy.yaml`, `tests/test_eks_preflight.py`. PR #75.
- Verify: the three commands → passed; whole pytest suite 172 passed; full feature verification against `epic/resilient-eks` PASSED. The workflow parses as YAML.
- Checked with Terraform 1.9.8 (local backend): `echo 'var.node_instance_type' | terraform console` prints `"c7i-flex.large"`, which the step strips to `c7i-flex.large`.
- Deviations: added `test_resolve_node_instance_type_strips_console_quotes` (runs the step's stripping with bash); the step-order test also checks all four steps are in the `setup` job.
- Not testable here: the preflight against real AWS (it needs `ec2:DescribeSubnets`, `ec2:DescribeInstanceTypeOfferings` and `ec2:DescribeInstanceTypes`).
