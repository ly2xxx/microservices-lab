<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea@c06555a -->
# Intent: Add s3-storage unit tests and run both suites in deploy

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
`video-streaming` has a CI-runnable unit test suite, but `s3-storage` has no comparable safety net. Changes to the S3 streaming service can regress video object delivery without being caught until after deployment. The deploy job also does not clearly validate both application test suites before deploying.

## Outcome
`s3-storage` has an automated unit test suite modeled on `video-streaming/src/index.test.js`, runnable in CI without live external services. The deploy job runs both `video-streaming` and `s3-storage` test suites and treats either suite failing as a deploy-blocking failure. Application behavior and deployment topology are otherwise unchanged. The relevant module is `s3-storage/`.

## Done when
- `s3-storage` has a unit test suite following the `video-streaming/src/index.test.js` pattern.
- The `s3-storage` test suite runs successfully in CI without live AWS/S3 access.
- The deploy job runs both the `video-streaming` and `s3-storage` test suites.
- A failure in either test suite causes the deploy job to fail.
- The existing tests still pass.

## Not in scope
- Integration or end-to-end tests against real S3 or the deployed cluster.
- Changes to `s3-storage` or `video-streaming` application behavior.
- New test coverage for services other than `video-streaming` and `s3-storage`.
- Broader CI/CD workflow redesign beyond running both suites in the deploy job.

## Open questions
- Which exact `s3-storage` behaviors the new tests should assert is not specified; assumption: cover the same level of request-handling and error-path behavior as the referenced `video-streaming` test, using the service's existing behavior.
- "Both suites" is assumed to mean the `video-streaming` and `s3-storage` package test suites, and the "deploy job" is assumed to be the deploy job in `.github/workflows/deploy.yaml`.

