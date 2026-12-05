# Resilient EKS setup and destroy: status

Design: [`docs/resilient-eks.md`](../../docs/resilient-eks.md) · Base branch: `epic/resilient-eks` (one pull request into `main` at the end) · State: complete

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Fail fast before apply | 011-resilient-eks-piece-1-fail-fast | #72 | #76 | merged |
| 2: Setup and destroy clean up after themselves | 012-resilient-eks-piece-2-self-cleaning | #78 | #84 | merged |
| 3: Plan before approval | 013-resilient-eks-piece-3-plan-before | #86, #88 | #92 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Next

Epic complete. Every piece is merged into `epic/resilient-eks`; one pull request into `main` is left
for review (it also removes the pipeline's `base:` line again).

## Closing checklist (what the pipeline's checks couldn't do)

1. Before the first run: the leftover `default` node group from the t3.medium failure (and the
   ACTIVE cluster) are from before this epic. Delete the node group by hand once, or let the new
   destroy job do it: it now deletes every node group before `terraform destroy`.
2. Merging into `main` pushes, so the workflow runs: `plan` runs without approval (credentials,
   preflight, reconcile, plan in the summary), then `setup` waits on `aws-setup`. Read the plan
   summary before approving; check that it lists no unexpected replacements.
3. First real run proves what static tests can't: the preflight's three EC2 calls (the IAM user
   needs `ec2:DescribeSubnets`, `ec2:DescribeInstanceTypeOfferings`, `ec2:DescribeInstanceTypes`),
   the saved-plan apply with the uploaded lock file, and the S3 `.tflock` object (S3 permissions
   on `<key>.tflock`).
4. Optional: set repository variable `FREE_TIER_ONLY=false` after upgrading to a paid AWS plan.
5. One cancelled run to confirm: GitHub runs `failure() || cancelled()` steps when it cancels a job
   at its timeout, so Diagnostics should appear in the summary.
6. Not done here: `actionlint` on the reshaped workflow (downloading it wasn't permitted in this
   session); the workflow parses as YAML and its structure is tested.

## Deviations and follow-ups

- Piece 1: the free-tier query adds `--output text` (JSON output prints `true`, which the plan's
  `True` check would reject). After the review (#77): the comparison is case-insensitive, no
  default subnets is an error, and several missing zones print as `A, C`. Not testable here: the
  preflight against real AWS (needs `ec2:DescribeSubnets`, `ec2:DescribeInstanceTypeOfferings`,
  `ec2:DescribeInstanceTypes`).
- Piece 2: built as planned with two additions (delete output to `/dev/null`; jq expression tested on
  an empty and a populated state, checked against Terraform 1.9.8's `show -json`). The Ollama review
  found real gaps, fixed in the record PR: multi-line `list-nodegroups` output, non-"not found"
  cluster errors treated as absence, a false cost warning when listing failed, and swallowed
  delete failures. Not testable here: the scripts against real EKS, and that `cancelled()` steps run
  when GitHub cancels a job at its timeout.
- Piece 3: re-planned (#88) after the first run was cancelled; main's gco dev fixes (f2773bf `cp -r`,
  3d982e9 summary) were merged into the epic first (#87) with their two tests. Deviations: the plan
  job got `runs-on`/`timeout-minutes`; Diagnostics keeps piece 2's form (summary, `failure() ||
  cancelled()`); the artifact carries the lock file (`include-hidden-files`), downloaded before
  `terraform init`. The review called the last two spec violations; they are deliberate (the plan's
  version would drop Diagnostics output and could apply a plan with different provider versions).
  Two tests were renamed after the steps moved to the plan job.
