<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/playwright-e2e.md#rules-for-every-piece,docs/playwright-e2e.md#facts-the-plan-must-not-guess,docs/playwright-e2e.md#piece-1@ddd70ae -->
## Summary
This adds an independent `e2e/` Playwright API-request harness and `scripts/wait-for-endpoint.sh` so maintainers and CI can verify that a `video-streaming` endpoint streams the seeded video, rejects an unknown id, and exposes a LoadBalancer host. The harness is verifiable locally against a loopback stub without browser binaries or AWS, and the only existing-file change is three `.gitignore` lines.

## Behaviour
1. Given `e2e/package.json`, when parsed as JSON, then `name` is `"microservices-lab-e2e"`, `private` is `true`, `scripts.test` is `"playwright test"`, and `devDependencies` contains only `@playwright/test` at one exact pinned version with no range operator.
2. Given the committed `e2e/package-lock.json` and the pinned package available in the test npm cache, when `npm --prefix e2e ci` is run, then it exits `0`.
3. Given `BASE_URL` is set, when `e2e/playwright.config.js` is loaded, then `testDir` is `"./tests"`, `timeout` is `60000`, `retries` is `1`, `outputDir` is `"test-results"`, and `use.baseURL` equals the `BASE_URL` value.
4. Given `BASE_URL` is set, when `e2e/playwright.config.js` is loaded, then `reporter` is `[["list"], ["html", { "open": "never", "outputFolder": "playwright-report" }]]`.
5. Given `BASE_URL` is unset, when `e2e/tests/deployment.spec.js` is loaded by Playwright, then the run fails before executing any test with an error whose message includes `BASE_URL`.
6. Given a loopback stub server that returns status `200`, `content-type` starting with `video/`, and a non-empty body for `VIDEO_ID`, and `404` for every other id, when `BASE_URL=http://127.0.0.1:<port> npm --prefix e2e test` is run in an environment with no Playwright browser binaries, then the run reports exactly 2 passed and 0 failed.
7. Given `VIDEO_ID` is unset or the empty string, when the `streams the seeded video` test runs, then the stub receives `GET /video?id=5d9e690ad76fe06a3d7ae416`.
8. Given `VIDEO_ID` is set to a different non-empty id and the stub returns a valid non-empty `video/` response for that id, when the `streams the seeded video` test runs, then the stub receives `GET /video?id=<that id>` and the test passes.
9. Given the stub returns status `206` with `content-type` starting with `video/` and a non-empty body for the seeded id, when the `streams the seeded video` test runs, then the test passes.
10. Given the stub returns a status other than `200` or `206` for the seeded id, when the `streams the seeded video` test runs, then the test fails.
11. Given the stub returns status `200` with a `content-type` that does not start with `video/` for the seeded id, when the `streams the seeded video` test runs, then the test fails.
12. Given the stub returns status `200` with `content-type` starting with `video/` and an empty body for the seeded id, when the `streams the seeded video` test runs, then the test fails.
13. Given the stub records requests and returns `404` for the unknown id, when the `404 for an unknown id` test runs, then the stub receives `GET /video?id=000000000000000000000000` and the test passes.
14. Given the stub returns status `200` for `GET /video?id=000000000000000000000000`, when the `404 for an unknown id` test runs, then the test fails.
15. Given `scripts/wait-for-endpoint.sh`, when `bash -n scripts/wait-for-endpoint.sh` is run, then it exits `0`.
16. Given `SERVICE` is unset, when `scripts/wait-for-endpoint.sh` is run, then it exits non-zero, writes an error naming `SERVICE` to stderr, and writes nothing to stdout.
17. Given a `kubectl` stub records arguments and returns host `example.elb.amazonaws.com`, `SERVICE=video-streaming`, and `NAMESPACE` unset, when `scripts/wait-for-endpoint.sh` is run, then it queries service `video-streaming` in namespace `default` using jsonpath `{.status.loadBalancer.ingress[0].hostname}`, writes exactly `http://example.elb.amazonaws.com` to stdout, and exits `0`.
18. Given a `kubectl` stub returns an empty host on the first call and a host on the second, when `scripts/wait-for-endpoint.sh` is run with `INTERVAL_SECONDS=1`, then it polls again and exits `0` after the host appears.
19. Given `NAMESPACE`, `TIMEOUT_SECONDS` and `INTERVAL_SECONDS` are unset, when `scripts/wait-for-endpoint.sh` polls, then it uses namespace `default`, timeout `600` seconds, and interval `15` seconds.
20. Given a `kubectl` stub never returns a host and `TIMEOUT_SECONDS=2`, when `scripts/wait-for-endpoint.sh` is run, then it exits `1`, writes a timeout message to stderr, and writes nothing to stdout.
21. Given a `kubectl` stub exits non-zero as for a missing service, when `scripts/wait-for-endpoint.sh` is run, then it exits `1`, writes an error to stderr, and writes nothing to stdout.
22. Given `.gitignore` compared with the base revision, when the change is inspected, then the only added lines are exactly `e2e/node_modules/`, `e2e/test-results/`, and `e2e/playwright-report/`.
23. Given the complete change set, when compared with the base revision, then no existing file is modified except `.gitignore` as in criterion 22, no file under `video-streaming/`, `s3-storage/`, `kubernetes/`, `terraform/`, `db-fixture/`, existing scripts, existing workflows, or existing tests is changed, and no command invokes `playwright install` or configures a Playwright browser project.
24. Given the repository with this change, when the existing test suite under `tests/` is run, then all existing tests pass.

