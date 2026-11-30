<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md@d1027e3 -->
## Approach
Make `s3-storage` testable with a minimal `startMicroservice` refactor that preserves the existing HTTP route and error responses, add Node unit tests using an in-process fake S3 client, add the missing `test` script, then add the two deploy-job test steps and a pytest workflow assertion suite. Verify with the package test commands and the workflow test file.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `s3-storage` has a unit test suite following the `video-streaming/src/index.test.js` pattern. | 1, 2, 3, 4, 5 | Phase 1 |
| The `s3-storage` test suite runs successfully in CI without live AWS/S3 access. | 1, 2, 3, 4, 5 | Phase 1 |
| The deploy job runs both the `video-streaming` and `s3-storage` test suites. | 7, 8 | Phase 2 |
| A failure in either test suite causes the deploy job to fail. | 9, 10 | Phase 2 |
| The existing tests still pass. | 6 | Phase 2 |

## Phase 1: Testable S3 service and unit suite
<!-- phase: 1 -->
<!-- targets: s3-storage/src/index.js, s3-storage/src/index.test.js, s3-storage/package.json -->
<!-- frozen: video-streaming/src/index.test.js, video-streaming/src/index.js, video-streaming/package.json, .github/workflows/deploy.yaml -->

**Goal:** `npm --prefix s3-storage test` passes with a fake S3 dependency and covers existing-object, missing-object, and missing-path responses.

**Changes:**
- `s3-storage/src/index.js`: refactor without changing the HTTP contract. Remove top-level environment validation and top-level `app.listen()` side effects from module import. Add:
  - `function createApp({ s3, bucket, keyPrefix = "" })` returning an Express app with the existing `app.get("/video", ...)` handler.
  - `async function startMicroservice({ s3, bucket, keyPrefix = "", host = "127.0.0.1", port = 0 })`.
  - `s3` must be an object with `send(command): Promise<object>`; `bucket` is a string; `keyPrefix` is a string; `host` is a string; `port` is a number.
  - `startMicroservice` resolves to `{ port: number, close: () => Promise<void> }`; `port` is the actual listening port when `port === 0`; `close()` calls `server.close()` and rejects only if `server.close` reports an error.
  - Keep route behavior exactly: `const videoPath = req.query.path;`, `const key = `${keyPrefix}${videoPath}`;`, `new GetObjectCommand({ Bucket: bucket, Key: key, Range: req.headers.range })`.
  - Keep success headers exactly: `Content-Length`, `Content-Type` default `"video/mp4"`, `Accept-Ranges` default `"bytes"`, optional `Content-Range`; write status `object.$metadata.httpStatusCode || 200`; pipe `object.Body` to `res`.
  - Keep error behavior exactly: `err.name === "NoSuchKey"` or `err.$metadata?.httpStatusCode === 404` sends status 404; any other error logs and sends status 500.
  - Replace the direct startup block with an `if (require.main === module) { ... }` block that performs the existing environment checks with the exact existing `Error` messages, constructs `new S3Client({ region: AWS_REGION })`, and calls `startMicroservice({ s3, bucket: S3_BUCKET, keyPrefix: S3_KEY_PREFIX, port: Number(PORT) })`.
  - Export exactly `module.exports = { startMicroservice };`.
- `s3-storage/package.json`: add `"test": "node --test src/index.test.js"` to `scripts`. No dependency changes and no lockfile change are required.
- `s3-storage/src/index.test.js`: create a Node test suite using `node:test`, `node:assert`, and `node:stream` only. Use one fake S3 object:
  ```js
  const { test, before, after, beforeEach } = require("node:test");
  const assert = require("node:assert");
  const { Readable } = require("node:stream");
  const { startMicroservice } = require("./index");

  const existingKey = "my-video-1.mp4";
  const body = Buffer.from("FAKE-VIDEO-BYTES");
  let sentCommands;
  let microservice;
  let baseUrl;

  const s3 = {
      async send(command) {
          sentCommands.push(command);
          if (command.input.Key === existingKey) {
              return {
                  Body: Readable.from([body]),
                  ContentLength: body.length,
                  ContentType: "video/mp4",
                  AcceptRanges: "bytes",
                  $metadata: { httpStatusCode: 200 },
              };
          }
          const err = new Error("NoSuchKey");
          err.name = "NoSuchKey";
          err.$metadata = { httpStatusCode: 404 };
          throw err;
      },
  };

  before(async () => {
      microservice = await startMicroservice({
          s3,
          bucket: "test-bucket",
          keyPrefix: "",
          host: "127.0.0.1",
          port: 0,
      });
      baseUrl = `http://127.0.0.1:${microservice.port}`;
  });

  after(async () => {
      await microservice.close();
  });

  beforeEach(() => {
      sentCommands = [];
  });
  ```
  Add tests:
  - `"/video streams an existing S3 object with status 200 and body bytes"`: `fetch(`${baseUrl}/video?path=${existingKey}`)`; assert status `200`, text `"FAKE-VIDEO-BYTES"`, one sent command, bucket `"test-bucket"`, key `existingKey`.
  - `"/video returns the existing 404 response when the S3 object is missing"`: `fetch(`${baseUrl}/video?path=missing.mp4`)`; assert status `404`, text `"Not Found"`, sent key `"missing.mp4"`.
  - `"/video returns the existing 404 response when no path is supplied"`: `fetch(`${baseUrl}/video`)`; assert status `404`, text `"Not Found"`, sent key `"undefined"`.

**Definition of done:**
- [ ] `s3-storage/src/index.test.js`, test `"/video streams an existing S3 object with status 200 and body bytes"`: proves spec behaviours 2 and 3; asserts 200, fake bytes, and forwarded `GetObjectCommand.input.Key`.
- [ ] `s3-storage/src/index.test.js`, test `"/video returns the existing 404 response when the S3 object is missing"`: proves spec behaviour 4; asserts status 404 and `"Not Found"` body.
- [ ] `s3-storage/src/index.test.js`, test `"/video returns the existing 404 response when no path is supplied"`: proves spec behaviour 5; asserts status 404, `"Not Found"` body, and fake S3 key `"undefined"`.
- [ ] `npm --prefix s3-storage test` exits 0 without live AWS/S3 access, proving spec behaviour 1.

**Verify:**
```bash
npm --prefix s3-storage ci
npm --prefix s3-storage test
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Deploy job runs both suites
<!-- phase: 2 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_deploy_workflow.py -->
<!-- frozen: s3-storage/src/index.js, s3-storage/src/index.test.js, s3-storage/package.json, video-streaming/src/index.js, video-streaming/src/index.test.js, video-streaming/package.json -->

