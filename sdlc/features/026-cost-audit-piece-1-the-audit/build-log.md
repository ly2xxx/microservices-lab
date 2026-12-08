# Build log: 026-cost-audit-piece-1-the-audit

## Phase 1: AWS SigV4 client and credentials

- Files: `pod-inspector/aws.py`, `tests/test_pod_inspector_aws.py` (PR #197).
- Verify: `python -m pytest tests/test_pod_inspector_aws.py -v` — passed (14).
- Deviations: none in behaviour. A connection failure is `AwsError(0, "ConnectionError", …)`; a body that is not
  XML/JSON is `InvalidResponse`. Extra tests: the session-token header is signed, an unreachable endpoint, and
  Cost Explorer signed for `us-east-1` from any region.

## Phase 2: Audit checks and report assembly

- Files: `pod-inspector/audit.py`, `tests/test_pod_inspector_aws.py` (PR #198).
- Verify: `python -m pytest tests/test_pod_inspector_aws.py -v` — passed (27).
- Deviations: records are selected by direct-child paths (`_path`) so nested `item`s (security groups, tags) are
  not mistaken for instances; ELB paging reads `NextMarker` inside the result. Extra test: with no credentials every
  section carries the error and no request is sent.

## Phase 3: `/api/audit`, cache, refresh, login, and regions

- Files: `pod-inspector/app.py`, `tests/test_pod_inspector_app.py` (PR #199).
- Verify: `python -m pytest tests/test_pod_inspector_app.py tests/test_pod_inspector_deploy.py -v` — passed.
- Deviations: an `audit()` that raises (not expected: `run_audit` keeps errors per section) answers 502 instead of
  dropping the connection; the cache test also moves the clock past 3600 s. `AUDIT_CACHE_SECONDS = 3600` is a
  module constant.

## Phase 4: Audit view in `index.html`

- Files: `pod-inspector/index.html`, `tests/test_pod_inspector_app.py` (PR #200).
- Verify: `python -m pytest tests/test_pod_inspector_app.py tests/test_pod_inspector_deploy.py -v` — passed; the
  whole suite passes (632).
- Deviations: the namespace controls hide in the audit view; `[hidden]` is forced to `display: none` (the grid
  layout overrode it); the pods table's phone rule is scoped to `#pods`; a status line shows when the report was
  made and whether it came from the cache; idle Elastic IPs are highlighted. Extra test: no `innerHTML`.
- Checked by hand: Chromium (Playwright), 1280 px dark and 390 px light, the real `app.py` → `audit.py` → `aws.py`
  against a fake AWS account and a fake Kubernetes API: Run audit fills identity, the service × date table with
  totals, usage types and 7 checks per region; a second Run uses the cache; checks expand to tables; no console
  errors.
- Not in this plan (the plan marked it NOT COVERED: the script's bytes were not in the documents):
  `scripts/aws-cost-audit.ps1` follows in its own pull request into the epic branch.
- Not testable here: real AWS (Pod Identity, Cost Explorer, regions not enabled); piece 2 deploys the role.