## Interfaces

### New file: `e2e/package.json`
JSON object:
```json
{
  "name": "microservices-lab-e2e",
  "private": true,
  "scripts": {
    "test": "playwright test"
  },
  "devDependencies": {
    "@playwright/test": "<exact pinned version>"
  }
}
```
`<exact pinned version>` is unresolved by the approved intent; see Open questions. No other direct dependencies.

### New file: `e2e/package-lock.json`
Generated from the `e2e/package.json` install and committed.

### New file: `e2e/playwright.config.js`
CommonJS config module exporting one config object with exactly:
- `testDir: "./tests"`
- `timeout: 60_000`
- `retries: 1`
- `outputDir: "test-results"`
- `reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]]`
- `use: { baseURL: process.env.BASE_URL }`

No Playwright browser project is configured.

### New file: `e2e/tests/deployment.spec.js`
Uses `@playwright/test` only, via the `request` fixture.

- Module-level `VIDEO_ID` (`string`): `process.env.VIDEO_ID || "5d9e690ad76fe06a3d7ae416"`.
- Load-time guard: when `process.env.BASE_URL` is unset, throw an `Error` whose message includes `BASE_URL`.
- Test `"streams the seeded video"` with signature `async ({ request }) => Promise<void>`:
  - request `GET /video?id=${VIDEO_ID}`
  - assert status is `200` or `206`
  - assert `content-type` starts with `video/`
  - assert response body byte length is greater than `0`
- Test `"404 for an unknown id"` with signature `async ({ request }) => Promise<void>`:
  - request `GET /video?id=000000000000000000000000`
  - assert status is `404`

No other test cases are added.

### New file: `scripts/wait-for-endpoint.sh`
Executable Bash script using `set -euo pipefail`.

Environment variables:
- `SERVICE` — required string, no default.
- `NAMESPACE` — optional string, default `default`.
- `TIMEOUT_SECONDS` — optional integer seconds, default `600`.
- `INTERVAL_SECONDS` — optional integer seconds, default `15`.

Reads the LoadBalancer ingress host using `kubectl get svc` for `${SERVICE}` in `${NAMESPACE}` with jsonpath `{.status.loadBalancer.ingress[0].hostname}`.

Success contract:
- Writes exactly `http://<host>` to stdout.
- Writes nothing else to stdout.
- Exits `0`.

Failure contract:
- Missing `SERVICE`: exits non-zero with an error naming `SERVICE` on stderr and empty stdout.
- Kubectl failure, missing Kubernetes service, or empty result through timeout: exits `1` with a message on stderr and empty stdout.
- Timeout: exits `1` with a timeout message on stderr and empty stdout.

### Existing file: `.gitignore`
Append exactly:
```text
e2e/node_modules/
e2e/test-results/
e2e/playwright-report/
```

## Out of scope
- Appending the e2e suite to `.github/workflows/deploy.yaml`, gating the deploy job, and uploading failure-only artifacts; that is piece 2.
- Running against real AWS, EKS, S3, or MongoDB.
- Uploading or committing a real video fixture.
- Browser-based UI tests, installing Playwright browser binaries, or configuring a browser project.
- Changes to `video-streaming/`, `s3-storage/`, `kubernetes/`, `terraform/`, `db-fixture/`, existing scripts, existing workflows, or existing tests, except the three permitted `.gitignore` lines.
- Changing application route behaviour or adding new application endpoints.
- Committing a reusable stub server; the stub is only a local verification aid.
- Any dependency other than `@playwright/test`.

## Open questions
- The exact `@playwright/test` version is unspecified. Assumption: pin one stable exact version at implementation time (for example `1.49.0`) and commit the generated lockfile; any exact stable version is acceptable.
- The local stub server is named only as a verification aid. Assumption: it may be an ad hoc loopback helper and is not a committed part of `e2e/`.
- The wait script’s failure wording is unspecified. Assumption: any kubectl failure, empty result, missing service, or timeout produces a non-empty stderr message and exit `1`, with empty stdout; exact wording is not fixed.
- `SERVICE` is required and the piece is used with `SERVICE=video-streaming`. Assumption: the script remains generic over `SERVICE` and does not hard-code the service name.
