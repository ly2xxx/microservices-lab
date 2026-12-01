<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/playwright-e2e.md#rules-for-every-piece,docs/playwright-e2e.md#facts-the-plan-must-not-guess,docs/playwright-e2e.md#done,docs/playwright-e2e.md#piece-2-run-the-checks-at-the-end-of-the-deploy-job@52f4906 -->
## Summary
The `deploy` job in `.github/workflows/deploy.yaml` will append four post-seed steps: resolve the `video-streaming` LoadBalancer endpoint into `BASE_URL`, install the `e2e` dependencies, run the existing Playwright deployment checks with the seeded video id, and upload the Playwright report only on failure for 7 days. An appended test in `tests/test_deploy_workflow.py` will assert the check step’s `working-directory`, command, and position after `scripts/seed-db.sh`. The `setup` and `destroy` jobs and existing deploy steps remain unchanged.

## Behaviour
1. Given `.github/workflows/deploy.yaml` parses as YAML, when the `deploy` job steps are read in order, then the last four step names are exactly `Resolve LoadBalancer endpoint`, `Install end-to-end dependencies`, `Run end-to-end deployment checks`, and `Upload Playwright report`, in that order after `Seed database fixture (idempotent)`.
2. Given `python -m pytest tests/test_deploy_workflow.py -v`, when run after the test file is appended, then it reports exactly 6 passed: the five existing tests unchanged plus the new test.
3. Given the `Resolve LoadBalancer endpoint` step, when parsed, then it sets `SERVICE: video-streaming`, `TIMEOUT_SECONDS: "600"`, and runs `echo "BASE_URL=$(bash ./scripts/wait-for-endpoint.sh)" >> "$GITHUB_ENV"`.
4. Given `scripts/wait-for-endpoint.sh` is called with `SERVICE=video-streaming` and `TIMEOUT_SECONDS=600`, when the LoadBalancer ingress hostname is present, then it writes `http://<hostname>` to stdout and exits 0.
5. Given `scripts/wait-for-endpoint.sh` is called with `SERVICE=video-streaming` and `TIMEOUT_SECONDS=600`, when no LoadBalancer ingress hostname appears within 600 seconds, then it writes a timeout error to stderr and exits 1.
6. Given the `Install end-to-end dependencies` step, when parsed, then it has `working-directory: e2e` and `run: npm ci`.
7. Given the `Run end-to-end deployment checks` step, when parsed, then it has `working-directory: e2e`, `run: npx playwright test`, `env.BASE_URL` as `${{ env.BASE_URL }}`, `env.VIDEO_ID` as `5d9e690ad76fe06a3d7ae416`, and neither `continue-on-error` nor `if: always()`.
8. Given the `Run end-to-end deployment checks` step exits non-zero, when the deploy job proceeds, then the job fails because the step has no `continue-on-error` and no `if: always()`.
9. Given the `Upload Playwright report` step, when parsed, then it has `if: failure()`, `uses: actions/upload-artifact@v4`, artifact name `playwright-report`, paths `e2e/playwright-report` and `e2e/test-results`, and `retention-days: 7`.
10. Given the e2e checks pass, when the deploy job completes, then the `Upload Playwright report` step does not execute because its condition is `if: failure()`.
11. Given the appended test in `tests/test_deploy_workflow.py`, when it runs, then it asserts that `Run end-to-end deployment checks` exists, contains `working-directory: e2e` and `run: npx playwright test`, and occurs after `scripts/seed-db.sh`.

## Interfaces
**`.github/workflows/deploy.yaml`** — append to `jobs.deploy.steps` after `Seed database fixture (idempotent)`, changing nothing before it:

- `name: Resolve LoadBalancer endpoint`
  - `env.SERVICE: video-streaming`
  - `env.TIMEOUT_SECONDS: "600"`
  - `run: echo "BASE_URL=$(bash ./scripts/wait-for-endpoint.sh)" >> "$GITHUB_ENV"`
- `name: Install end-to-end dependencies`
  - `working-directory: e2e`
  - `run: npm ci`
- `name: Run end-to-end deployment checks`
  - `working-directory: e2e`
  - `env.BASE_URL: ${{ env.BASE_URL }}`
  - `env.VIDEO_ID: 5d9e690ad76fe06a3d7ae416`
  - `run: npx playwright test`
  - no `continue-on-error`; no `if: always()`
- `name: Upload Playwright report`
  - `if: failure()`
  - `uses: actions/upload-artifact@v4`
  - `with.name: playwright-report`
  - `with.path: "e2e/playwright-report\ne2e/test-results"`
  - `with.retention-days: 7`

**`scripts/wait-for-endpoint.sh`** — existing, unchanged, invoked by the first new step:

- Environment parameters: `SERVICE` required; `NAMESPACE` optional, default `default`; `TIMEOUT_SECONDS` optional, default `600`; `INTERVAL_SECONDS` optional, default `15`.
- No positional parameters.
- Success: writes `http://<hostname>` to stdout, exits `0`.
- Missing `SERVICE`: exits `2`.
- `kubectl` failure or timeout: exits `1` and writes an error to stderr.

**`tests/test_deploy_workflow.py`** — append one pytest test function with no parameters and no return value (function name not prescribed; see Open questions). It uses the existing `workflow_text()` and `steps(text)` helpers or equivalent file text reads to assert:

- the step `Run end-to-end deployment checks` exists;
- that step contains `working-directory: e2e`;
- that step contains `run: npx playwright test`;
- the text position of that step is after `scripts/seed-db.sh`.

## Out of scope
- Changing application code, Kubernetes manifests, Terraform, database fixtures, `e2e/` specs, `e2e/playwright.config.js`, or existing scripts.
- Changing any existing deploy-job step, the `setup` job, or the `destroy` job.
- Adding browser binaries, running `npx playwright install`, or introducing dependencies other than the existing `@playwright/test`.
- Producing artifacts on success.
- Requiring a real AWS cluster for local verification.
- Changing the existing Playwright retry behaviour.

## Open questions
- The approved design does not name the appended Python test function. Assumption: it is a new zero-argument pytest test function in `tests/test_deploy_workflow.py`, and no external contract depends on its name.
- The approved `Resolve LoadBalancer endpoint` command uses command substitution inside `echo`; in Bash that may not propagate a non-zero exit from `scripts/wait-for-endpoint.sh` to the step. The spec follows the approved command verbatim and assumes the wait script’s non-zero exit is intended to fail the resolve step.
- The approved design names the preceding step `Seed database fixture (idempotent)`, while the facts summary abbreviates it as `Seed database fixture`. Assumption: the actual deploy-job step name includes `(idempotent)`.
- `Rules for every piece` limits edits to existing files to `.gitignore` and appended `deploy.yaml` steps, while the intent and Piece 2 explicitly require appending a test to `tests/test_deploy_workflow.py`. Assumption: the explicit Piece 2 test-file append is permitted.
