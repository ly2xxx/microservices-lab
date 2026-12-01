<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/playwright-e2e.md#rules-for-every-piece,docs/playwright-e2e.md#facts-the-plan-must-not-guess,docs/playwright-e2e.md#done,docs/playwright-e2e.md#piece-2-run-the-checks-at-the-end-of-the-deploy-job@0ca3aa3 -->
## Approach
Append the four approved post-seed steps to the `deploy` job without touching any existing workflow line, reuse the existing `scripts/wait-for-endpoint.sh` and `e2e/` project unchanged, and append one zero-argument pytest test that reads the workflow text and proves the new check step’s location and required fields.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The four new steps are the last four in the `deploy` job — resolve the LoadBalancer endpoint, install e2e dependencies, run the e2e deployment checks, and upload the Playwright report — and no existing step's name, order or body changed. | 1, 3, 6, 7, 9 | Phase 1 |
| Resolving the endpoint waits for the `video-streaming` LoadBalancer ingress host by polling every 15 s for up to 600 s and fails if no host appears. | 3, 4, 5 | Phase 1 |
| The e2e check step runs `npx playwright test` in `e2e/` with `BASE_URL` and `VIDEO_ID=5d9e690ad76fe06a3d7ae416`; it has no `continue-on-error` or `if: always()`, so an e2e failure fails the job, and artifacts are uploaded only on failure with 7-day retention. | 7, 8, 9, 10 | Phase 1 |
| The appended workflow test asserts that the e2e check step exists, uses `working-directory: e2e` and `run: npx playwright test`, and appears after `scripts/seed-db.sh`; `python -m pytest tests/test_deploy_workflow.py -v` reports 6 passed. | 2, 11 | Phase 1 |
| The workflow parses as YAML, and a manual run with `action=deploy` shows the checks running and failing when `BASE_URL` is unreachable, verified by inspecting the step log rather than by a real failing deployment. | 1, 7, 8 | Phase 1 (manual acceptance for the deploy-log check) |
| The existing tests still pass. | 2 | Phase 1 |

## Phase 1: Append post-seed Playwright checks to deploy job

