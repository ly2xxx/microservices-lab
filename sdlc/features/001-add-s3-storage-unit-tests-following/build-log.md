# Build log: 001-add-s3-storage-unit-tests-following

## Phase 1: Testable S3 service and unit suite

Status: done.

Files changed:
- `s3-storage/src/index.js`
- `s3-storage/src/index.test.js`
- `s3-storage/package.json`

Split the S3 service into `createApp` + `startMicroservice` so it can be started
with an injected `s3` dependency, and added a three-test `node:test` suite with an
in-process fake S3 client. The HTTP contract is unchanged: same `/video?path=`
route, same success headers, same 404 for `NoSuchKey` and 500 for other errors.

Commands:
- `npm --prefix s3-storage ci` → added 188 packages, exit 0
- `npm --prefix s3-storage test` → tests 3, pass 3, fail 0, exit 0

Deviations: none.

## Phase 2: Deploy job runs both suites

Status: done.

Files changed:
- `.github/workflows/deploy.yaml`
- `tests/test_deploy_workflow.py`

Added the two npm test steps to the deploy job before any build, push or deploy
step, and a five-test pytest file that pins their names, working directories,
ordering and fail-fast behaviour.

Commands:
- `npm --prefix video-streaming ci` -> added 98 packages, exit 0
- `npm --prefix video-streaming test` -> tests 2, pass 2, fail 0, exit 0
- `npm --prefix s3-storage ci` -> added 188 packages, exit 0
- `npm --prefix s3-storage test` -> tests 3, pass 3, fail 0, exit 0
- `python -m pytest tests/test_deploy_workflow.py -v` -> 5 passed, exit 0

Deviation: the plan inserts only the two npm test steps, but the deploy job has
no earlier dependency install, so npm test would fail with MODULE_NOT_FOUND on a
clean runner (the plan notes this under Risks). One "Install test dependencies"
step (npm ci) was added per service, immediately before its test step. The two
`run: npm test` steps are exactly as specified.
