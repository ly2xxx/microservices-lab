<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/cost-audit-today.md#rules-for-every-piece,docs/cost-audit-today.md#facts-the-plan-must-not-guess,docs/cost-audit-today.md#piece-1@b43d75d -->
# Intent: Cost audit — today so far

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem

People using the pod inspector's AWS cost audit can see daily usage by service through today, but the usage-type table stops at yesterday, so today's accruing spend is invisible and they must wait or use another tool. Dates are also easy to misread because Cost Explorer's end date is exclusive and days without rows disappear, making a lack of data look like a lack of spend.

## Outcome

The pod inspector's AWS cost audit shows today so far alongside yesterday by usage type, and every cost table uses inclusive dates: one column per day in its window, an em dash for a day without an amount, and an explicit "so far" label for today. The report carries the audit date and each cost section's day list, the PowerShell reference script makes the same yesterday-and-today call, and both READMEs explain the side-by-side table and that today fills in as Cost Explorer updates. A run still makes exactly 3 Cost Explorer requests ($0.03) and needs no new IAM action.

## Done when

- The usage-type table shows yesterday and today side by side under the heading "By usage type: yesterday and today so far", with today labelled "so far" and rows sorted by yesterday's amount then today's.
- Both cost tables show one column per day in their section, including days without data as "-", and their period text is inclusive, ending with "(today so far)" when the last day is today; service rows are sorted by total. When a cost table has no row for today, it shows the muted note "No data for today yet: Cost Explorer updates a few times a day."
- The audit report includes the audit's today date and the day list for both cost sections, the usage-type request covers yesterday and today, and a run still makes 3 Cost Explorer requests with no new IAM action.
- The PowerShell reference script's `[2]` call covers yesterday and today, both READMEs document the side-by-side table, inclusive dates, and today filling in as Cost Explorer updates, and the new and updated tests for these behaviours pass.
- The existing tests still pass.

## Not in scope

- Hourly granularity, forecasts, a date picker for other days, and charts.
- Any extra Cost Explorer request or new IAM action; the audit stays at 3 requests per run.
- New dependencies or UI libraries; the existing standard-library-only pattern stays.

## Open questions

- Whether "today so far" belongs only to the usage-type view or to every cost table. Assumption: the service table keeps its 9-day window through today and the usage-type table becomes yesterday-and-today; both label today "so far" and show "-" for missing days.
- Whether the PowerShell reference script and READMEs are part of this piece. Assumption: yes, they stay in step with the pod inspector and are updated in the same change.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/cost-audit-today.md#rules-for-every-piece`
- `docs/cost-audit-today.md#facts-the-plan-must-not-guess`
- `docs/cost-audit-today.md#piece-1`

