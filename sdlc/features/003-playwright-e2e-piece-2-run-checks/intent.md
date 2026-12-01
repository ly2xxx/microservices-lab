<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/playwright-e2e.md#rules-for-every-piece,docs/playwright-e2e.md#facts-the-plan-must-not-guess,docs/playwright-e2e.md#done,docs/playwright-e2e.md#piece-2-run-the-checks-at-the-end-of-the-deploy-job@05a9781 -->
# Intent: Run Playwright E2E Checks in the Deploy Job

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem

Maintainers deploying this stack currently have no automatic proof that the public video route works after the deploy job seeds the database. The job can finish even if the `video-streaming` LoadBalancer never exposes a host or the deployment checks would fail, so a broken deployment is discovered later by manual inspection rather than by the pipeline.

## Outcome

After a deployment happens, the `deploy` job verifies itself: it waits for the `video-streaming` LoadBalancer to expose a host, runs the existing Playwright deployment checks against that host with the seeded video id, and keeps the Playwright report when the checks fail. The check step is fail-fast, so an unhealthy deployment fails the job; the report is retained for 7 days. The change belongs in `.github/workflows/deploy.yaml` and is covered by an appended test in `tests/test_deploy_workflow.py`. The checks use the existing request-based Playwright suite with its single transient-error retry, no browser binaries and no new dependencies, and the `setup` and `destroy` jobs are untouched.

## Done when

- The four new steps are the last four in the `deploy` job — resolve the LoadBalancer endpoint, install e2e dependencies, run the e2e deployment checks, and upload the Playwright report — and no existing step's name, order or body changed.
- Resolving the endpoint waits for the `video-streaming` LoadBalancer ingress host by polling every 15 s for up to 600 s and fails if no host appears.
- The e2e check step runs `npx playwright test` in `e2e/` with `BASE_URL` and `VIDEO_ID=5d9e690ad76fe06a3d7ae416`; it has no `continue-on-error` or `if: always()`, so an e2e failure fails the job, and artifacts are uploaded only on failure with 7-day retention.
- The appended workflow test asserts that the e2e check step exists, uses `working-directory: e2e` and `run: npx playwright test`, and appears after `scripts/seed-db.sh`; `python -m pytest tests/test_deploy_workflow.py -v` reports 6 passed (the existing 5 unchanged plus the new one).
- The workflow parses as YAML, and a manual run with `action=deploy` shows the checks running and failing when `BASE_URL` is unreachable, verified by inspecting the step log rather than by a real failing deployment.
- The existing tests still pass.

## Not in scope

- Changing application code, Kubernetes manifests, Terraform, database fixtures, or existing scripts.
- Changing any existing deploy-job step, the `setup` job, or the `destroy` job.
- Writing or changing the Playwright specs, adding browser binaries, or introducing dependencies other than the existing `@playwright/test`.
- Requiring a real AWS cluster for local verification, or producing artifacts on success.

## Open questions

None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/playwright-e2e.md#rules-for-every-piece`
- `docs/playwright-e2e.md#facts-the-plan-must-not-guess`
- `docs/playwright-e2e.md#done`
- `docs/playwright-e2e.md#piece-2-run-the-checks-at-the-end-of-the-deploy-job`

