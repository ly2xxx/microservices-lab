<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/cost-audit-today.md#rules-for-every-piece,docs/cost-audit-today.md#facts-the-plan-must-not-guess,docs/cost-audit-today.md#piece-1@2636a60 -->
## Summary
The pod inspector's AWS cost audit now reports the audit date and inclusive day lists, and its usage-type view shows yesterday and today so far. Both cost tables render one column per day, use "–" for missing amounts, label today "so far", and the PowerShell reference script and both READMEs are updated while a run remains at three Cost Explorer requests with no new IAM action.

## Behaviour
1. Given `run_audit(client, regions, today)` returns a report, when the report is inspected, then it has the top-level key `"today"` whose value is `today.isoformat()`.
2. Given `_costs(client, group_by, start, end, filter=None)` returns a section, when `section["days"]` is inspected, then it lists every ISO date from `start` inclusive to the day before `end` inclusive in ascending order, and is empty when `start` is not before `end`.
3. Given `run_audit` runs for a UTC `today`, when `report["cost_by_service"]["days"]` is inspected, then it is exactly the nine ISO dates from `today - 8 days` through `today` inclusive, in order.
4. Given `run_audit` runs for a UTC `today`, when `report["cost_by_usage_type"]["days"]` is inspected, then it is exactly `[(today - 1 day).isoformat(), today.isoformat()]`.
5. Given `run_audit` runs for a UTC `today`, when the usage-type Cost Explorer request is made, then its `TimePeriod` is `{"Start": (today - 1 day).isoformat(), "End": (today + 1 day).isoformat()}`.
6. Given `run_audit` runs with a recording client, when it completes, then it has made exactly three Cost Explorer requests: the service query, the usage-type query, and the record-type/credit-summary query.
7. Given the audit's AWS calls and the existing IAM policy, when the report runs, then no IAM action beyond the existing policy's actions is required or added.
8. Given `dayLabel(day, today)`, when called, then it returns `day.slice(5)`, with `" so far"` appended exactly when `day === today`.
9. Given `periodText(section, today)`, when called, then it returns `days[0] + " to " + days[days.length - 1]`, or the single date when `days` has one entry, with `" (today so far)"` appended exactly when the last day is `today`.
10. Given a `serviceTable(section, today)` result, when `head` is inspected, then it is `["Service", ...one dayLabel per section.days..., "Total"]`.
11. Given a `serviceTable(section, today)` result, when each row is inspected, then it contains the service name, one amount cell per day in `section.days`, and the row total, with `"–"` in any day where that service has no amount.
12. Given a `serviceTable(section, today)` result, when rows are inspected, then they are sorted by total, largest first.
13. Given a `serviceTable(section, today)` result, when `hasToday` is read, then it is `true` exactly when at least one row has today's date, otherwise `false`.
14. Given a `usageTable(section, today)` result, when `head` is inspected, then it is `["Usage type", ...one dayLabel per section.days...]`, with no `"Total"` column.
15. Given a `usageTable(section, today)` result, when rows are inspected, then each row contains the usage type and one amount cell per day, with `"–"` where that usage type has no amount, and rows are sorted by yesterday's amount, then today's amount, largest first.
16. Given a `usageTable(section, today)` result, when `hasToday` is read, then it is `true` exactly when at least one row has today's date, otherwise `false`.
17. Given a cost section with `days` and no `rows`, when either `serviceTable(section, today)` or `usageTable(section, today)` is built, then its `head` still has one label per day and its `rows` array is empty.
18. Given `renderCostByService(section, today)` runs, when the table is rendered, then it paints the `serviceTable(section, today)` result and sets `#audit-cost-service-period` to `periodText(section, today)`.
19. Given `renderCostByUsage(section, today)` runs, when the table is rendered, then it paints the `usageTable(section, today)` result and sets `#audit-cost-usage-period` to `periodText(section, today)`.
20. Given a rendered cost table whose builder returned `hasToday: false`, when the page is inspected, then directly under that table there is a `<p class="today-note">` with the exact text `No data for today yet: Cost Explorer updates a few times a day.`
21. Given a rendered cost table whose builder returned `hasToday: true`, when the page is inspected, then that table does not show the `today-note` paragraph.
22. Given the audit page HTML, when the usage-type section heading is inspected, then its static text is exactly `By usage type: yesterday and today so far`, and the `#audit-cost-usage-period` span remains the element carrying the period text.
23. Given `renderAudit` receives a report, when it renders the two cost sections, then it passes `report.today` as the `today` argument to `renderCostByService` and `renderCostByUsage`.
24. Given `scripts/aws-cost-audit.ps1`, when call `[2]` is inspected, then it is exactly `Show-CostBy "USAGE_TYPE" $y     $end  "[2] Yesterday and today so far by usage type (before credits)" $true`, so that `$end` covers yesterday and today.
25. Given `README.md` and `pod-inspector/README.md`, when read, then each describes the side-by-side usage-type table for yesterday and today so far, states that displayed dates are inclusive, and states that today's figures fill in as Cost Explorer updates a few times a day.
26. Given the offline pytest suite and Node helper tests, when run, then the new and updated cases for these behaviours pass and all pre-existing tests still pass.

