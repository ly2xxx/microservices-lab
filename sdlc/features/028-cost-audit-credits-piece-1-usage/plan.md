<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/cost-audit-credits.md#rules-for-every-piece,docs/cost-audit-credits.md#facts-the-plan-must-not-guess,docs/cost-audit-credits.md#piece-1@5ef2c3d -->
## Approach
Add an optional Cost Explorer filter and a `RECORD_TYPE` summary to `audit.py`, render that summary with safe money formatting in `index.html`, extend the PowerShell reference script with the same filter and summary call, then update both READMEs; every step is pinned by offline pytest checks of request bodies, report shape, page text, script bytes, and README text.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The daily service and usage-type cost tables exclude credit and refund records, so the amounts shown are usage before credits. | 1, 2, 3, 4, 5 | Phase 1 |
| The audit report includes a credit summary for the service-cost window with usage (all non-credit/non-refund amounts), credits, refunds and net, each rounded to four places, plus its own error; on failure those four numbers are `0.0` and the cost tables still render. | 6, 7, 8, 9, 10 | Phase 1 |
| The page shows the credit summary above the service table as `Usage $U · credits -$C · refunds -$R · you pay $N` (refunds only when non-zero), formats money as `$0.00` for exact zero, `<$0.01` for small non-zero values, and `-$1.23` for negatives without ever producing `$-`, renames the service heading to “Daily usage by service before credits, USD”, and notes that a run makes 3 Cost Explorer requests ($0.03). | 11, 12, 13, 14, 15, 16, 17, 18, 19, 20 | Phase 2 |
| The PowerShell audit script reports service and usage-type costs before credits, adds the usage/credits/refunds report, and keeps its CRLF line endings and two header lines. | 22, 23, 24 | Phase 3 |
| The READMEs say costs are before credits, describe the summary line, and say a run makes 3 Cost Explorer requests; tests cover the filters, grouping, summary rounding, local error, page text, and the script commands. | 21, 25, 26; tests in Phases 1–3 cover 1–24 | Phase 1, Phase 2, Phase 3, Phase 4 |
| The existing tests still pass. | 25, 26 | Phase 1, Phase 2, Phase 3, Phase 4 |

## Phase 1: Filter usage and build credit summary

<!-- phase: 1 -->
<!-- targets: pod-inspector/audit.py, tests/test_pod_inspector_aws.py -->
<!-- frozen: pod-inspector/index.html, scripts/aws-cost-audit.ps1, README.md, pod-inspector/README.md, tests/test_pod_inspector_app.py, tests/test_pod_inspector_deploy.py, terraform/iam.tf -->

**Goal:** Cost Explorer service/usage-type calls carry the credit/refund exclusion, and `run_audit` returns a local-error `credit_summary` for the service window.

**Changes:**
- `pod-inspector/audit.py`: add the constant below directly after `CE_TARGET`:
  ```python
  USAGE_ONLY = {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}
  ```
- `pod-inspector/audit.py`: change `cost_rows` to:
  ```python
  def cost_rows(client, group_by, start, end, filter=None) -> list:
  ```
  Keep the existing body fields exactly (`TimePeriod`, `Granularity: "DAILY"`, `Metrics: ["UnblendedCost"]`, `GroupBy: [{"Type": "DIMENSION", "Key": group_by}]`), add `body["Filter"] = filter` only when `filter is not None`, and when paging use `body = {**body, "NextPageToken": token}` so the same `Filter` remains on later pages. Keep returning `[{"date": str, "key": str, "amount": str}]` and omit zero amounts.
- `pod-inspector/audit.py`: change `_costs` to:
  ```python
  def _costs(client, group_by, start: date, end: date, filter=None) -> dict:
  ```
  Forward `filter=filter` to `cost_rows`; keep its existing `try`/`except` shape and return `{"start": str, "end": str, "rows": list, "error": str | None}`.
