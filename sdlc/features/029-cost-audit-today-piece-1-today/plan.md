<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/cost-audit-today.md#rules-for-every-piece,docs/cost-audit-today.md#facts-the-plan-must-not-guess,docs/cost-audit-today.md#piece-1@2f9e071 -->
## Approach
Add `days`/`today` to the audit report and widen the usage-type Cost Explorer window to yesterday-and-today without adding a request, then replace the page’s two ad-hoc cost tables with pure `dayLabel`/`periodText`/`serviceTable`/`usageTable` builders that render inclusive day columns, en-dash gaps, a “so far” label and the no-today note. Finish by updating the PowerShell `[2]` line and both READMEs, preserving the existing three-request, no-new-IAM, standard-library-only shape.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The usage-type table shows yesterday and today side by side under the heading "By usage type: yesterday and today so far", with today labelled "so far" and rows sorted by yesterday's amount then today's. | 8, 9, 14, 15, 16, 19, 22, 23 | Phase 2 |
| Both cost tables show one column per day in their section, including days without data as "-", and their period text is inclusive, ending with "(today so far)" when the last day is today; service rows are sorted by total. When a cost table has no row for today, it shows the muted note "No data for today yet: Cost Explorer updates a few times a day." | 2, 3, 4, 9, 10, 11, 12, 13, 17, 18, 19, 20, 21, 23 | Phase 1 supplies `days`; Phase 2 renders |
| The audit report includes the audit's today date and the day list for both cost sections, the usage-type request covers yesterday and today, and a run still makes 3 Cost Explorer requests with no new IAM action. | 1, 2, 3, 4, 5, 6, 7 | Phase 1 |
| The PowerShell reference script's `[2]` call covers yesterday and today, both READMEs document the side-by-side table, inclusive dates, and today filling in as Cost Explorer updates, and the new and updated tests for these behaviours pass. | 24, 25, 26 | Phase 3 and Phase 4 |
| The existing tests still pass. | 26 | All phases; final verification |

## Phase 1: Backend inclusive days and today
<!-- phase: 1 -->
<!-- targets: pod-inspector/audit.py, tests/test_pod_inspector_aws.py -->
<!-- frozen: pod-inspector/index.html, scripts/aws-cost-audit.ps1, README.md, pod-inspector/README.md, tests/test_pod_inspector_app.py, tests/test_pod_inspector_deploy.py -->

**Goal:** `run_audit` returns `today` and inclusive `days` lists, and the usage-type query asks for yesterday through today while still making exactly three Cost Explorer requests.

**Changes:**
- `pod-inspector/audit.py`: in `def _costs(client, group_by, start: date, end: date, filter=None) -> dict`, compute `days` as a `list[str]` of ISO dates from `start` inclusive to `end` exclusive in ascending order using `timedelta(days=1)`. Add `"days": days` to every returned dict, including the `error` return path. Preserve existing `"start"`, `"end"`, `"rows"` and `"error"` meanings.
- `pod-inspector/audit.py`: in `def run_audit(client, regions, today) -> dict`, add top-level `"today": today.isoformat()`. Change the usage-type call to `_costs(client, "USAGE_TYPE", today - timedelta(days=1), today + timedelta(days=1), USAGE_ONLY)`. Keep `service_start = today - timedelta(days=8)`, `service_end = today + timedelta(days=1)`, `cost_by_service = _costs(client, "SERVICE", service_start, service_end, USAGE_ONLY)`, and `credit_summary(client, service_start, service_end)` unchanged. Do not add any request or IAM action.
- `tests/test_pod_inspector_aws.py`: update only the tests that assert `_costs`/`run_audit` key sets, dates, usage `TimePeriod`, and request count. Add the new `days` key wherever a test spells out an exact section key set, including `test_run_audit_isolates_section_errors`.

