<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/cost-audit-credits.md#rules-for-every-piece,docs/cost-audit-credits.md#facts-the-plan-must-not-guess,docs/cost-audit-credits.md#piece-1@a66a9f8 -->
## Summary
The pod inspector’s AWS cost audit will show service and usage-type costs before credits, and add a credit summary that reports usage, credits, refunds and net for the service-cost window. The page, both READMEs and the PowerShell reference script will expose the same before-credit view and the 3-request ($0.03) run cost, without a new IAM action or Terraform change.

## Behaviour
1. Given `cost_rows(client, group_by, start, end)` is called without a filter, when it sends the Cost Explorer request, then the JSON body has no `Filter` key and keeps the existing `TimePeriod`, `Granularity`, `Metrics` and `GroupBy` fields.
2. Given `cost_rows(client, group_by, start, end, USAGE_ONLY)` is called, when it sends the Cost Explorer request, then the body contains `"Filter": {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}`.
3. Given a filtered `cost_rows` call whose first Cost Explorer answer has a `NextPageToken`, when it requests the next page, then the next body contains the same `Filter` and that `NextPageToken`.
4. Given a Cost Explorer answer whose groups have only zero amounts or no groups, when `cost_rows` returns, then it returns an empty list and does not raise.
5. Given `run_audit` builds `cost_by_service` and `cost_by_usage_type`, when their Cost Explorer requests are inspected, then each contains `USAGE_ONLY` as `Filter`.
6. Given `credit_summary(client, start, end)` runs, when it sends its Cost Explorer request, then the body has no `Filter` and `GroupBy` is `[{"Type": "DIMENSION", "Key": "RECORD_TYPE"}]`.
7. Given a summary Cost Explorer answer with `Usage` `1.23456`, `Credit` `-0.3`, `Refund` `-0.2` and `Tax` `0.5`, when `credit_summary` returns, then it is `{"usage": 1.7346, "credits": -0.3, "refunds": -0.2, "net": 1.2346}`.
8. Given a summary Cost Explorer answer with no `Credit` or `Refund` group, when `credit_summary` returns, then `credits` and `refunds` are `0.0` and `usage` and `net` are the sums of the other amounts rounded to four places.
9. Given `run_audit` succeeds, when its report is returned, then it has a `credit_summary` key whose `start` and `end` equal `cost_by_service.start` and `cost_by_service.end`, whose `error` is `None`, and whose four numbers are floats.
10. Given the credit summary query raises, when `run_audit` returns, then `credit_summary.error` is the exception message, its `usage`, `credits`, `refunds` and `net` are `0.0`, and `cost_by_service` and `cost_by_usage_type` still have their rows and `error` values.
11. Given `money(0)`, when called, then it returns `$0.00`.
12. Given a value where `0 < abs(value) < 0.005`, when `money(value)` is called, then it returns `<$0.01`.
13. Given `money(-1.23)`, when called, then it returns `-$1.23`.
14. Given `money(1.23)`, when called, then it returns `$1.23`.
15. Given any numeric value, when `money(value)` is called, then the returned string does not contain `$-`.
16. Given `credit_summary` is `{"usage": 10.0, "credits": -2.0, "refunds": -1.0, "net": 7.0, "error": null}`, when `renderAudit(report)` runs, then `#audit-credit-summary` textContent is `Usage $10.00 · credits -$2.00 · refunds -$1.00 · you pay $7.00`.
17. Given `credit_summary` has `refunds` `0.0`, when `renderAudit(report)` runs, then `#audit-credit-summary` textContent omits the `refunds` segment and matches `Usage $10.00 · credits -$2.00 · you pay $8.00` for that same usage, credits and net.
18. Given `credit_summary.error` is `"denied"`, when `renderAudit(report)` runs, then `#audit-credit-summary` textContent is `denied` and `#audit-cost-service` and `#audit-cost-usage` still render their rows.
19. Given the audit page is loaded, when the service cost section is inspected, then its heading text is `Daily usage by service before credits, USD`.
20. Given the audit page is loaded, when `#audit-note` is inspected, then its text contains `3 Cost Explorer requests` and `$0.03`.
21. Given `README.md` under `## Pod inspector` and `pod-inspector/README.md`, when read, then both state costs are before credits, describe the summary line `Usage … · credits … · refunds … · you pay …` with refunds only when non-zero, and state a run makes 3 Cost Explorer requests ($0.03).
22. Given `Show-CostBy` is called with `$usageOnly` `$true`, when it prepares the Cost Explorer command, then it writes `{"Not":{"Dimensions":{"Key":"RECORD_TYPE","Values":["Credit","Refund"]}}}` with `Out-File -Encoding ascii` to `$env:TEMP\ce-filter.json` and includes `--filter "file://$filterFile"`.
23. Given `scripts/aws-cost-audit.ps1` is inspected, when its cost sections are read, then it calls `[1] Daily usage by service (before credits)` and `[2] Yesterday usage by usage type (before credits)` with `$true`, and `[3] Usage, credits and refunds` with `RECORD_TYPE`, the 8-day window and `$false`.
24. Given `scripts/aws-cost-audit.ps1`, when inspected, then it uses CRLF line endings, keeps the first two header comment lines, and line 3 is the owner’s first line from the reference script.
25. Given the audit changes, when `tests/test_pod_inspector_deploy.py` runs, then it passes without a new IAM action; both the `RECORD_TYPE` filter and grouping use `ce:GetCostAndUsage`.
26. Given the full pytest suite, when run offline, then all existing tests and the new tests pass.