- `pod-inspector/audit.py`: add:
  ```python
  def credit_summary(client, start: date, end: date) -> dict:
      usage = credits = refunds = net = 0.0
      body = {
          "TimePeriod": {"Start": _iso(start), "End": _iso(end)},
          "Granularity": "DAILY",
          "Metrics": ["UnblendedCost"],
          "GroupBy": [{"Type": "DIMENSION", "Key": "RECORD_TYPE"}],
      }
      while True:
          page = client.json("ce", "us-east-1", CE_TARGET, body)
          for result in page.get("ResultsByTime", []):
              for group in result.get("Groups", []):
                  key = group["Keys"][0]
                  amount = float(group["Metrics"]["UnblendedCost"]["Amount"])
                  net += amount
                  if key == "Credit":
                      credits += amount
                  elif key == "Refund":
                      refunds += amount
                  else:
                      usage += amount
          token = page.get("NextPageToken")
          if not token:
              break
          body = {**body, "NextPageToken": token}
      return {
          "usage": round(usage, 4),
          "credits": round(credits, 4),
          "refunds": round(refunds, 4),
          "net": round(net, 4),
      }
  ```
  This body has no `"Filter"` key.
- `pod-inspector/audit.py`: in `run_audit(client, regions, today)`, compute `service_start = today - timedelta(days=8)`, `service_end = today + timedelta(days=1)`, `usage_start = today - timedelta(days=1)`, `usage_end = today`; call `_costs(..., USAGE_ONLY)` for both `cost_by_service` and `cost_by_usage_type`. Then build the summary:
  ```python
  service = _costs(client, "SERVICE", service_start, service_end, USAGE_ONLY)
  usage = _costs(client, "USAGE_TYPE", usage_start, usage_end, USAGE_ONLY)
  try:
      numbers = credit_summary(client, service_start, service_end)
      summary = {"start": service["start"], "end": service["end"], **numbers, "error": None}
  except Exception as exc:
      summary = {
          "start": service["start"],
          "end": service["end"],
          "usage": 0.0,
          "credits": 0.0,
          "refunds": 0.0,
          "net": 0.0,
          "error": str(exc),
      }
  ```
  Return `cost_by_service=service`, `cost_by_usage_type=usage`, and `"credit_summary": summary`; keep the existing `generated`, `regions`, `identity`, `inventory` keys and signature unchanged.
- `tests/test_pod_inspector_aws.py`: add a tiny local CE stub for direct tests:
  ```python
  class _CeClient:
      def __init__(self, pages):
          self.pages = list(pages)
          self.bodies = []
      def json(self, service, region, target, body):
          self.bodies.append(body)
          return self.pages.pop(0)
  ```
  Use it for request-body and summary tests.
- `tests/test_pod_inspector_aws.py`: update `test_cost_rows_pages_and_omits_zero` to assert the unfiltered body has no `"Filter"` key, add a filtered call with `audit.USAGE_ONLY`, and assert both pages keep the same `Filter` and the second page keeps `NextPageToken`.
- `tests/test_pod_inspector_aws.py`: add `test_credit_summary_sums_rounds_and_groups` with one page whose groups are `Usage 1.23456`, `Tax 0.5`, `Credit -0.3`, `Refund -0.2`; assert the request has no `Filter`, has `GroupBy == [{"Type": "DIMENSION", "Key": "RECORD_TYPE"}]`, and returns exactly `{"usage": 1.7346, "credits": -0.3, "refunds": -0.2, "net": 1.2346}`.
- `tests/test_pod_inspector_aws.py`: add `test_credit_summary_missing_credit_and_refund` with only `Usage 1.0` and `Tax 0.5`; assert `credits == 0.0`, `refunds == 0.0`, `usage == 1.5`, `net == 1.5`.
- `tests/test_pod_inspector_aws.py`: update `test_run_audit_report_shape_and_dates` so the report key set includes `"credit_summary"`, and assert `credit_summary["start"] == cost_by_service["start"]`, `credit_summary["end"] == cost_by_service["end"]`, `credit_summary["error"] is None`, and all four numbers are floats.
- `tests/test_pod_inspector_aws.py`: add `test_run_audit_cost_sections_send_usage_only` using a wrapper client that delegates non-CE calls to `_client(fake)` and records each CE `body`; return `{"ResultsByTime": []}` for every CE call. Assert `bodies[0]["Filter"] == audit.USAGE_ONLY`, `bodies[1]["Filter"] == audit.USAGE_ONLY`, `"Filter" not in bodies[2]`, and `bodies[2]["GroupBy"] == [{"Type": "DIMENSION", "Key": "RECORD_TYPE"}]`.
- `tests/test_pod_inspector_aws.py`: add `test_run_audit_summary_error_is_local` with a wrapper client that raises `RuntimeError("denied")` only on the third CE call and returns a one-group page for the first two CE calls. Assert `credit_summary == {"start": "2026-11-30", "end": "2026-12-09", "usage": 0.0, "credits": 0.0, "refunds": 0.0, "net": 0.0, "error": "denied"}` for `today=date(2026, 12, 8)`, and that `cost_by_service["error"] is None`, `cost_by_usage_type["error"] is None`, with rows still present.

