# Build log: 012-resilient-eks-piece-2-self-cleaning

## Phase 1: Reconcile unmanaged node groups

- Files: `scripts/reconcile-nodegroups.sh`, `tests/test_eks_cleanup.py`. PR #80.
- Verify: both commands → passed (10 in `tests/test_eks_cleanup.py`).
- Deviations: `delete-nodegroup` output goes to `/dev/null`, and a failed delete request (for example a group already `DELETING`) prints a line and still waits for `nodegroup-deleted` (added `test_reconcile_waits_even_when_the_delete_request_fails`). The required-env check is one loop; a header comment was added.

## Phase 2: Delete all node groups before destroy

- Files: `scripts/delete-nodegroups.sh`, `tests/test_eks_cleanup.py`. PR #81.
- Verify: both commands → passed (17).
- Deviations: the same `/dev/null` redirect and failed-request tolerance (added `test_delete_nodegroups_waits_even_when_the_delete_request_fails`); the order test compares the exact delete/wait sequence.

## Phase 3: Markdown diagnostics

- Files: `scripts/eks-diagnostics.sh`, `tests/test_eks_cleanup.py`. PR #82.
- Verify: both commands → passed (25).
- Deviations: prints `- none` when there are no node groups (or the list lookup fails, so the cost warning still appears for an ACTIVE cluster); the issues test uses the real Free-plan failure code and message.

## Phase 4: Wire scripts into the deployment workflow

- Files: `.github/workflows/deploy.yaml`, `tests/test_eks_cleanup.py`. PR #83.
- Verify: both commands → passed; whole pytest suite 208 passed; full feature verification against `epic/resilient-eks` PASSED. The workflow parses as YAML.
- Checked with Terraform 1.9.8: `terraform show -json` on an empty state prints `{"format_version":"1.0"}`, and the step's `jq` expression turns it into an empty `STATE_NODEGROUPS`.
- Deviations: added `test_state_nodegroups_jq_expression` (runs the jq expression on an empty and a populated state); the reconcile test also checks it comes after `Preflight node instance type`.
- Not testable here: the scripts against real EKS, and that `failure() || cancelled()` steps run when GitHub cancels a job at its timeout.