## Interfaces

### `pod-inspector/audit.py`
- `USAGE_ONLY` constant:
  ```python
  USAGE_ONLY = {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}
  ```
- `def cost_rows(client, group_by, start, end, filter=None) -> list`: adds optional `filter`; includes `"Filter": filter` in the Cost Explorer body only when `filter` is not `None`; returns `[{"date": str, "key": str, "amount": str}]` without zero amounts.
- `def _costs(client, group_by, start: date, end: date, filter=None) -> dict`: existing helper gains optional `filter` and forwards it to `cost_rows`; returns `{"start": str, "end": str, "rows": list, "error": str | None}`. This lets the service and usage-type cost sections pass `USAGE_ONLY`.
- `def credit_summary(client, start: date, end: date) -> dict`: sends one Cost Explorer query grouped by `RECORD_TYPE` with no filter; returns `{"usage": float, "credits": float, "refunds": float, "net": float}` rounded to four places.
- `def run_audit(client, regions, today) -> dict`: signature unchanged; returned report adds `"credit_summary"` with shape:
  ```python
  {"start": str, "end": str, "usage": float, "credits": float, "refunds": float, "net": float, "error": str | None}
  ```
  `cost_by_service` and `cost_by_usage_type` now pass `USAGE_ONLY`.

### `pod-inspector/index.html`
- `money(value) -> string`: returns `$0.00` for exactly `0`; `<$0.01` when `0 < abs(value) < 0.005`; `-$1.23` for a negative value outside that small range; otherwise `$1.23`; never returns a string containing `$-`.
- `renderAudit(report)`: signature unchanged; reads `report.credit_summary` and writes the summary line or its `error`.
- New DOM element `<p id="audit-credit-summary">` in the service-cost section above the `#audit-cost-service` table.
- The service-cost heading text becomes `Daily usage by service before credits, USD`, keeping `#audit-cost-service-period`.
- `#audit-note` text contains `3 Cost Explorer requests` and `$0.03`.

### `scripts/aws-cost-audit.ps1`
- `function Show-CostBy($groupKey, $from, $to, $title, $usageOnly)`: fifth boolean parameter. When `$usageOnly` is true, writes the exact filter JSON with `Out-File -Encoding ascii` to `$env:TEMP\ce-filter.json` and adds `--filter "file://$filterFile"`; otherwise it does not add a filter.
- Calls:
  - `[1] Daily usage by service (before credits)` with `$usageOnly` `$true`
  - `[2] Yesterday usage by usage type (before credits)` with `$usageOnly` `$true`
  - `[3] Usage, credits and refunds` with `RECORD_TYPE`, the 8-day window and `$usageOnly` `$false`
- File keeps CRLF line endings and the first two header comment lines.

### Docs
- `README.md` under `## Pod inspector` and `pod-inspector/README.md`: state costs are before credits, describe the summary line, and state a run makes 3 Cost Explorer requests ($0.03).

## Out of scope
- Forecasts, budgets, charts, amortized metrics and net-amortized metrics.
- Filters other than the approved credit/refund exclusion.
- Terraform changes and new IAM actions.
- Changing the existing one-hour audit cache.
- Changing the existing inventory checks, routes or report sections beyond the additions above.

## Open questions
None