**Definition of done:**
- [ ] `tests/test_pod_inspector_aws.py`, `test_cost_rows_pages_and_omits_zero`: proves behaviours 1, 3 and 4 by exact body-key checks, filtered paging, and zero omission.
- [ ] `tests/test_pod_inspector_aws.py`, `test_credit_summary_sums_rounds_and_groups`: proves behaviours 6 and 7 with the exact `RECORD_TYPE` body and rounded `{"usage": 1.7346, "credits": -0.3, "refunds": -0.2, "net": 1.2346}` result.
- [ ] `tests/test_pod_inspector_aws.py`, `test_credit_summary_missing_credit_and_refund`: proves behaviour 8.
- [ ] `tests/test_pod_inspector_aws.py`, `test_run_audit_report_shape_and_dates`: proves behaviour 9 and the updated exact report key set.
- [ ] `tests/test_pod_inspector_aws.py`, `test_run_audit_cost_sections_send_usage_only`: proves behaviours 5 and 6 from `run_audit`.
- [ ] `tests/test_pod_inspector_aws.py`, `test_run_audit_summary_error_is_local`: proves behaviour 10, including untouched cost sections and zeroed summary on failure.
- [ ] `python -m pytest tests/test_pod_inspector_aws.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_aws.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Render the credit summary safely

<!-- phase: 2 -->
<!-- targets: pod-inspector/index.html, tests/test_pod_inspector_app.py -->
<!-- frozen: pod-inspector/audit.py, scripts/aws-cost-audit.ps1, README.md, pod-inspector/README.md, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_deploy.py, terraform/iam.tf -->

**Goal:** The audit page shows the credit summary above the service table, formats money without `$-`, and keeps cost tables visible when the summary errors.

**Changes:**
- `pod-inspector/index.html`: replace `money(value)` with exactly:
  ```javascript
  function money(value) {
    const n = Number(value);
    if (n === 0) return "$0.00";
    if (Math.abs(n) < 0.005) return "<$0.01";
    const sign = n < 0 ? "-" : "";
    return sign + "$" + Math.abs(n).toFixed(2);
  }
  ```
- `pod-inspector/index.html`: add these two helpers near `renderAudit`:
  ```javascript
  function creditSummaryText(creditSummary) {
    if (!creditSummary) return "";
    if (creditSummary.error) return creditSummary.error;
    const parts = ["Usage " + money(creditSummary.usage), "credits " + money(creditSummary.credits)];
    if (creditSummary.refunds !== 0) parts.push("refunds " + money(creditSummary.refunds));
    parts.push("you pay " + money(creditSummary.net));
    return parts.join(" · ");
  }

  function renderCreditSummary(creditSummary) {
    const element = document.getElementById("audit-credit-summary");
    if (element) element.textContent = creditSummaryText(creditSummary);
  }
  ```
- `pod-inspector/index.html`: in `renderAudit(report)`, keep the existing calls to `renderCostByService(report.cost_by_service)` and `renderCostByUsage(report.cost_by_usage_type)`, then call `renderCreditSummary(report.credit_summary);`. The summary call must not be inside an error branch and must not replace the cost renderers.
- `pod-inspector/index.html`: insert `<p id="audit-credit-summary"></p>` in the cost-by-service `<section>`, above the `#audit-cost-service` table and after `#audit-cost-service-error`.
- `pod-inspector/index.html`: change the service heading text to exactly `Daily usage by service before credits, USD`, keeping `id="audit-cost-service-period"`.
- `pod-inspector/index.html`: replace the `#audit-note` paragraph with:
  ```html
  <p id="audit-note">Cost Explorer charges $0.01 per request; a run makes 3 Cost Explorer requests ($0.03). Results are cached for one hour; Refresh audit runs it again.</p>
  ```
