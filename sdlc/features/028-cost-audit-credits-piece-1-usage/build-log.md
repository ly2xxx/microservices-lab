# Build log: 028-cost-audit-credits-piece-1-usage

## Phase 1: Filter usage and build credit summary

- Files: `pod-inspector/audit.py`, `tests/test_pod_inspector_aws.py` (PR #212).
- Verify: `python -m pytest tests/test_pod_inspector_aws.py -v` — passed.
- Deviation: `credit_summary` reuses `cost_rows(client, "RECORD_TYPE", start, end)` (no filter) and sums its rows,
  instead of a second paging loop: the same body, paging and result, and `audit.py` keeps one Cost Explorer call
  site (`tests/test_pod_inspector_deploy.py::test_audit_actions_match_what_the_audit_calls` counts them). The
  `_CeClient` stub also forwards non-Cost-Explorer calls to the fake account. Extra test: a Free plan answer
  (usage cancelled by an equal credit) nets to 0.0.

## Phase 2: Render the credit summary safely

- Files: `pod-inspector/index.html`, `tests/test_pod_inspector_app.py` (PR #213).
- Verify: `python -m pytest tests/test_pod_inspector_app.py -v` — passed.
- Deviations: the Node-based tests skip when `node` is missing; `money` is also checked on sub-cent strings as Cost
  Explorer sends them; the summary line is bold and hidden when empty; a test checks the old `$-0.00` formatter is
  gone.

## Phase 3: Extend the PowerShell audit script

- Files: `scripts/aws-cost-audit.ps1`, `tests/test_pod_inspector_aws.py` (PR #214).
- Verify: `python -m pytest tests/test_pod_inspector_aws.py -v` — passed (34).
- Deviations: a two-line comment above `Show-CostBy` explains `$usageOnly`; a test checks the script's filter JSON is
  `audit.USAGE_ONLY`. CRLF kept (81 lines, CRLF only).

## Phase 4: Document before-credit costs and the 3-request run

- Files: `README.md`, `pod-inspector/README.md`, `tests/test_pod_inspector_deploy.py` (PR #215).
- Verify: `python -m pytest tests/test_pod_inspector_deploy.py -v` — passed; the whole suite passes (664).
- Deviations: none in behaviour; three paragraphs were rewrapped so the phrases the test looks for stay on one line.
- Checked by hand: Chromium against a fake account answering like a Free plan account (usage cancelled by credits):
  `Usage $34.50 · credits -$34.50 · you pay $0.00`, the service table shows usage (EKS $2.40/day), sub-cent amounts
  read `<$0.01`, no `$-` anywhere, no page errors.
- Not testable here: the owner's real account (Cost Explorer's record types, and that the PowerShell `--filter
  file://` call runs under Windows PowerShell).