**Definition of done:**
- [ ] `tests/test_pod_inspector_aws.py`, test `test_costs_days_are_inclusive_and_empty_when_not_increasing`: monkeypatch `audit.cost_rows` to return `[]`, call `audit._costs(object(), "SERVICE", date(2026, 11, 30), date(2026, 12, 9), None)`, and assert `section["days"] == ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08"]`. Call `audit._costs(object(), "SERVICE", date(2026, 12, 9), date(2026, 12, 9), None)` and assert `section["days"] == []`. `monkeypatch` tears itself down automatically.
- [ ] `tests/test_pod_inspector_aws.py`, update `test_run_audit_report_shape_and_dates`: keep the existing fake/account fixtures, wrap the client in a local `_RecordingClient` whose `json(self, service, region, target, body)` appends `(service, region, target, body)` to `self.json_calls` then delegates to the wrapped client and whose `query`/`rest` delegate unchanged. Call `audit.run_audit(rec, ["eu-west-1"], date(2026, 12, 8))`. Assert top-level key set is exactly `{"generated", "regions", "identity", "cost_by_service", "cost_by_usage_type", "credit_summary", "inventory", "today"}`, `report["today"] == "2026-12-08"`, `report["cost_by_service"]["days"] == ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08"]`, and `report["cost_by_usage_type"]["days"] == ["2026-12-07", "2026-12-08"]`.
- [ ] `tests/test_pod_inspector_aws.py`, same test: filter `rec.json_calls` to `target == "GetCostAndUsage"`, assert exactly three calls, locate the usage call by `body["GroupBy"][0]["Key"] == "USAGE_TYPE"`, and assert `body["TimePeriod"] == {"Start": "2026-12-07", "End": "2026-12-09"}`.
- [ ] No IAM file, dependency file, frontend file or README is changed in this phase; the existing deploy test `test_audit_actions_match_what_the_audit_calls` remains green in final verification.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_aws.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Inclusive frontend tables and today note
<!-- phase: 2 -->
<!-- targets: pod-inspector/index.html, tests/test_pod_inspector_app.py -->
<!-- frozen: pod-inspector/audit.py, scripts/aws-cost-audit.ps1, README.md, pod-inspector/README.md, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_deploy.py -->

**Goal:** The audit page renders both cost tables from `section.days`, labels today “so far”, uses `–` for missing days, shows the no-today note under either table when needed, and uses the new usage-type heading.

