# Cost audit: today so far, and honest dates

Two fixes to the pod inspector's AWS cost audit (`docs/pod-inspector-cost-audit.md`, `docs/cost-audit-credits.md`).
First, the usage-type table shows **yesterday and today so far side by side**, so today's spend can be compared with
yesterday's. Second, the daily table's dates are honest. Cost Explorer's `End` is exclusive, so the heading's "to
2026-12-09" meant "through 12-08". Today's column vanished whenever Cost Explorer had no data for today yet (it
refreshes a few times a day), and so did any day without usage. Built in 1 piece, merged into
`epic/cost-audit-today`.

## Rules for every piece

- **Same files, same patterns.** Code in `pod-inspector/audit.py`, `pod-inspector/index.html`,
  `scripts/aws-cost-audit.ps1`; tests in `tests/test_pod_inspector_aws.py`, `tests/test_pod_inspector_app.py`,
  `tests/test_pod_inspector_deploy.py`; docs in `pod-inspector/README.md` and README `## Pod inspector`. Standard
  library only; values written with `textContent` only.
- **Still 3 Cost Explorer requests a run** ($0.03): the usage-type query covers two days in one request. No new IAM
  action. Dates are UTC, as Cost Explorer's are.
- **Dates shown are inclusive.** The page never shows Cost Explorer's exclusive `End`. Today is labelled "so far",
  and a day without data shows "–", never a missing column.
- **Tests**: pytest, offline, the existing fake AWS and Node helpers (`_js_function`, `_node`). Change existing tests
  only where this document says so.
- **Never in scope**: hourly granularity, forecasts, a date picker for other days, charts.

## Facts the plan must not guess

Read from the code on 2026-12-08. Use these exactly.

- `pod-inspector/audit.py`: `_costs(client, group_by, start, end, filter=None)` returns `{"start": start.isoformat(),
  "end": end.isoformat(), "rows": [...], "error": None}`; rows are `{"date", "key", "amount"}` (amount is Cost
  Explorer's string). `run_audit(client, regions, today)`: `service_start, service_end = today - timedelta(days=8),
  today + timedelta(days=1)`; `cost_by_service` and `credit_summary` use that window;
  `cost_by_usage_type = _costs(client, "USAGE_TYPE", today - timedelta(days=1), today, USAGE_ONLY)`. Report keys:
  `generated`, `regions`, `identity`, `cost_by_service`, `cost_by_usage_type`, `credit_summary`, `inventory`.
- `pod-inspector/index.html`: `renderCostByService(section)` sets `#audit-cost-service-period` to `section.start + " to
  " + section.end` and builds date columns only from dates present in `section.rows`; `renderCostByUsage(section)` sets
  `#audit-cost-usage-period` to `section.start` and renders two columns (`Usage type`, `Cost`) sorted by amount. The
  usage section's heading is `<h2>Yesterday by usage type <span id="audit-cost-usage-period" ...>`. Helpers: `money`,
  `cell(row, text, className)`, `headRow(table, labels, numeric)`.
- Tests that pin today's behaviour: `tests/test_pod_inspector_aws.py::test_run_audit_report_shape_and_dates` (exact
  key set; usage window `("2026-12-07", "2026-12-08")`);
  `::test_script_has_usage_only_filter_and_summary_commands` (exact `[2]` call line);
  `tests/test_pod_inspector_app.py::test_audit_page_has_credit_summary_heading_and_note` (heading text "Daily usage by
  service before credits, USD"); `tests/test_pod_inspector_deploy.py::test_readmes_document_before_credits_summary_and_three_requests`.
- `scripts/aws-cost-audit.ps1` (CRLF): `$end = (Get-Date).AddDays(1)`, `$y` is yesterday and `$today` today (all
  `yyyy-MM-dd`); call `[2]` is `Show-CostBy "USAGE_TYPE" $y     $today "[2] Yesterday usage by usage type (before
  credits)" $true`.

## Done

- Piece 1 (#226, follow-up #227): `_costs` adds `days` (inclusive); `cost_by_usage_type` covers yesterday and today
  (`today-1` to `today+1`); the report has `today`. Page: `dayLabel`, `periodText`, `groupRows`, `serviceTable`,
  `usageTable` (pure, tested in Node), `paintTable` (day columns show even with no rows), `_setTodayNote` (the note
  is left out when the section shows an error), heading "By usage type: yesterday and today so far". Script `[2]`
  covers `$y` to `$end`. Whole suite: 678.

## Piece 1: Today so far, and honest dates

**`audit.py`**: `_costs` adds `"days"`: every date from `start` to the day before `end`, as ISO strings, in order.
`cost_by_usage_type` covers `today - 1` to `today + 1` (yesterday and today). `run_audit` adds the top-level key
`"today": today.isoformat()`. `start` and `end` keep their meaning (`end` exclusive).

**`index.html`**: `dayLabel(day, today)` returns `day.slice(5)`, plus `" so far"` when `day === today`.
`periodText(section, today)` returns `days[0] + " to " + days[days.length - 1]` (one date for a single day), plus
`" (today so far)"` when the last day is today. Two pure functions build the tables as text, and the render functions
only paint them. `serviceTable(section, today)` returns `{head, rows, hasToday}`: `head` is `["Service", ...one
dayLabel per section.days..., "Total"]`, each row is the service then one `money` per day ("–" where it has no amount)
then its total, rows sorted by total, `hasToday` true when a row has today's date. `usageTable(section, today)` does
the same with `["Usage type", ...dayLabels]`, no total, rows sorted by yesterday's (first day's) amount then
today's. `renderCostByService(section, today)` and `renderCostByUsage(section, today)` paint these and set the
period with `periodText`. The heading
becomes `By usage type: yesterday and today so far`. Under either table, when no row has today's date, a muted
`<p class="today-note">` says `No data for today yet: Cost Explorer updates a few times a day.` `renderAudit` passes
`report.today`.

**`scripts/aws-cost-audit.ps1`**: call `[2]` becomes `Show-CostBy "USAGE_TYPE" $y     $end  "[2] Yesterday and
today so far by usage type (before credits)" $true` (it already prints a date per row). Keep CRLF and the header.

**Docs**: both READMEs describe the side-by-side usage-type table (yesterday and today so far), inclusive dates, and
that today fills in as Cost Explorer updates a few times a day.

**Tests**: update the four tests named in the Facts. New: `days` for both sections (9 days through today; 2 days
yesterday and today), the usage-type request's `TimePeriod` (`today-1` to `today+1`), `report["today"]`; in Node
(`_js_function`, `_node`): `dayLabel`, `periodText` ("2026-11-30 to 2026-12-08 (today so far)"), `serviceTable` for
a section where today has no rows (9 day columns ending "12-08 so far", "–" for gaps, `hasToday` false), and
`usageTable` (head `["Usage type", "12-07", "12-08 so far"]`, sorted by yesterday); page text has the new heading,
the `today-note` text, and `renderAudit` passing `report.today`; the script's new `[2]` line.
