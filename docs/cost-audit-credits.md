# Cost audit: usage before credits

The pod inspector's AWS cost audit (`docs/pod-inspector-cost-audit.md`) shows Cost Explorer's `UnblendedCost` with
no filter. On an account with credits (the AWS Free plan this lab runs on), every service's usage is cancelled by an
equal negative `Credit` record, so the tables show `$0.00` and `$-0.00` while the credits are being spent. This epic
makes the audit show **usage before credits**, adds a **summary line** (usage, credits, refunds, what you pay) for the
8-day window, and formats sub-cent amounts as `<$0.01`. `scripts/aws-cost-audit.ps1` gets the same filter and summary.
Built in 1 piece, merged into `epic/cost-audit-credits`.

## Rules for every piece

- **Same files, same patterns.** Code changes go in `pod-inspector/audit.py`, `pod-inspector/index.html` and
  `scripts/aws-cost-audit.ps1`; tests in `tests/test_pod_inspector_aws.py` and `tests/test_pod_inspector_app.py`;
  docs in `pod-inspector/README.md` and README `## Pod inspector`. Standard library only, read-only AWS calls only.
- **No new IAM action**: the filter and the `RECORD_TYPE` grouping are both `ce:GetCostAndUsage`.
- **One more Cost Explorer request per run** (the summary), so a run costs $0.03; the README and the page's note say so.
  The hour-long cache is unchanged.
- **Errors stay local**: a failing summary fills only its own `error`.
- **Tests**: pytest, offline, the fake AWS in `tests/test_pod_inspector_aws.py`. Change existing tests only where a
  piece says so.
- **Never in scope**: forecasts, budgets, charts, amortized or net-amortized metrics, other filters, Terraform.

## Facts the plan must not guess

Read from the code on 2026-12-08. Use these exactly.

- `pod-inspector/audit.py`: `CE_TARGET = "AWSInsightsIndexService.GetCostAndUsage"`; `cost_rows(client, group_by,
  start, end)` posts `{"TimePeriod": {"Start", "End"}, "Granularity": "DAILY", "Metrics": ["UnblendedCost"],
  "GroupBy": [{"Type": "DIMENSION", "Key": group_by}]}` via `client.json("ce", "us-east-1", CE_TARGET, body)`,
  follows `NextPageToken`, and returns `[{"date", "key", "amount"}]` without zero amounts (`amount` is the string
  Cost Explorer sent). `_costs(client, group_by, start, end)` wraps it as `{"start", "end", "rows", "error"}`.
  `run_audit(client, regions, today)` returns keys `generated`, `regions`, `identity`, `cost_by_service`
  (`today-8` to `today+1`), `cost_by_usage_type` (`today-1` to `today`), `inventory`.
- Cost Explorer filter that excludes credits and refunds: `"Filter": {"Not": {"Dimensions": {"Key": "RECORD_TYPE",
  "Values": ["Credit", "Refund"]}}}`. Grouping by `{"Type": "DIMENSION", "Key": "RECORD_TYPE"}` gives keys such as
  `Usage`, `Credit`, `Refund`, `Tax`, `SavingsPlanCoveredUsage`. Credits and refunds are negative amounts.
- `pod-inspector/index.html`: `money(value)` returns `"$" + Number(value).toFixed(2)`; `renderCostByService(section)`,
  `renderCostByUsage(section)`, `renderAudit(report)`; the cost-by-service `<section>` has
  `<h2>Daily cost by service, USD <span id="audit-cost-service-period">` and `#audit-cost-service-error`; the note is
  `<p id="audit-note">Cost Explorer charges $0.01 per request. Results are cached for one hour; Refresh audit runs it
  again.</p>`. Values are written with `textContent` only.
- Tests that pin today's behaviour (`tests/test_pod_inspector_aws.py`): `test_cost_rows_pages_and_omits_zero` (exact
  request body), `test_run_audit_report_shape_and_dates` (exact report key set),
  `test_script_copy_is_the_owners_script_after_two_comment_lines` (line 3 is the owner's first line; the listed
  `aws` commands are present). The fake account `_Account.__call__` answers every Cost Explorer call from
  `self.costs` whatever the body; `account.fail[audit.CE_TARGET]` fails all of them.