**Changes:**
- `pod-inspector/index.html`: add `function dayLabel(day, today) { return day === today ? day.slice(5) + " so far" : day.slice(5); }`.
- `pod-inspector/index.html`: add `function periodText(section, today)`. Let `const days = section.days || [];`. If empty return `""`. Otherwise use `const text = days.length === 1 ? days[0] : days[0] + " to " + days[days.length - 1];`, then append `" (today so far)"` exactly when `days[days.length - 1] === today`, and return it.
- `pod-inspector/index.html`: add `function serviceTable(section, today) -> {head: string[], rows: string[][], hasToday: boolean}`. Group `section.rows` by `row.key` in a `Map` preserving first-seen key order. Each entry holds `{ key, amounts: {}, total: 0 }`; for each row add `Number(row.amount)` into `amounts[row.date]` and into `total`. Sort entries by `b.total - a.total` (largest first; JS stable sort preserves `section.rows` order on ties). Build `head` as `["Service", ...section.days.map(day => dayLabel(day, today)), "Total"]`. Build each row as `[key, ...section.days.map(day => hasOwn(amounts, day) ? money(amounts[day]) : "–"), money(total)]`. Return `hasToday` as `entries.some(entry => hasOwn(entry.amounts, today))`; use `Object.prototype.hasOwnProperty.call` for `hasOwn`.
- `pod-inspector/index.html`: add `function usageTable(section, today) -> {head: string[], rows: string[][], hasToday: boolean}`. Group the same way, but no total. Sort by `section.days[0]` amount descending, then by `today` amount descending, treating a missing amount as `0`. Build `head` as `["Usage type", ...section.days.map(day => dayLabel(day, today))]` with no `"Total"`, and rows as `[key, ...section.days.map(day => hasOwn(amounts, day) ? money(amounts[day]) : "–")]`. Return `hasToday` exactly as `serviceTable` does.
- `pod-inspector/index.html`: add an internal helper `function _setTodayNote(table, hasToday)`. Remove an immediate `table.nextElementSibling` whose `classList` contains `"today-note"`. When `!hasToday`, create `const p = document.createElement("p")`, set `p.className = "today-note"`, set `p.textContent = "No data for today yet: Cost Explorer updates a few times a day."`, and call `table.insertAdjacentElement("afterend", p)`. Use `textContent` only.
- `pod-inspector/index.html`: change `renderCostByService` to `function renderCostByService(section, today)`. Set `#audit-cost-service-period` text to `periodText(section, today)`. Build `const built = serviceTable(section, today);`. Reuse the existing table element lookup, clearing, `headRow(table, built.head, true)` and `cell(tr, text, className)` conventions already in the function; append `built.rows`; then call `_setTodayNote(table, built.hasToday)`.
- `pod-inspector/index.html`: change `renderCostByUsage` to `function renderCostByUsage(section, today)`. Set `#audit-cost-usage-period` text to `periodText(section, today)`. Build `const built = usageTable(section, today);`, paint it using the same existing table/`headRow`/`cell` conventions, then call `_setTodayNote(table, built.hasToday)`.
- `pod-inspector/index.html`: in the existing `renderAudit(report)`, preserve the signature and replace the two calls with exactly `renderCostByService(report.cost_by_service, report.today);` and `renderCostByUsage(report.cost_by_usage_type, report.today);`.
- `pod-inspector/index.html`: change the usage heading’s static text to exactly `By usage type: yesterday and today so far` while keeping `<span id="audit-cost-usage-period"></span>` as the period text element. Keep `#audit-cost-service-period` unchanged.
- `pod-inspector/index.html`: add a muted `.today-note` CSS rule in the existing `<style>` block, e.g. `color: #6b7280; font-style: italic; margin: 0.25rem 0 0;`.
- `tests/test_pod_inspector_app.py`: use the existing `_index()`, `_js_function` and `_node` helpers. Build Node scripts by concatenating the sources returned by `_js_function` for every JS function under test (including `money` and `dayLabel` as dependencies), then `console.log(JSON.stringify(...))`; parse with `json.loads(_node(script))`.

**Definition of done:**
- [ ] `tests/test_pod_inspector_app.py`, test `test_day_label_and_period_text`: evaluate `dayLabel("2026-12-08", "2026-12-08") == "12-08 so far"`, `dayLabel("2026-12-07", "2026-12-08") == "12-07"`, `periodText({days: ["2026-11-30", "2026-12-08"]}, "2026-12-08") == "2026-11-30 to 2026-12-08 (today so far)"`, `periodText({days: ["2026-12-08"]}, "2026-12-08") == "2026-12-08 (today so far)"`, and `periodText({days: ["2026-12-06", "2026-12-07"]}, "2026-12-08") == "2026-12-06 to 2026-12-07"`.
- [ ] `tests/test_pod_inspector_app.py`, test `test_service_table_inclusive_days_and_missing_today_note`: build a section with `days` from `"2026-11-30"` through `"2026-12-08"` (9 days) and rows `[{date: "2026-12-06", key: "EC2", amount: "1.00"}, {date: "2026-12-07", key: "S3", amount: "0.50"}]`. Assert `head == ["Service", "11-30", "12-01", "12-02", "12-03", "12-04", "12-05", "12-06", "12-07", "12-08 so far", "Total"]`, `hasToday is False`, row names order `["EC2", "S3"]`, every row has 11 cells, `rows[0][1] == "–"`, `rows[0][7] == rows[0][10]`, `rows[1][8] == rows[1][10]`. Add a second section with a `"2026-12-08"` row and assert `hasToday is True`.
- [ ] `tests/test_pod_inspector_app.py`, test `test_usage_table_two_days_and_sort`: build `days: ["2026-12-07", "2026-12-08"]` with rows `A` yesterday `1.00` today `0.50`, `B` yesterday `2.00`, and `C` yesterday `1.00` today `2.00`. Assert `head == ["Usage type", "12-07", "12-08 so far"]`, no `"Total"` column, `hasToday is True`, row order `["B", "C", "A"]`, `A`’s today cell is `"–"`, and `C` sorts before `A` on the today tie-break. Add a yesterday-only section and assert `hasToday is False`.
- [ ] `tests/test_pod_inspector_app.py`, update `test_audit_page_has_credit_summary_heading_and_note`: keep its existing credit-summary assertions, but assert the page contains the exact new heading `By usage type: yesterday and today so far`, contains `id="audit-cost-usage-period"` in that heading, and contains the exact note text `No data for today yet: Cost Explorer updates a few times a day.` in the inline script/HTML.
- [ ] `tests/test_pod_inspector_app.py`, test `test_render_audit_passes_report_today`: read `_index()` and assert the exact call strings `renderCostByService(report.cost_by_service, report.today)` and `renderCostByUsage(report.cost_by_usage_type, report.today)` appear inside the HTML.
- [ ] No new CDN, no `innerHTML` text writes, no extra API route and no dependency file change.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: PowerShell reference call
<!-- phase: 3 -->
<!-- targets: scripts/aws-cost-audit.ps1, README.md, tests/test_pod_inspector_aws.py -->
<!-- frozen: pod-inspector/audit.py, pod-inspector/index.html, pod-inspector/README.md, tests/test_pod_inspector_app.py, tests/test_pod_inspector_deploy.py -->