**Goal:** The deploy job contains both package test steps before existing deployment steps, and pytest proves the steps are fail-fast and ordered correctly.

**Changes:**
- `.github/workflows/deploy.yaml`: in the `deploy` job, immediately after the existing checkout step and before the first existing deployment/build/push step, insert exactly:
  ```yaml
        - name: Test video-streaming
          working-directory: video-streaming
          run: npm test

        - name: Test s3-storage
          working-directory: s3-storage
          run: npm test
  ```
  Keep the surrounding YAML indentation consistent with the existing job. Do not add `continue-on-error: true` or `if: always()` to these steps. Do not change existing build/push/deploy steps or deployment topology.
- `tests/test_deploy_workflow.py`: create a pytest file using only `pathlib` and `re`. It must read `.github/workflows/deploy.yaml` from the repository root and assert:
  - A step named `Test video-streaming` has `working-directory: video-streaming` and `run: npm test`.
  - A step named `Test s3-storage` has `working-directory: s3-storage` and `run: npm test`.
  - `Test video-streaming` appears before `Test s3-storage`, and both appear before the first occurrence of `scripts/build-images.sh`, `scripts/push-images.sh`, or `scripts/deploy.sh`.
  - Neither test step block contains `continue-on-error`.
  - Existing deployment steps using `scripts/build-images.sh`, `scripts/push-images.sh`, or `scripts/deploy.sh` do not contain `if: always()`.

**Definition of done:**
- [ ] `tests/test_deploy_workflow.py`, test `test_deploy_job_runs_video_streaming_tests`: proves spec behaviour 7 by matching the exact step name, working directory, and `npm test` command.
- [ ] `tests/test_deploy_workflow.py`, test `test_deploy_job_runs_s3_storage_tests`: proves spec behaviour 8 by matching the exact step name, working directory, and `npm test` command.
- [ ] `tests/test_deploy_workflow.py`, test `test_test_steps_run_before_existing_deployment_steps`: proves spec behaviour 9 by asserting both test steps occur before existing deployment script references.
- [ ] `tests/test_deploy_workflow.py`, test `test_test_steps_are_fail_fast`: proves spec behaviour 10 by asserting the test steps contain no `continue-on-error`.
- [ ] `tests/test_deploy_workflow.py`, test `test_deployment_steps_are_not_always_run`: proves spec behaviour 10 by asserting deployment script steps are not forced with `if: always()`.
- [ ] `npm --prefix video-streaming test` exits 0, proving spec behaviour 6.
- [ ] `npm --prefix s3-storage test` exits 0, proving spec behaviour 1 remains true.

**Verify:**
```bash
npm --prefix video-streaming ci
npm --prefix video-streaming test
npm --prefix s3-storage ci
npm --prefix s3-storage test
python -m pytest tests/test_deploy_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Refactoring `s3-storage/src/index.js` to lazy environment validation and an exported `startMicroservice` could alter startup behavior; Phase 1 tests cover request handling and Phase 2 runs both suites, but no phase starts the real `node src/index.js` process.
- The spec assumes `s3-storage/src/index.js` already exports `startMicroservice`; it does not. Phase 1 adds that export. If adding an export is rejected, tests cannot use the specified interface without a different test strategy.
- The deploy job may not have `node_modules` available before `npm test`. The plan follows the spec’s exact `run: npm test` step shape; if the existing deploy job does not install dependencies first, the deploy test steps will fail until an `npm ci` step is added.
- The workflow assertion tests inspect YAML text rather than executing GitHub Actions. They prove ordering and fail-fast settings, but not GitHub’s runtime scheduling.

## Open questions
- The spec says the test imports an existing `startMicroservice` from `s3-storage/src/index.js`, but the shown code does not export it. Assumption: Phase 1 adds a minimal `startMicroservice` export and lazy startup refactor while preserving the existing HTTP route, headers, and error responses.
- The deploy job’s dependency-installation behavior is not shown. Assumption: the existing deploy job or runner provides installed Node dependencies before `npm test`; if not, a follow-up must add `npm ci` before each test step.
- The exact existing deployment step names are not shown. Assumption: they are identifiable by references to `scripts/build-images.sh`, `scripts/push-images.sh`, or `scripts/deploy.sh`, and the new test steps are inserted before those references.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/001-add-s3-storage-unit-tests-following/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/001-add-s3-storage-unit-tests-following`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