## Interfaces

### `pod-inspector/audit.py`
`_costs` keeps its signature and gains one returned key.

```python
def _costs(client, group_by, start: date, end: date, filter=None) -> dict
```

Returned dict gains `"days": list[str]`; each entry is an ISO date from `start` inclusive to `end - 1 day` inclusive, in order. Existing keys `"start"`, `"end"`, `"rows"`, and `"error"` keep their current meanings.

`run_audit` keeps its signature and gains one returned key.

```python
def run_audit(client, regions, today) -> dict
```

Returned dict gains `"today": str`, equal to `today.isoformat()`. `report["cost_by_usage_type"]` is built from `_costs(client, "USAGE_TYPE", today - timedelta(days=1), today + timedelta(days=1), USAGE_ONLY)`. `report["cost_by_service"]` keeps its existing nine-day window through today.

### `pod-inspector/index.html`
Add or change these functions:

```javascript
function dayLabel(day, today) -> string
function periodText(section, today) -> string
function serviceTable(section, today) -> {head: string[], rows: string[][], hasToday: boolean}
function usageTable(section, today) -> {head: string[], rows: string[][], hasToday: boolean}
function renderCostByService(section, today) -> void
function renderCostByUsage(section, today) -> void
```

For `serviceTable`, each row is `[service, ...amount-or-"–" per day, total]`. For `usageTable`, each row is `[usageType, ...amount-or-"–" per day]`. Both return `hasToday` as described in Behaviour. The existing `renderAudit` passes `report.today` into both render functions.

DOM names and text:
- `#audit-cost-service-period` receives `periodText(section, today)`.
- `#audit-cost-usage-period` receives `periodText(section, today)`.
- The usage table heading's static text is exactly `By usage type: yesterday and today so far`.
- The no-today note is `<p class="today-note">No data for today yet: Cost Explorer updates a few times a day.</p>`.

### `scripts/aws-cost-audit.ps1`
No function signature changes. Call `[2]` becomes exactly:

```powershell
Show-CostBy "USAGE_TYPE" $y     $end  "[2] Yesterday and today so far by usage type (before credits)" $true
```

Keep the file's existing CRLF line endings and header.

### `README.md` and `pod-inspector/README.md`
No code interface. Both documents must describe the side-by-side usage-type table, inclusive dates, and today filling in as Cost Explorer updates.

## Out of scope
- Hourly granularity, forecasts, a date picker for other days, and charts.
- Any extra Cost Explorer request or new IAM action; the audit stays at exactly three Cost Explorer requests per run.
- New dependencies or UI libraries; the existing standard-library-only pattern and `textContent`-only text writing stay.
- Changing Cost Explorer's exclusive `end` meaning or exposing the exclusive end as a displayed date.
- Changing the inventory checks or the audit report's existing keys beyond adding `"today"` and `"days"`.

## Open questions
1. The design says service rows are sorted by total and usage rows by yesterday's amount then today's, but does not state direction or tie-breaking. Assumption: both are largest-first, and ties preserve `section.rows` order.
2. The intent says "em dash" while the approved piece-1 text uses `–`. Assumption: render `–` exactly as specified in the approved design.
3. The design says `usageTable` "does the same" as `serviceTable`; assumption: it returns `{head, rows, hasToday}` with the same field types.
4. The numeric sort value for a missing day is not stated. Assumption: a missing amount sorts as `0`.
5. The existing `renderAudit` signature is not supplied in the cited facts. Assumption: its signature is unchanged and only its internal calls pass `report.today`.