**Goal:** The reference PowerShell script’s `[2]` call covers yesterday and today exactly as specified, and the embedded script copy in `README.md` stays byte-consistent with it.

**Changes:**
- `scripts/aws-cost-audit.ps1`: replace call `[2]` with exactly `Show-CostBy "USAGE_TYPE" $y     $end  "[2] Yesterday and today so far by usage type (before credits)" $true`. Preserve the file’s existing CRLF line endings and its header comment lines. Leave calls `[1]` and `[3]` and all inventory checks unchanged.
- `README.md`: replace the same `[2]` line inside the `### scripts/aws-cost-audit.ps1` fenced code block with the exact new line above. Do not change the two leading comment lines, the fence, or any prose in this phase.
- `tests/test_pod_inspector_aws.py`: update `test_script_has_usage_only_filter_and_summary_commands` to assert the exact new `[2]` line is present, the old `[2] Yesterday usage by usage type (before credits)` line is absent, calls `[1]` and `[3]` are unchanged, and the file’s bytes contain `b"\r\n"`.
- `tests/test_pod_inspector_aws.py`: leave `test_script_copy_is_the_owners_script_after_two_comment_lines` as the consistency check; the `README.md` copy update above should keep it green.

**Definition of done:**
- [ ] `tests/test_pod_inspector_aws.py`, updated test `test_script_has_usage_only_filter_and_summary_commands`: reads `scripts/aws-cost-audit.ps1` as UTF-8 text and bytes. Assert exactly `Show-CostBy "USAGE_TYPE" $y     $end  "[2] Yesterday and today so far by usage type (before credits)" $true` appears, assert the old `[2]` text does not appear, assert `$end = (Get-Date).AddDays(1).ToString("yyyy-MM-dd")` and `$y     = (Get-Date).AddDays(-1).ToString("yyyy-MM-dd")` remain, and assert `b"\r\n" in pathlib.Path("scripts/aws-cost-audit.ps1").read_bytes()`. No teardown needed.
- [ ] Existing `tests/test_pod_inspector_aws.py::test_script_copy_is_the_owners_script_after_two_comment_lines` still passes, proving the `README.md` embedded script copy matches the script after its two leading comment lines.
- [ ] No source, frontend, README prose, test app or deploy test file is changed in this phase.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_aws.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: README documentation
<!-- phase: 4 -->
<!-- targets: README.md, pod-inspector/README.md, tests/test_pod_inspector_deploy.py -->
<!-- frozen: pod-inspector/audit.py, pod-inspector/index.html, scripts/aws-cost-audit.ps1, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_app.py -->

