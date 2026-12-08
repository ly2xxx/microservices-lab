# Build log: 029-cost-audit-today-piece-1-today

## Phase 1: Backend inclusive days and today

- Files: `pod-inspector/audit.py`, `tests/test_pod_inspector_aws.py` (PR #222).
- Verify: `python -m pytest tests/test_pod_inspector_aws.py -v` — passed (38).
- Deviations: the three-request check uses the existing `_CeClient` recorder (it records every Cost Explorer body;
  the plan's `target == "GetCostAndUsage"` filter would match nothing, the target is
  `AWSInsightsIndexService.GetCostAndUsage`), in its own test. Extra test: `days` on the error path.

## Phase 2: Inclusive frontend tables and today note

- Files: `pod-inspector/index.html`, `tests/test_pod_inspector_app.py` (PR #223).
- Verify: `python -m pytest tests/test_pod_inspector_app.py -v` — passed (96).
- Deviations: grouping is one shared `groupRows`, and painting one `paintTable`; the today note is not added when
  the section shows an error. `test_render_audit_wires_credit_summary_and_keeps_cost_sections` (from the credits epic)
  pinned the one-argument calls and now expects `report.today` too. The usage-table test gives row A no amount
  for today (the plan's text had both "today 0.50" and "A's today cell is –"); the order stays B, C, A.

## Phase 3: PowerShell reference call

- Files: `scripts/aws-cost-audit.ps1`, `tests/test_pod_inspector_aws.py` (PR #224).
- Verify: `python -m pytest tests/test_pod_inspector_aws.py -v` — passed (39).
- Deviation: `README.md` has no copy of the script (the plan assumed a fenced copy), so only the script changed; CRLF
  kept.

## Phase 4: README documentation

- Files: `README.md`, `pod-inspector/README.md`, `tests/test_pod_inspector_deploy.py` (PR #225).
- Verify: `python -m pytest tests/test_pod_inspector_deploy.py -v` — passed; the whole suite passes (675).
- Deviations: "the last 8 days" now reads "the last 8 days and today so far", and the summary covers "the same
  days"; the new test also checks the old "yesterday's usage by usage type" phrase is gone.
- Checked by hand: Chromium against a fake account with no service rows for today and some usage-type rows for
  today: the service table has all 9 days (11-30 … "12-08 so far", "–" for gaps) with the heading "2026-11-30 to
  2026-12-08 (today so far)" and the no-data note; the usage table shows 12-07 and "12-08 so far" side by side,
  sorted by yesterday; no page errors.
- Not testable here: the owner's account (when Cost Explorer first shows today's rows).