- `scripts/aws-cost-audit.ps1` (CRLF line endings): `Show-CostBy($groupKey, $from, $to, $title)` runs `aws ce
  get-cost-and-usage --region us-east-1 --no-cli-pager --output json --time-period ... --granularity DAILY --metrics
  UnblendedCost --group-by "Type=DIMENSION,Key=$groupKey"` into `$env:TEMP\ce-$groupKey.json`, then prints rows with
  a non-zero amount as `"{0,-12} {1,-48} {2,10:F2}"`; it is called for `[1] Daily cost by service` and `[2] Yesterday
  cost by usage type`.

## Done

- Piece 1 (#216, follow-up #217): `audit.USAGE_ONLY`; `cost_rows(..., filter=None)`; `credit_summary(client, start,
  end)` (sums `cost_rows` grouped by `RECORD_TYPE`); `run_audit` sends `USAGE_ONLY` for both cost sections and adds
  `credit_summary` (`start`, `end`, `usage`, `credits`, `refunds`, `net`, `error`); section errors are never empty
  (`_message`). Page: `money` (`<$0.01`, `-$1.23`, never `$-`), `creditSummaryText`, `renderCreditSummary`,
  `#audit-credit-summary`, heading "Daily usage by service before credits, USD", the $0.03 note. Script:
  `Show-CostBy(..., $usageOnly)` with `--filter file://`, calls [1] [2] usage-only and [3] by `RECORD_TYPE`. READMEs
  updated. Whole suite: 665.

## Piece 1: Usage before credits

The audit's cost tables show what each service used, and a line says how much the credits covered.

**`audit.py`**: `USAGE_ONLY = {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}`.
`cost_rows(client, group_by, start, end, filter=None)` adds `"Filter": filter` to the body only when given.
`cost_by_service` and `cost_by_usage_type` pass `USAGE_ONLY`. New `credit_summary(client, start, end)` runs one
query grouped by `RECORD_TYPE` (no filter) and returns `{"usage": u, "credits": c, "refunds": r, "net": n}` as floats
rounded to 4 places: `credits` is the `Credit` total, `refunds` the `Refund` total, `usage` everything else, `net`
the sum of all. `run_audit` adds the key `"credit_summary": {"start", "end", "usage", "credits", "refunds", "net",
"error"}` for the same window as `cost_by_service`; on an error the four numbers are `0.0` and `error` is the message.

**`index.html`**: `money(value)` returns `"$0.00"` for exactly 0, `"<$0.01"` when `0 < |value| < 0.005`,
`"-$1.23"` for a negative value, else `"$1.23"`; it never returns `$-`. A `<p id="audit-credit-summary">` above the
cost-by-service table reads `Usage $U · credits -$C · refunds -$R · you pay $N` (`refunds` only when non-zero), or
the summary's error. The heading becomes `Daily usage by service before credits, USD`. The note says a run makes 3
Cost Explorer requests ($0.03).

**`scripts/aws-cost-audit.ps1`**: `Show-CostBy` takes a fifth parameter `$usageOnly` (boolean). When true it writes
`{"Not":{"Dimensions":{"Key":"RECORD_TYPE","Values":["Credit","Refund"]}}}` with `Out-File -Encoding ascii` to
`$env:TEMP\ce-filter.json` and adds `--filter "file://$filterFile"`. Calls: `[1] Daily usage by service (before
credits)` and `[2] Yesterday usage by usage type (before credits)` with `$true`, then new `[3] Usage, credits and
refunds` (`RECORD_TYPE`, 8-day window, `$false`). Keep CRLF and the two header lines.

**Docs**: README `## Pod inspector` and `pod-inspector/README.md` say costs are before credits, describe the summary
line, and say a run makes 3 Cost Explorer requests.

**Tests**: update the three tests named in the Facts (body without/with `Filter`, the new report key, the script's
new commands). New: `credit_summary` sums and rounding with a fake answer that has Usage, Credit, Refund and Tax;
the two cost sections send `USAGE_ONLY` and the summary sends no filter and groups by `RECORD_TYPE`; a failing
summary leaves the cost tables; page text: `audit-credit-summary`, `<$0.01`, no `"$-"` string concatenation, the
`$0.03` note; the script contains `--filter` and `RECORD_TYPE`.
