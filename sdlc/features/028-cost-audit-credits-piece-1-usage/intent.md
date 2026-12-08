<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/cost-audit-credits.md#rules-for-every-piece,docs/cost-audit-credits.md#facts-the-plan-must-not-guess,docs/cost-audit-credits.md#piece-1@d9f9b1d -->
# Intent: Cost Audit Credits: Usage Before Credits

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators using the pod inspector’s AWS cost audit currently see Cost Explorer totals that mix usage with credits and refunds, so a service’s apparent cost can be lower than what it actually used and the reason is not visible. This hides what drove spend versus what was offset. The audit should show usage before credits and state separately how much credits and refunds covered.

## Outcome
The pod-inspector cost audit shows usage before credits in its daily service and usage-type costs, with a summary that reports usage, credits, refunds and net for the same window as the service costs. The page and both READMEs state the three-request ($0.03) cost per run, and the PowerShell reference script shows the same before-credit and summary data, all without adding an IAM action. A failing summary stays local and leaves the cost tables available.

## Done when
- The daily service and usage-type cost tables exclude credit and refund records, so the amounts shown are usage before credits.
- The audit report includes a credit summary for the service-cost window with usage (all non-credit/non-refund amounts), credits, refunds and net, each rounded to four places, plus its own error; on failure those four numbers are `0.0` and the cost tables still render.
- The page shows the credit summary above the service table as `Usage $U · credits -$C · refunds -$R · you pay $N` (refunds only when non-zero), formats money as `$0.00` for exact zero, `<$0.01` for small non-zero values, and `-$1.23` for negatives without ever producing `$-`, renames the service heading to “Daily usage by service before credits, USD”, and notes that a run makes 3 Cost Explorer requests ($0.03).
- The PowerShell audit script reports service and usage-type costs before credits, adds the usage/credits/refunds report, and keeps its CRLF line endings and two header lines.
- The READMEs say costs are before credits, describe the summary line, and say a run makes 3 Cost Explorer requests; tests cover the filters, grouping, summary rounding, local error, page text, and the script commands.
- The existing tests still pass.

## Not in scope
Forecasts, budgets, charts, amortized or net-amortized metrics, filters other than the approved credit/refund exclusion, Terraform changes, and new IAM actions.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/cost-audit-credits.md#rules-for-every-piece`
- `docs/cost-audit-credits.md#facts-the-plan-must-not-guess`
- `docs/cost-audit-credits.md#piece-1`

