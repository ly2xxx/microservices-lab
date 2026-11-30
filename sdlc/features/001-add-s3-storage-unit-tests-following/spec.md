<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md@3b88ff9 -->
## Summary
Add a CI-runnable unit test suite at `s3-storage/src/index.test.js`, modeled on `video-streaming/src/index.test.js`, using in-process fakes instead of live AWS/S3. Update the `deploy` job in `.github/workflows/deploy.yaml` to run both package test suites before deployment and fail if either suite fails.

## Behaviour
1. Given `npm test` is run in `s3-storage` with no network access, AWS credentials, or live S3, when the new suite completes, then it exits with status 0.
2. Given the `s3-storage` service is started with an in-process fake S3 dependency, when a request for an existing fake object path is handled, then the response status is 200.
3. Given the `s3-storage` service is started with an in-process fake S3 dependency, when a request for an existing fake object path is handled, then the response body equals the fake object bytes.
4. Given the `s3-storage` service is started with an in-process fake S3 dependency, when a request for a missing fake object path is handled, then the response matches the existing `s3-storage` error response.
5. Given the `s3-storage` service is started with an in-process fake S3 dependency, when a request with no object path is handled, then the response matches the existing `s3-storage` missing-input behavior.
6. Given `npm test` is run in `video-streaming`, when the existing `src/index.test.js` suite completes, then it exits with status 0.
7. Given the `deploy` job in `.github/workflows/deploy.yaml` runs, when it reaches the test phase before deployment, then it executes `npm test` in `video-streaming`.
8. Given the `deploy` job in `.github/workflows/deploy.yaml` runs, when it reaches the test phase before deployment, then it executes `npm test` in `s3-storage`.
9. Given both the `video-streaming` and `s3-storage` test commands succeed, when the `deploy` job continues, then it proceeds to the existing deployment steps.
10. Given either the `video-streaming` or `s3-storage` test command fails, when the `deploy` job runs, then the job fails and the existing deployment steps are not run.

## Interfaces
- `s3-storage/src/index.test.js` — new test file. It imports the existing `startMicroservice` from `s3-storage/src/index.js` and uses `node:test`, `node:assert`, and an in-process fake S3 dependency. No new or changed application exports, parameters, return types, fields, roles, enums, or response shapes.
- `.github/workflows/deploy.yaml` — in the `deploy` job, add two steps before the existing build/push/deploy steps:
  - `name: Test video-streaming`; `working-directory: video-streaming`; `run: npm test`
  - `name: Test s3-storage`; `working-directory: s3-storage`; `run: npm test`
- `s3-storage/package.json` — use the existing `test` script if present; otherwise add a `test` script that runs the new suite with the same Node test-runner convention as `video-streaming/package.json`.

## Out of scope
- Integration or end-to-end tests against real S3 or the deployed cluster.
- Changes to `s3-storage` or `video-streaming` application behavior.
- New test coverage for services other than `video-streaming` and `s3-storage`.
- Broader CI/CD workflow redesign beyond running both test suites in the `deploy` job.
- Changes to deployment topology, Terraform, Kubernetes manifests, or image build/push behavior.

## Open questions
- The provided facts do not show `s3-storage/src/index.js`; the exact request route, object-path parameter name, fake S3 injection shape, and missing-object/missing-input responses are therefore not specified. Assumption: tests use the existing `s3-storage` behavior and the request shape already evidenced by `video-streaming/src/index.test.js` (`/video?path=<objectKey>`), asserting current responses rather than changing them.
- The provided facts do not show `s3-storage/package.json` or `video-streaming/package.json`; assumption: `npm test` is the package test entry point in both, or the missing `test` script is added to `s3-storage/package.json` to run the new suite with the same Node test-runner convention as `video-streaming`.
- The exact step order in the `deploy` job is not shown; assumption: both test steps are inserted after source checkout and before the existing build/push/deploy steps.