**Goal:** Both READMEs describe the side-by-side usage-type table, inclusive dates, en-dash gaps, “so far”, and today filling in as Cost Explorer updates, and their tests prove it.

**Changes:**
- `README.md`: in the `## Pod inspector` prose, change the sentence that currently says `yesterday's usage by usage type` to say the audit shows a `side-by-side usage-type table for yesterday and today so far`. Add a sentence: `Dates are inclusive: every day in a section's window gets a column, \`–\` means no amount for that day, and today is labelled **so far**; Cost Explorer updates a few times a day, so today's figures fill in.` Do not edit the fenced `scripts/aws-cost-audit.ps1` code block, which Phase 3 already updated.
- `pod-inspector/README.md`: in the `## AWS cost audit` prose, change the usage description to say it shows a `side-by-side usage-type table for yesterday and today so far`. Add: `Dates are inclusive: each section shows one column per day, \`–\` means no amount for that day, and today is labelled **so far**. Cost Explorer updates a few times a day, so today's figures fill in.` Keep the existing before-credits, three-request, IAM and adding-a-check text intact.
- `tests/test_pod_inspector_deploy.py`: update `test_readmes_document_before_credits_summary_and_three_requests` so any expected old phrase `yesterday's usage by usage type` is replaced by `side-by-side usage-type table for yesterday and today so far`. Also update any old usage phrase asserted by `test_readme_pod_inspector_documents_the_audit` if present.
- `tests/test_pod_inspector_deploy.py`: add `test_readmes_document_inclusive_dates_and_today_so_far`, reading both `README.md` and `pod-inspector/README.md` through the existing `_text(name)` helper. Assert both contain `side-by-side usage-type table for yesterday and today so far`, `Dates are inclusive`, `Cost Explorer updates a few times a day`, and the en-dash character `–`.
- No code, script or other test file changes.

**Definition of done:**
- [ ] `tests/test_pod_inspector_deploy.py`, updated `test_readmes_document_before_credits_summary_and_three_requests`: still asserts the before-credits summary and exactly 3 Cost Explorer requests, and now asserts the new usage-table phrase instead of the old yesterday-only phrase.
- [ ] `tests/test_pod_inspector_deploy.py`, new `test_readmes_document_inclusive_dates_and_today_so_far`: for both `README.md` and `pod-inspector/README.md`, `_text(name)` contains the exact strings `side-by-side usage-type table for yesterday and today so far`, `Dates are inclusive`, `Cost Explorer updates a few times a day`, and `–`.
- [ ] The Phase 3 `[2]` line remains present in the `README.md` fenced script block, so `tests/test_pod_inspector_aws.py::test_script_copy_is_the_owners_script_after_two_comment_lines` still passes in final verification.
- [ ] No dependency file, source file, script file or other test file is changed.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `_costs` could omit `days` on its error return path, which `test_run_audit_isolates_section_errors` and later frontend assumptions would catch in Phase 1 and final verification.
- The recording client could accidentally count inventory AWS calls as Cost Explorer calls; Phase 1’s `GetCostAndUsage` filter proves exactly three.
- Frontend date/gap logic could make columns disappear or mis-sort usage rows; Phase 2’s pure-function Node tests cover missing days, single-day period text and the yesterday-then-today tie-break.
- The note could be left stale or placed under the wrong table; Phase 2’s `_setTodayNote` removal and Phase 2/4 text checks catch this, with final UI inspection if needed.
- The PowerShell line’s spacing or CRLF could drift, or the embedded `README.md` copy could drift; Phase 3’s exact-line, CRLF and script-copy checks catch both.
- README prose could miss exact phrases or accidentally edit the embedded script block; Phase 4’s README tests and final full-suite script-copy test catch it.

## Open questions
None. The plan adopts the spec’s assumptions: both sorts are largest-first with stable ties, the gap character is `–`, a missing amount sorts as `0`, and `renderAudit` keeps its existing signature. It also avoids guessing new table DOM ids by reusing the table elements already held by the existing render functions.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/029-cost-audit-today-piece-1-today/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/029-cost-audit-today-piece-1-today`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

