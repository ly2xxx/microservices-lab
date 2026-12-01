# Playwright end-to-end deployment checks

Add automated end-to-end verification that a deployment to the EKS cluster is
actually serving video: after `Build and deploy` finishes, resolve the
`video-streaming` LoadBalancer endpoint and run a Playwright suite against it.
It is built in **2 pieces, in order**: piece 1 is the harness (runnable against
any base URL), piece 2 wires it into the deploy job.

## Rules for every piece

- **Additive only.** Never modify `video-streaming/`, `s3-storage/`,
  `kubernetes/`, `terraform/`, `db-fixture/` or the existing scripts. The only
  permitted edits to existing files are the three `.gitignore` lines in piece 1
  and appended steps in `.github/workflows/deploy.yaml` in piece 2.
- **No browser binaries.** The suite uses Playwright's `request`
  (`APIRequestContext`). `npx playwright install` (with or without
  `--with-deps`) is never run; there is no `browserName` project.
- **E2E failure fails the job.** No `continue-on-error`, no `if: always()` on the
  check step: it reports the deployment as unhealthy.
- **LoadBalancer wait:** poll `kubectl get svc` every 15 s for up to 600 s; fail
  if no ingress host appears. Once it does, keep polling until the host resolves
  and answers HTTP below 500 — the ELB's DNS record and listeners lag the
  hostname the controller reports. Playwright retries once on transient errors.
- **Artifacts on failure only**, retention 7 days.
- **Runs only when a deployment happened** — appended after
  `Seed database fixture (idempotent)` in the `deploy` job. The `setup` and
  `destroy` jobs are untouched.
- **Verifiable without AWS.** Piece 1's Verify block starts a local stub HTTP
  server and points `BASE_URL` at it; no test may require a real cluster.
- Tests are written with `@playwright/test` only; no other new dependency.
- Test files describe behaviour, not implementation: status, headers, and that
  bytes arrive.

## Facts the plan must not guess

- The only application route is `GET /video?id=<ObjectId>` in
  `video-streaming/src/index.js`. Success streams the S3 object through
  (status `200`, or `206` for a ranged request) with S3's `Content-Type` (e.g.
  `video/mp4`). An id that is not in the `videos` collection gets
  `res.sendStatus(404)` → body `Not Found`.
- Public entry point: Service **`video-streaming`**, type `LoadBalancer`, port
  `80` → container `80` (`kubernetes/deploy.yaml`). The host is read with
  `kubectl get svc video-streaming -o jsonpath='{.status.loadBalancer.ingress[0].hostname}'`.
- Seeded fixture id: **`5d9e690ad76fe06a3d7ae416`** (`db-fixture/videos.json`),
  inserted by `scripts/seed-db.sh` into database `video-streaming`, collection
  `videos`. Before the seed runs, even this id returns 404.
- The repo root has **no** `package.json`; each service has its own. The e2e
  project is independent and lives in `e2e/` with its own lockfile committed.
- Runner: `ubuntu-latest` with Node 20 preinstalled; existing actions are
  `actions/checkout@v4` and (for artifacts) `actions/upload-artifact@v4`.
- Deploy job step order today: Checkout → Install/Test video-streaming →
  Install/Test s3-storage → Configure AWS credentials → Preflight → ECR login →
  Build images → Push images → Update kubeconfig → Deploy to EKS → Seed database
  fixture.
- `tests/test_deploy_workflow.py` asserts that the two `Test …` steps precede
  `scripts/build-images.sh`, `scripts/push-images.sh` and `scripts/deploy.sh`;
  appending steps after `Seed` cannot break it.

## Done

