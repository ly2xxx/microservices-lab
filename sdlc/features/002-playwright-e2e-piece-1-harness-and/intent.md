<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/playwright-e2e.md#rules-for-every-piece,docs/playwright-e2e.md#facts-the-plan-must-not-guess,docs/playwright-e2e.md#piece-1@0bde7d8 -->
# Intent: Playwright E2E harness and endpoint wait script

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Maintainers and CI cannot yet prove automatically that a deployed `video-streaming` endpoint is ready or that it streams the seeded video; today that takes manual `kubectl` and HTTP checks. Those checks are easy to skip or misread and let broken deployments look successful. A reliable local check also needs to work without AWS so the harness can be developed and trusted before deployment integration.

## Outcome
An independent `e2e/` Playwright API-request harness can be pointed at a base URL to verify the seeded video streams and an unknown id returns 404, and `scripts/wait-for-endpoint.sh` can wait for the `video-streaming` LoadBalancer host. The harness is locally verifiable against a stub server, with no browser binaries and no AWS dependency.

## Done when
- `npm --prefix e2e ci` succeeds from the committed `e2e/package-lock.json`; `e2e/package.json` is private, uses only `@playwright/test` at one exact pinned version, and defines `test` as `playwright test`.
- `e2e/playwright.config.js` uses `testDir: "./tests"`, a 60,000 ms timeout, one retry, `outputDir: "test-results"`, list plus HTML reporters with HTML `open: "never"` and `outputFolder: "playwright-report"`, and `use.baseURL` from `BASE_URL`; the spec throws a clear load-time error when `BASE_URL` is unset.
- With a local stub server returning `video/mp4` 200 for the seeded id (default `5d9e690ad76fe06a3d7ae416`, overridable by `VIDEO_ID`) and 404 for other ids, `BASE_URL=http://127.0.0.1:<port> npm --prefix e2e test` reports 2 passed: the seeded-video test accepts 200 or 206, requires a `video/` content type, and requires non-empty bytes; the unknown-id test requests `000000000000000000000000` and requires 404.
- `scripts/wait-for-endpoint.sh` passes `bash -n`, requires `SERVICE`, defaults `NAMESPACE` to `default`, `TIMEOUT_SECONDS` to 600 and `INTERVAL_SECONDS` to 15, polls the `video-streaming` LoadBalancer ingress-host jsonpath every 15 s up to 600 s, writes only `http://<host>` to stdout and exits 0 on success, and writes a timeout message to stderr and exits 1 if no host appears.
- Pointing the wait script at a missing service or running it with `TIMEOUT_SECONDS=2` exits 1, `.gitignore` adds exactly `e2e/node_modules/`, `e2e/test-results/` and `e2e/playwright-report/`, and the work is additive with no browser install and no edits to existing files other than those `.gitignore` lines.
- The existing tests still pass.

## Not in scope
- Appending the e2e suite to `.github/workflows/deploy.yaml`, job failure gating, and failure-only artifact upload — that is piece 2.
- Running against real AWS, EKS, S3, or MongoDB, or uploading a real video fixture.
- Browser-based UI tests and installing Playwright browser binaries.
- Changes to `video-streaming/`, `s3-storage/`, `kubernetes/`, `terraform/`, `db-fixture/`, existing scripts, workflows, or tests beyond the three permitted `.gitignore` lines.
- Changing the application route behavior or adding new application endpoints.

## Open questions
- The exact `@playwright/test` version is unspecified; assumption: pin one stable exact version at implementation time and commit the generated lockfile (for example `1.49.0`).
- The local stub server is named only as a verification aid, not as a deliverable file; assumption: it may be an ad hoc local helper and is not a committed part of `e2e/`.
- The wait script’s missing-service failure is specified only as exit 1; assumption: any kubectl failure, empty result, or timeout produces the script’s own stderr message and exit 1.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/playwright-e2e.md#rules-for-every-piece`
- `docs/playwright-e2e.md#facts-the-plan-must-not-guess`
- `docs/playwright-e2e.md#piece-1`