<!-- phase: 1 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_deploy_workflow.py -->
<!-- frozen: tests/test_e2e_harness.py, tests/test_scope_guard.py, tests/test_wait_for_endpoint.py, scripts/wait-for-endpoint.sh, scripts/seed-db.sh, e2e/** -->

**Goal:** The `deploy` job ends with exactly the four approved post-seed steps, and `tests/test_deploy_workflow.py` reports 6 passing tests.

**Changes:**

- `.github/workflows/deploy.yaml`: append the following block immediately after the existing `Seed database fixture (idempotent)` step, at the same six-space `- name:` indentation as existing `deploy` job steps. Change nothing above it and do not touch the `setup` or `destroy` jobs.

```yaml
      - name: Resolve LoadBalancer endpoint
        env:
          SERVICE: video-streaming
          TIMEOUT_SECONDS: "600"
        run: echo "BASE_URL=$(bash ./scripts/wait-for-endpoint.sh)" >> "$GITHUB_ENV"

      - name: Install end-to-end dependencies
        working-directory: e2e
        run: npm ci

      - name: Run end-to-end deployment checks
        working-directory: e2e
        env:
          BASE_URL: ${{ env.BASE_URL }}
          VIDEO_ID: 5d9e690ad76fe06a3d7ae416
        run: npx playwright test

      - name: Upload Playwright report
        if: failure()
        uses: actions/upload-artifact@v4
        with:
          name: playwright-report
          path: |
            e2e/playwright-report
            e2e/test-results
          retention-days: 7
```

- `tests/test_deploy_workflow.py`: append one zero-argument pytest test after the existing `test_deployment_steps_are_not_always_run` test. Do not change the existing imports, helpers, or five existing tests. The file already imports `re` and defines `workflow_text()` and `steps(text)`.

```python
def test_deploy_job_runs_playwright_e2e_checks_after_seed():
    text = workflow_text()
    all_steps = steps(text)

    for name in (
        "Resolve LoadBalancer endpoint",
        "Install end-to-end dependencies",
        "Run end-to-end deployment checks",
        "Upload Playwright report",
    ):
        assert name in all_steps

    resolve_block = all_steps["Resolve LoadBalancer endpoint"]
    assert "SERVICE: video-streaming" in resolve_block
    assert 'TIMEOUT_SECONDS: "600"' in resolve_block
    assert (
        'run: echo "BASE_URL=$(bash ./scripts/wait-for-endpoint.sh)" >> "$GITHUB_ENV"'
        in resolve_block
    )

    install_block = all_steps["Install end-to-end dependencies"]
    assert "working-directory: e2e" in install_block
    assert re.search(r"^\s+run: npm ci$", install_block, re.M)

    check_block = all_steps["Run end-to-end deployment checks"]
    assert "working-directory: e2e" in check_block
    assert re.search(r"^\s+run: npx playwright test$", check_block, re.M)
    assert "BASE_URL: ${{ env.BASE_URL }}" in check_block
    assert "VIDEO_ID: 5d9e690ad76fe06a3d7ae416" in check_block
    assert "continue-on-error" not in check_block
    assert "if: always()" not in check_block

    upload_block = all_steps["Upload Playwright report"]
    assert "if: failure()" in upload_block
    assert "uses: actions/upload-artifact@v4" in upload_block
    assert "name: playwright-report" in upload_block
    assert "e2e/playwright-report" in upload_block
    assert "e2e/test-results" in upload_block
    assert "retention-days: 7" in upload_block

    seed_position = text.index("scripts/seed-db.sh")
    resolve_position = text.index("name: Resolve LoadBalancer endpoint")
    install_position = text.index("name: Install end-to-end dependencies")
    check_position = text.index("name: Run end-to-end deployment checks")
    upload_position = text.index("name: Upload Playwright report")
    assert (
        seed_position
        < resolve_position
        < install_position
        < check_position
        < upload_position
    )
```

**Definition of done:**

- [ ] `tests/test_deploy_workflow.py`, test `test_deploy_job_runs_playwright_e2e_checks_after_seed`: proves spec behaviours 1, 3, 6, 7, 8, 9, 10, and 11 by reading the workflow text with the existing `workflow_text()` and `steps(text)` helpers. It asserts the four new step names exist, that they appear after `scripts/seed-db.sh` in order, that the resolve step uses `SERVICE: video-streaming`, `TIMEOUT_SECONDS: "600"`, and the approved `scripts/wait-for-endpoint.sh` command, that the install step uses `working-directory: e2e` and `run: npm ci`, that the check step uses `working-directory: e2e`, `run: npx playwright test`, the required `BASE_URL`/`VIDEO_ID` env entries, and has neither `continue-on-error` nor `if: always()`, and that the upload step uses `if: failure()`, `actions/upload-artifact@v4`, `playwright-report`, both report paths, and `retention-days: 7`. No fixtures, teardown, subprocesses, or filesystem writes are needed; the test only reads a file.
- [ ] `python -m pytest tests/test_deploy_workflow.py -v` prints exactly `6 passed`: the five existing tests unchanged plus the new test.
- [ ] Diff review of `.github/workflows/deploy.yaml` shows only appended lines after the existing `Seed database fixture (idempotent)` step; no existing step’s name, order, or body changed, and the `setup` and `destroy` jobs are untouched.
- [ ] GitHub Actions accepts `.github/workflows/deploy.yaml` as valid YAML on the phase pull request; the appended block uses the same two-space mapping and six-space `- name` indentation as existing `deploy` job steps.
- [ ] Manual reviewer acceptance, not part of the offline Verify block: trigger `workflow_dispatch` with `action=deploy` in an environment with the repository’s AWS/secrets, inspect the `Run end-to-end deployment checks` step log, and confirm the check step fails visibly when `BASE_URL` is unreachable. Record the run URL in the pull request. If AWS/secrets are unavailable before merge, record this as a post-merge acceptance check.

**Verify:**

```bash
python -m pytest tests/test_deploy_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks

- The approved `Resolve LoadBalancer endpoint` command uses command substitution inside `echo`; in Bash that may not propagate a non-zero exit from `scripts/wait-for-endpoint.sh` to the step. The phase follows the approved command verbatim, so the automated test only proves the command text. The manual deploy-log acceptance check is the only planned check that would reveal this.
- Incorrect indentation or placement of the appended YAML could move the steps into the wrong job or break workflow parsing. The workflow-text test and GitHub’s YAML/workflow acceptance of the phase PR catch this.
- The new test depends on exact step names and env formatting. Typos in the workflow will fail the test locally before review.
- The upload step uses `if: failure()`, so it may run after a failure before the Playwright step and find no report paths. `actions/upload-artifact@v4` defaults to warning rather than failing on missing files, but the report is only useful if the Playwright step actually wrote it.
- The manual `action=deploy` acceptance check cannot run in the offline Verify environment because it needs AWS, cluster credentials, and repository secrets. If it is skipped, the real-workflow failure-log behaviour remains manually unproven until a maintainer runs it.

## Open questions

- The approved design does not name the appended pytest function. Assumption: the new zero-argument test is named `test_deploy_job_runs_playwright_e2e_checks_after_seed`; no external contract depends on the name.
- The approved design names the preceding step `Seed database fixture (idempotent)`, while one summary abbreviates it as `Seed database fixture`. Assumption: the actual deploy-job step name includes `(idempotent)`.
- The approved resolve command uses `echo "BASE_URL=$(bash ./scripts/wait-for-endpoint.sh)" >> "$GITHUB_ENV"`; as written, a failing endpoint script may not fail the resolve step. The spec follows the approved command verbatim. Assumption: the approved text is authoritative for this phase; any fail-fast correction must be approved as a follow-up workflow change.
- The manual `action=deploy` check requires AWS, cluster credentials, and repository secrets and cannot be part of the offline Verify block. Assumption: a maintainer performs it at the review gate or records it as a post-merge acceptance check.
- No YAML parser dependency is added. Assumption: YAML validity is proven by GitHub Actions accepting `.github/workflows/deploy.yaml` and by the exact indentation and workflow-text test, avoiding a new Python dependency not present in the verification environment.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/003-playwright-e2e-piece-2-run-checks/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/003-playwright-e2e-piece-2-run-checks`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