- `tests/test_pod_inspector_app.py`: add missing imports `json`, `re`, `subprocess` if not already present. Add helper:
  ```python
  def _js_function(html: str, name: str) -> str:
      match = re.search(r"function " + re.escape(name) + r"\([^)]*\) \{.*?\n\}", html, re.S)
      assert match, name
      return match.group(0)
  ```
- `tests/test_pod_inspector_app.py`: add `test_money_and_credit_summary_text` that reads `_index()`, extracts `money`, `creditSummaryText`, and runs a Node script with `subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)`. Assert `money` outputs `["$0.00", "<$0.01", "<$0.01", "$0.01", "-$0.01", "-$1.23", "$1.23"]` for `[0, 0.004, -0.004, 0.005, -0.005, -1.23, 1.23]`, assert none contains `"$-"`, and assert `creditSummaryText` returns the exact lines from behaviours 16, 17 and 18.
- `tests/test_pod_inspector_app.py`: add `test_render_credit_summary_writes_element_text` that extracts `money`, `creditSummaryText`, and `renderCreditSummary`, supplies a fake `document.getElementById` returning one `{textContent: ""}` object for `"audit-credit-summary"`, calls `renderCreditSummary` for the non-zero-refund, zero-refund and error summaries, and asserts the captured `textContent` values are exactly the expected strings.
- `tests/test_pod_inspector_app.py`: add `test_render_audit_wires_credit_summary_and_keeps_cost_sections` that asserts the page text contains `renderCostByService(report.cost_by_service)`, `renderCostByUsage(report.cost_by_usage_type)`, and `renderCreditSummary(report.credit_summary)`.
- `tests/test_pod_inspector_app.py`: add `test_audit_page_has_credit_summary_heading_and_note` that asserts `html.index('id="audit-credit-summary"') < html.index('id="audit-cost-service"')`, asserts `"Daily usage by service before credits, USD" in html`, asserts `id="audit-cost-service-period"` remains, and extracts the `#audit-note` text and asserts it contains `3 Cost Explorer requests` and `$0.03`.

