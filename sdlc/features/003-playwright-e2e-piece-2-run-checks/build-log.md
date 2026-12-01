# Build log: 003-playwright-e2e-piece-2-run-checks

## Phase 1: Append post-seed Playwright checks to deploy job

Status: done.

Files changed:
- `.github/workflows/deploy.yaml`
- `tests/test_deploy_workflow.py`

Appended the four approved steps after `Seed database fixture (idempotent)` in the
`deploy` job, changing nothing above them: `Resolve LoadBalancer endpoint` (runs
`scripts/wait-for-endpoint.sh` with `SERVICE=video-streaming` and
`TIMEOUT_SECONDS=600` and exports `BASE_URL` through `$GITHUB_ENV`),
`Install end-to-end dependencies` (`npm ci` in `e2e/`), `Run end-to-end
deployment checks` (`npx playwright test` in `e2e/` with `BASE_URL` and the
seeded `VIDEO_ID`, no `continue-on-error`, no `if: always()`), and `Upload
Playwright report` (`if: failure()`, `actions/upload-artifact@v4`, both report
paths, 7-day retention). The `setup` and `destroy` jobs are untouched.

Appended one test to `tests/test_deploy_workflow.py`
(`test_deploy_job_runs_playwright_e2e_checks_after_seed`) asserting the four
steps exist in order after `scripts/seed-db.sh`, their required env/commands, and
that the check step can fail the job.

Commands:
- `python -m pytest tests/test_deploy_workflow.py -v` -> 6 passed

Deviation: none in the phase targets. While running the full local suite two
`tests/test_scope_guard.py` assertions fail: that guard pins `HEAD` to the
piece-1 approved tag, so it reports this phase's edits (and the epic
bookkeeping commit already on the feature branch) as out-of-scope. It is frozen
by this plan and left unchanged; it needs retirement at epic close.
