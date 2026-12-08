# Cost audit: usage before credits: status

Design: [`docs/cost-audit-credits.md`](../../docs/cost-audit-credits.md) · Base branch: `epic/cost-audit-credits` (one pull request into `main` at the end) · State: building

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: Usage before credits | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user asked for: costs before credits (excluding Credit and Refund record types), a one-line summary of usage,
  credits applied and net, sub-cent amounts as `<$0.01` (no `$-0.00`), and `scripts/aws-cost-audit.ps1` kept
  matching. As before, the user merges only the final epic pull request.
- Made here: the summary covers the same 8-day window as the service table and also shows refunds when non-zero;
  one extra Cost Explorer request per run ($0.03 a run); no new IAM action; the script passes the filter through
  a temporary JSON file (`file://`), which avoids PowerShell's JSON quoting problems with the AWS CLI.

## Next

Piece 1: open its `sdlc` issue with the design lines.