Piece 1 (merged in #12):

- `e2e/` — `package.json` (pinned `@playwright/test`), `package-lock.json`,
  `playwright.config.js` (`testDir: "./tests"`, `baseURL: process.env.BASE_URL`,
  60 s timeout, 1 retry) and `tests/deployment.spec.js` (seeded video streams
  200/206 as `video/*`; unknown id is 404). API-only: no browsers.
- `scripts/wait-for-endpoint.sh` — prints `http://<LoadBalancer host>`, polling
  every 15 s for up to 600 s; exits 2 without `SERVICE`, 1 on timeout or
  kubectl failure, with stdout empty on failure.
- `.gitignore` — the three `e2e/` lines.
- `tests/test_e2e_harness.py`, `tests/test_wait_for_endpoint.py` — 20 tests,
  passing locally and in the Phase check. (The piece-1 scope guard was retired
  at epic close: it pinned HEAD to the piece-1 approved tag and could not pass
  once later commits existed.)

Piece 2 (merged in #16):

- `.github/workflows/deploy.yaml` — the `deploy` job now ends with four appended
  steps after `Seed database fixture (idempotent)`: `Resolve LoadBalancer
  endpoint` (prints the LoadBalancer URL into `BASE_URL`), `Install end-to-end
  dependencies` (`npm ci` in `e2e/`), `Run end-to-end deployment checks`
  (`npx playwright test` with the seeded `VIDEO_ID`), and `Upload Playwright
  report` (`if: failure()`, retention 7 days).
- `tests/test_deploy_workflow.py` — one appended test pins the four steps'
  order, working directory, commands and env, and that the check step cannot
  fail silently; the file reports 6 passing tests.
## Piece 1: Playwright harness and endpoint wait script

A harness that proves any base URL streams the seeded video, plus a script that
waits for the LoadBalancer host.

Files:

- `e2e/package.json` — `{ "name": "microservices-lab-e2e", "private": true,
  "scripts": { "test": "playwright test" }, "devDependencies": {
  "@playwright/test": "<one exact version, e.g. 1.49.0>" } }`
- `e2e/package-lock.json` — generated by that install, committed.
- `e2e/playwright.config.js` — `testDir: "./tests"`, `timeout: 60_000`,
  `retries: 1`, `outputDir: "test-results"`, `reporter: [["list"], ["html",
  { "open": "never", "outputFolder": "playwright-report" }]]`,
  `use: { baseURL: process.env.BASE_URL }`.
- `e2e/tests/deployment.spec.js` — two tests, both via the `request` fixture:
  1. **streams the seeded video**: `GET /video?id=${VIDEO_ID}` where
     `VIDEO_ID = process.env.VIDEO_ID || "5d9e690ad76fe06a3d7ae416"`; status is
     `200` or `206`; `content-type` starts with `video/`; body length > 0.
  2. **404 for an unknown id**: `GET /video?id=000000000000000000000000` →
     status `404`.
  The spec throws a clear error at load time if `BASE_URL` is unset.
- `scripts/wait-for-endpoint.sh` — `set -euo pipefail`; requires `SERVICE`;
  `NAMESPACE` defaults to `default`, `TIMEOUT_SECONDS` to `600`,
  `INTERVAL_SECONDS` to `15`; polls the jsonpath above until non-empty, prints
  `http://<host>` on stdout and exits 0; on timeout writes a message to stderr
  and exits 1. No other output on stdout.
- `.gitignore` — add exactly `e2e/node_modules/`, `e2e/test-results/`,
  `e2e/playwright-report/`.

Definition of done:

- `npm --prefix e2e ci` succeeds from the committed lockfile.
- With a local stub server returning `video/mp4` 200 for the seeded id and 404
  otherwise, `BASE_URL=http://127.0.0.1:<port> npm --prefix e2e test` → 2 passed.
- `bash -n scripts/wait-for-endpoint.sh` exits 0; pointing it at a missing
  service (or `TIMEOUT_SECONDS=2`) exits 1.

## Piece 2: Run the checks at the end of the deploy job

The deploy job verifies itself: after seeding, it waits for the LoadBalancer,
runs the suite, and keeps the report when something is wrong.

Files:

- `.github/workflows/deploy.yaml` — append these steps after
  `Seed database fixture (idempotent)`, changing nothing above them:
  1. `Resolve LoadBalancer endpoint` — `env: { SERVICE: video-streaming,
     TIMEOUT_SECONDS: "600" }`, `run: echo "BASE_URL=$(bash ./scripts/wait-for-endpoint.sh)" >> "$GITHUB_ENV"`.
  2. `Install end-to-end dependencies` — `working-directory: e2e`,
     `run: npm ci`.
  3. `Run end-to-end deployment checks` — `working-directory: e2e`,
     `env: { BASE_URL: ${{ env.BASE_URL }}, VIDEO_ID: 5d9e690ad76fe06a3d7ae416 }`,
     `run: npx playwright test`.
  4. `Upload Playwright report` — `if: failure()`,
     `uses: actions/upload-artifact@v4`, `with: { name: playwright-report,
     path: "e2e/playwright-report\ne2e/test-results", retention-days: 7 }`.
- `tests/test_deploy_workflow.py` — append one test asserting the step
  `Run end-to-end deployment checks` exists, uses `working-directory: e2e` and
  `run: npx playwright test`, and appears after `scripts/seed-db.sh`.

Definition of done:

- `python -m pytest tests/test_deploy_workflow.py -v` → 6 passed (the existing 5
  unchanged plus the new one).
- The workflow parses as YAML and the four new steps are the last four in the
  `deploy` job; no existing step's name, order or body changed.
- A manual run with `action=deploy` shows the checks running and failing when
  `BASE_URL` is unreachable (verified by inspection of the step log, not by a
  real failing deployment).
