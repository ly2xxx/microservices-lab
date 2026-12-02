<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/convert-s3-storage-to-typescript.md#rules-for-every-piece,docs/convert-s3-storage-to-typescript.md#facts-the-plan-must-not-guess,docs/convert-s3-storage-to-typescript.md#piece-1@f54b4ea -->
# Intent: Convert s3-storage source and tooling to TypeScript

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Maintainers of the `s3-storage` service currently edit JavaScript source and tests without compile-time type checking, and the service has no TypeScript build/tooling path. This makes changes to the S3 streaming route and its tests riskier and slower to validate. The first conversion piece should give maintainers a typed source/test workflow without changing what the service does.

## Outcome
The `s3-storage` service is authored and edited as TypeScript, with a committed `tsconfig` that emits CommonJS from `src/` to `dist/`, updated package metadata/scripts, added TypeScript and type-definition dev dependencies, and a regenerated committed lockfile. `main` and `start` point at `./dist/index.js`; `build` compiles, `test` stays the existing suite, and `start:dev` watches the TS source. Runtime behaviour is unchanged: same `GET /video` route, status codes, response headers, S3 key/range behaviour, environment-variable contract, `module.exports` export shape and `require.main` entry guard. The existing `node:test` suite stays in the same style with the same in-process S3 fake and passes without network, AWS credentials or a live bucket. The Docker image builds the TypeScript, runs `dist/index.js` via `npm start`, and removes dev dependencies before the final `CMD`; its base image, workdir and entrypoint are otherwise unchanged. `s3-storage/dist/` is ignored and is never committed.

## Done when
- `npm --prefix s3-storage ci` succeeds from the committed lockfile.
- `npm --prefix s3-storage run build` exits 0, emits `s3-storage/dist/index.js`, and `node --check s3-storage/dist/index.js` exits 0.
- `npm --prefix s3-storage test` runs the existing `node:test` suite with the in-process S3 fake and requires no network, AWS credentials or a live bucket.
- `docker build ./s3-storage` succeeds and the image's `npm start` resolves to `dist/index.js` (a live start is verified locally where Docker is available).
- `git status` shows no uncommitted `dist/` output.
- The existing tests still pass.

## Not in scope
- Converting `video-streaming` or any other service outside `s3-storage/`.
- Changing the public HTTP API: route, status codes, headers, response bodies, S3 key/range behaviour or environment-variable contract.
- Adding routes, features, an ESM migration or a different test framework.
- Committing `dist/`, or touching `kubernetes/`, `scripts/` or `terraform/`.
- Changing the Docker base image, workdir or entrypoint beyond the TypeScript build steps.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/convert-s3-storage-to-typescript.md#rules-for-every-piece`
- `docs/convert-s3-storage-to-typescript.md#facts-the-plan-must-not-guess`
- `docs/convert-s3-storage-to-typescript.md#piece-1`