**Definition of done:**
- [ ] `tests/test_pod_inspector_app.py`, `test_money_and_credit_summary_text`: proves behaviours 11–15 and the summary text construction for 16–18 by executing the extracted page functions with Node.
- [ ] `tests/test_pod_inspector_app.py`, `test_render_credit_summary_writes_element_text`: proves behaviours 16–18 through the real `renderCreditSummary` DOM write.
- [ ] `tests/test_pod_inspector_app.py`, `test_render_audit_wires_credit_summary_and_keeps_cost_sections`: proves the summary is wired into `renderAudit` and the cost renderers remain called.
- [ ] `tests/test_pod_inspector_app.py`, `test_audit_page_has_credit_summary_heading_and_note`: proves behaviours 19 and 20 and the summary element position above the service table.
- [ ] `python -m pytest tests/test_pod_inspector_app.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Extend the PowerShell audit script

<!-- phase: 3 -->
<!-- targets: scripts/aws-cost-audit.ps1, tests/test_pod_inspector_aws.py -->
<!-- frozen: pod-inspector/audit.py, pod-inspector/index.html, README.md, pod-inspector/README.md, tests/test_pod_inspector_app.py, tests/test_pod_inspector_deploy.py, terraform/iam.tf -->

**Goal:** The reference PowerShell script filters service/usage-type costs by `RECORD_TYPE` and adds the usage/credits/refunds report while preserving CRLF and its header lines.

**Changes:**
- `scripts/aws-cost-audit.ps1`: preserve the file’s CRLF line endings. Keep the first two header comment lines exactly and keep line 3 as the owner’s first line:
  ```text
  # aws-cost-audit.ps1 - final: JSON output + compact parsing, no wide tables, no pager
  ```
- `scripts/aws-cost-audit.ps1`: replace `Show-CostBy` with the fifth `$usageOnly` parameter and these exact branches:
  ```powershell
  function Show-CostBy($groupKey, $from, $to, $title, $usageOnly) {
    Write-Host ""
    Write-Host "=== $title ($from -> $to) ===" -ForegroundColor Cyan
    $tmp = Join-Path $env:TEMP "ce-$groupKey.json"
    if ($usageOnly) {
      $filterFile = "$env:TEMP\ce-filter.json"
      '{"Not":{"Dimensions":{"Key":"RECORD_TYPE","Values":["Credit","Refund"]}}}' | Out-File -FilePath $filterFile -Encoding ascii
      aws ce get-cost-and-usage --region us-east-1 --no-cli-pager --output json `
        --time-period "Start=$from,End=$to" --granularity DAILY --metrics UnblendedCost `
        --group-by "Type=DIMENSION,Key=$groupKey" --filter "file://$filterFile" | Out-File -FilePath $tmp -Encoding utf8
    } else {
      aws ce get-cost-and-usage --region us-east-1 --no-cli-pager --output json `
        --time-period "Start=$from,End=$to" --granularity DAILY --metrics UnblendedCost `
        --group-by "Type=DIMENSION,Key=$groupKey" | Out-File -FilePath $tmp -Encoding utf8
    }
    $j = Get-Content $tmp -Raw | ConvertFrom-Json
    "{0,-12} {1,-48} {2,10}" -f "DATE", $groupKey, "COST(USD)"
    "{0,-12} {1,-48} {2,10}" -f "----", ("-" * 48), "---------"
    foreach ($day in $j.ResultsByTime) {
      $d = $day.TimePeriod.Start
      foreach ($g in $day.Groups) {
        $amt = [double]$g.Metrics.UnblendedCost.Amount
        if ($amt -ne 0) {
          "{0,-12} {1,-48} {2,10:F2}" -f $d, $g.Keys[0], $amt
        }
      }
    }
  }
  ```
- `scripts/aws-cost-audit.ps1`: replace the two existing `Show-CostBy` calls and add the summary call exactly as:
  ```powershell
  Show-CostBy "SERVICE"    $start $end  "[1] Daily usage by service (before credits)" $true
  Show-CostBy "USAGE_TYPE" $y     $today "[2] Yesterday usage by usage type (before credits)" $true
  Show-CostBy "RECORD_TYPE" $start $end "[3] Usage, credits and refunds" $false
  ```
- `tests/test_pod_inspector_aws.py`: update `test_script_copy_is_the_owners_script_after_two_comment_lines` to keep its existing line-3/owner-command assertions and add byte-level CRLF checks:
  ```python
  raw = (pathlib.Path(__file__).resolve().parents[1] / "scripts/aws-cost-audit.ps1").read_bytes()
  assert b"\r\n" in raw
  assert b"\n" not in raw.replace(b"\r\n", b"")
  text = raw.decode("utf-8")
  assert '{"Not":{"Dimensions":{"Key":"RECORD_TYPE","Values":["Credit","Refund"]}}}' in text
  assert "$env:TEMP\\ce-filter.json" in text
  assert "Out-File -FilePath $filterFile -Encoding ascii" in text
  assert '--filter "file://$filterFile"' in text
  ```
- `tests/test_pod_inspector_aws.py`: add `test_script_has_usage_only_filter_and_summary_commands` that asserts the script text contains the three exact calls from the change above.

**Definition of done:**
- [ ] `tests/test_pod_inspector_aws.py`, updated `test_script_copy_is_the_owners_script_after_two_comment_lines`: proves behaviours 22 and 24, including the exact filter JSON, `Out-File -Encoding ascii`, `$env:TEMP\ce-filter.json`, `--filter "file://$filterFile"`, CRLF-only line endings, and the first two header lines.
- [ ] `tests/test_pod_inspector_aws.py`, `test_script_has_usage_only_filter_and_summary_commands`: proves behaviour 23 by the exact `[1]`, `[2]` and `[3]` calls with `$true`, `$true`, `$false` and `RECORD_TYPE`.
- [ ] `python -m pytest tests/test_pod_inspector_aws.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_aws.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Document before-credit costs and the 3-request run

