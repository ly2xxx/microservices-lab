# Cost audit: usage before credits: status

Design: [`docs/cost-audit-credits.md`](../../docs/cost-audit-credits.md) · Base branch: `epic/cost-audit-credits` (one pull request into `main` at the end) · State: complete (awaiting the final pull request)

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: Usage before credits | microservices-lab | 028-cost-audit-credits-piece-1-usage | #211 | #216 | merged |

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

The piece is merged into `epic/cost-audit-credits`, and the `base:` line is removed. One pull request takes the epic
into `main`, for the owner to review and merge.

## Deviations and follow-ups

- Piece 1: `credit_summary` reuses `cost_rows` (one Cost Explorer call site); the README paragraphs were rewrapped so
  the tested phrases stay on one line. After the Ollama review (#217): the Node-based page tests fail on CI instead
  of skipping, and a section error with no message shows the exception's type. Checked by hand in Chromium against
  a fake Free plan account. Not testable here: the real account, and the script's `--filter file://` under Windows
  PowerShell.
