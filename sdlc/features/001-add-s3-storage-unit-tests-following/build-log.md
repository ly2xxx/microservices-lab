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