<!-- phase: 4 -->
<!-- targets: README.md, pod-inspector/README.md, tests/test_pod_inspector_deploy.py -->
<!-- frozen: pod-inspector/audit.py, pod-inspector/index.html, scripts/aws-cost-audit.ps1, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_app.py, terraform/iam.tf -->

**Goal:** Both READMEs state costs are before credits, describe the summary line with refunds only when non-zero, and state a run makes 3 Cost Explorer requests ($0.03).

**Changes:**
- `README.md` under `## Pod inspector`: keep the existing paragraph, but add these exact facts: costs are before credits; the summary line is `Usage … · credits … · refunds … · you pay …` with refunds only when non-zero; a run makes 3 Cost Explorer requests ($0.03). Keep the existing `$0.01 per request` sentence if present.
- `pod-inspector/README.md` under `## AWS cost audit`: make the same additions: costs are before credits, the summary line `Usage … · credits … · refunds … · you pay …` with refunds only when non-zero, and a run makes 3 Cost Explorer requests ($0.03). Keep the existing cache and `$0.01 per request` wording.
- `tests/test_pod_inspector_deploy.py`: add `test_readmes_document_before_credits_summary_and_three_requests`:
  ```python
  def test_readmes_document_before_credits_summary_and_three_requests():
      root = pathlib.Path(__file__).resolve().parents[1]
      root_readme = (root / "README.md").read_text(encoding="utf-8")
      start = root_readme.index("## Pod inspector")
      end = root_readme.find("\n## ", start + 1)
      section = root_readme[start:end if end != -1 else None]
      inspector_readme = (root / "pod-inspector/README.md").read_text(encoding="utf-8")
      for text in (section, inspector_readme):
          assert "before credits" in text.lower()
          assert "Usage" in text
          assert "credits" in text
          assert "refunds" in text
          assert "you pay" in text
          assert "refunds only when non-zero" in text.lower()
          assert "3 Cost Explorer requests" in text
          assert "$0.03" in text
  ```

**Definition of done:**
- [ ] `tests/test_pod_inspector_deploy.py`, `test_readmes_document_before_credits_summary_and_three_requests`: proves behaviour 21 for the root `## Pod inspector` section and `pod-inspector/README.md`.
- [ ] `python -m pytest tests/test_pod_inspector_deploy.py -v` exits `0`, including the existing no-new-IAM/action checks.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Backend filtering could change unfiltered request bodies or drop the `Filter` on later pages; Phase 1’s exact body and paging tests catch this.
- A summary failure could accidentally blank the service/usage tables; Phase 1’s local-error test and Phase 2’s renderer wiring checks catch this.
- `money` could produce `$-` or mishandle small values; Phase 2’s Node execution of `money` and `creditSummaryText` catches this.
- PowerShell edits can silently change CRLF or line 3; Phase 3’s byte-level checks catch this.
- README edits could break existing audit text assertions; Phase 4’s deploy tests plus the final full-suite run catch this.
- No new IAM action is added; the existing deploy test that matches audit actions to the role runs in Phase 4 and final verification.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/028-cost-audit-credits-piece-1-usage/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/028-cost-audit-credits-piece-1-usage`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

