# Resilient EKS setup and destroy: status

Design: [`docs/resilient-eks.md`](../../docs/resilient-eks.md) · Base branch: `epic/resilient-eks` (one pull request into `main` at the end) · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Fail fast before apply | 011-resilient-eks-piece-1-fail-fast | #72 | #76 | merged |
| 2: Setup and destroy clean up after themselves | 012-resilient-eks-piece-2-self-cleaning | #78 | #84 | merged |
| 3: Plan before approval | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Next

Start piece 3.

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
